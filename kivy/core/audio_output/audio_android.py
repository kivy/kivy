"""
AudioAndroid: Kivy audio implementation for Android using native API

- :meth:`~kivy.core.audio_output.Sound.load` prepares the file with
  ``MediaPlayer`` and raises :class:`~kivy.core.audio_output.SoundLoadError`
  when Android can't open it, or can't tell its duration.
- ``MediaPlayer`` starts a sound later than ``sdl3`` does; for short effects
  that need to start at once, use the ``sdl3`` provider.
- :attr:`~kivy.core.audio_output.Sound.pitch` changes the speed and keeps
  the pitch (``PlaybackParams``, Android 6+).
- :attr:`~kivy.core.audio_output.Sound.loop` uses a second ``MediaPlayer``
  that follows the first (``setNextMediaPlayer()``), which loops wav, flac,
  mp3, ogg and m4a without a gap. With a :attr:`pitch` other than 1, each
  pass starts at normal speed for a moment.
- A seek just after a sound (or a loop's next pass) starts can take effect
  a moment late: Android can silence a ``MediaPlayer`` seeked while its
  playback begins.
- ``http://`` and ``https://`` sources play through androidx.media3
  ExoPlayer, when the app includes it (the Maven dependency
  ``androidx.media3:media3-exoplayer``; ``-hls`` and ``-dash`` for those
  streams). :meth:`~kivy.core.audio_output.SoundLoader.load` returns at
  once; :attr:`~kivy.core.audio_output.Sound.length` is 0 until the
  stream's duration is known, and always for a live stream, and a stream
  that can't be opened, or fails while playing, dispatches ``on_error``.
  For a live stream, :meth:`~kivy.core.audio_output.Sound.get_pos` counts
  up from about 0 where :meth:`~kivy.core.audio_output.Sound.play` joined
  the stream, and :meth:`~kivy.core.audio_output.Sound.seek` does nothing.
  A stream that stalls stays in the ``'play'`` state while ExoPlayer
  retries. Without Media3, ``SoundLoader`` finds no provider for these
  URLs. See "Playing audio" in the Android packaging guide.
- A sound doesn't need Kivy's event loop: it plays, seeks and loops in a
  background service, and in an app paused in the background. ``on_eos``
  and ``on_error`` (and the ``on_stop`` after ``on_eos``) are dispatched on
  Kivy's thread in an app, from creating the :class:`~kivy.app.App` until
  it stops, and whenever Kivy's event loop runs, except while the app is
  paused. While it is paused, and elsewhere, as in a service, they are
  dispatched on a thread of the provider; keep those handlers short, as
  until one returns, other sounds' events wait and calls to any sound from
  other threads block. In a paused app, a handler that updates widgets can
  do so with :func:`~kivy.clock.mainthread`, which runs once the app
  resumes.

.. versionchanged:: 3.0.0
    Pause, ``on_eos``, ``on_error``, ``pitch``, gapless loops, and
    ``SoundLoadError`` from :meth:`~kivy.core.audio_output.Sound.load`;
    :meth:`stop` and the end of a sound dispatch ``on_stop``. ``http`` and
    ``https`` streams through Media3. Works without Kivy's event loop.
"""

__all__ = ("SoundAndroidPlayer", )

import collections
import functools
import heapq
import os
import sys
import threading
import time
import weakref

from jnius import autoclass, java_method, JavaException, PythonJavaClass
from kivy.clock import Clock
from kivy.core.audio_output import Sound, SoundLoader, SoundLoadError
from kivy.logger import Logger
from kivy.mobile._platform.android import get_app_context

api_version = autoclass("android.os.Build$VERSION").SDK_INT

MediaPlayer = autoclass("android.media.MediaPlayer")
AudioManager = autoclass("android.media.AudioManager")
Handler = autoclass("android.os.Handler")
HandlerThread = autoclass("android.os.HandlerThread")
Uri = autoclass("android.net.Uri")
if api_version >= 21:
    AudioAttributes = autoclass("android.media.AudioAttributes")
    AudioAttributesBuilder = autoclass("android.media.AudioAttributes$Builder")

# MediaPlayer.OnErrorListener's codes.
_ERRORS = {
    1: "unknown error",
    100: "media server died",
    200: "not valid for progressive playback",
    -1004: "I/O error",
    -1007: "malformed data",
    -1010: "unsupported format",
    -110: "timed out",
    -2147483648: "system error",
}


def _java_error(e):
    return getattr(e, "innermessage", None) or str(e)


class _Pump(PythonJavaClass):
    '''Runs the oldest function waiting, once per post.'''

    __javainterfaces__ = ["java/lang/Runnable"]
    __javacontext__ = "app"

    @java_method("()V")
    def run(self):
        fn = _waiting.popleft()
        try:
            fn()
        except Exception as e:
            Logger.warning("AudioAndroid: {}".format(_java_error(e)))


# MediaPlayer isn't thread safe: each player is created, called and calls
# its listeners on this one thread, which has the Looper the listeners
# need; ExoPlayers belong to it too. It never waits for Kivy's thread, so
# Kivy's thread can wait for it.
_handler = None
# One Runnable for the life of the app: Java only holds a pointer to it.
_pump = None
_waiting = collections.deque()


def _players_handler():
    global _handler, _pump
    if _handler is None:
        thread = HandlerThread("KivyAudio")
        thread.start()
        _handler = Handler(thread.getLooper())
        _pump = _Pump()
    return _handler


def _run(fn):
    '''Runs ``fn()`` on the players' thread, after everything posted
    before.'''
    handler = _players_handler()
    _waiting.append(fn)
    handler.post(_pump)


def _ask(fn):
    '''Runs ``fn()`` on the players' thread and returns its result, or
    raises its exception.'''
    done = threading.Event()
    outcome = []

    def run():
        try:
            outcome.append((fn(), None))
        except Exception as e:
            outcome.append((None, e))
        finally:
            done.set()

    _run(run)
    done.wait()
    result, error = outcome[0]
    if error is not None:
        raise error
    return result


# A sound's own work (a seek completing, the next pass of a loop, a held
# seek, a stream's state) runs on Kivy's thread through the Clock wherever
# Kivy's event loop will tick it (_use_clock()). Elsewhere, as in a
# background service or an app paused in the background, nothing ticks the
# Clock, and that work runs on the events thread instead. Either way it holds
# _lock, as every public method of a sound does. The players' thread never
# takes _lock, so a holder can still wait for that thread (_ask).
_lock = threading.RLock()

# How often the events thread checks that the Clock still runs, while calls
# wait on it. Once an app pauses, the Clock stops until it resumes.
_PAUSE_CHECK = 0.1


def _paused():
    '''Whether Kivy's window is paused, as an app in the background is: its
    event loop then waits in the window until the app resumes.'''
    base = sys.modules.get("kivy.base")
    window = getattr(base.EventLoop, "window", None) if base else None
    return bool(getattr(window, "_pause_loop", False))


def _use_clock():
    '''Whether Kivy's event loop will tick the Clock: it runs, or an App
    exists, and its window isn't paused. An App exists from its creation
    until it stops, so this covers build() and on_start, which run before
    the event loop starts.'''
    if _paused():
        return False
    app = sys.modules.get("kivy.app")
    if app is not None and app.App.get_running_app() is not None:
        return True
    base = sys.modules.get("kivy.base")
    return base is not None and base.EventLoop.status == "started"


def _locked(method):
    @functools.wraps(method)
    def locked(self, *args, **kwargs):
        with _lock:
            return method(self, *args, **kwargs)
    return locked


class _Call:
    '''A call _call_later() scheduled. Runs once, holding _lock, unless
    cancel() came first.'''

    def __init__(self, fn):
        self._fn = fn
        # The Clock's event, once the call was given to the Clock.
        self._event = None
        # (due, count): when it is due, and its place among calls due
        # together.
        self._key = None

    def cancel(self):
        self._fn = None
        if self._event is not None:
            self._event.cancel()

    def __call__(self, *args):
        with _lock:
            fn, self._fn = self._fn, None
            if fn is not None:
                fn()


class _EventsThread:
    '''Runs calls when they are due, in the order they were added, on one
    daemon thread started on first use.

    It also watches the calls given to the Clock. Once the Clock stops, as
    when the app pauses, it runs those calls itself. A call that comes due
    once the Clock runs again goes to the Clock.'''

    def __init__(self):
        self._condition = threading.Condition()
        # (due, count, call), count keeping the order of calls due together.
        self._queue = []
        self._count = 0
        self._thread = None
        # Calls given to the Clock that may not have run yet.
        self._on_clock = set()

    def add(self, delay, call):
        with self._condition:
            heapq.heappush(self._queue, self._keyed(delay, call) + (call,))
            self._wake()

    def watch(self, delay, call):
        with self._condition:
            self._keyed(delay, call)
            self._on_clock.add(call)
            self._wake()

    def _keyed(self, delay, call):
        self._count += 1
        call._key = (time.monotonic() + delay, self._count)
        return call._key

    def _wake(self):
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._loop, name="KivyAudioEvents", daemon=True)
            self._thread.start()
        self._condition.notify()

    def _take_over_from_clock(self):
        waiting = [call for call in self._on_clock if call._fn is not None]
        if not _use_clock():
            for call in waiting:
                heapq.heappush(self._queue, call._key + (call,))
            waiting = []
        self._on_clock = set(waiting)

    def _next_call(self):
        condition, queue = self._condition, self._queue
        with condition:
            while True:
                if self._on_clock:
                    self._take_over_from_clock()
                if queue and queue[0][0] <= time.monotonic():
                    call = heapq.heappop(queue)[2]
                    if call._fn is None:
                        continue
                    if not _use_clock():
                        return call
                    if call._event is None:
                        call._event = Clock.schedule_once(call)
                    self._on_clock.add(call)
                    continue
                wait = queue[0][0] - time.monotonic() if queue else None
                if self._on_clock:
                    wait = _PAUSE_CHECK if wait is None else min(
                        wait, _PAUSE_CHECK)
                condition.wait(wait)

    def _loop(self):
        while True:
            call = self._next_call()
            try:
                call()
            except Exception:
                Logger.exception("AudioAndroid: a callback failed")


_events = _EventsThread()


def _call_later(fn, delay=0.):
    '''Runs ``fn()`` holding _lock, ``delay`` seconds from now: on Kivy's
    thread through the Clock if _use_clock(), else on the events thread,
    which also runs it if the app pauses before the Clock does. Returns a
    _Call, to cancel it. Safe to call from any thread.'''
    call = _Call(fn)
    if _use_clock():
        call._event = Clock.schedule_once(call, delay)
        _events.watch(delay, call)
    else:
        _events.add(delay, call)
    return call


# A player's decoder starts with its first start(). A seekTo() that lands
# while the decoder reports its first output format loses the format, and
# the player stays silent until reset (Android issue 593149488). That is
# over once the position moves; this long after the first start() it is
# over too, even if the player was paused at once.
_FIRST_OUTPUT_WAIT = 0.5


# On the players' thread from here to SoundAndroidPlayer.

def _new_player(listener, volume):
    player = MediaPlayer()
    _set_attributes(player, volume)
    player.setOnCompletionListener(listener)
    player.setOnErrorListener(listener)
    player.setOnPreparedListener(listener)
    player.setOnSeekCompleteListener(listener)
    return player


def _set_attributes(player, volume):
    if api_version >= 21:
        player.setAudioAttributes(
            AudioAttributesBuilder()
            .setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
            .build())
    else:
        player.setAudioStreamType(AudioManager.STREAM_MUSIC)
    player.setVolume(volume, volume)


def _set_source(player, source, context):
    if context is not None:
        player.setDataSource(context, Uri.parse(source))
    else:
        player.setDataSource(source)


def _release_now(players):
    for player in players:
        player.setOnCompletionListener(None)
        player.setOnErrorListener(None)
        player.setOnPreparedListener(None)
        player.setOnSeekCompleteListener(None)
        player.release()


def _playing(players):
    states = []
    for player in list(players):
        try:
            states.append(bool(player.isPlaying()))
        except JavaException:
            # Released, or in the error state.
            states.append(False)
    return states


_STREAM_SCHEMES = ("http", "https")

_MISSING_MEDIA3 = (
    "http and https sources play through androidx.media3 ExoPlayer, which "
    "is not in this app. Add the Maven dependency "
    "androidx.media3:media3-exoplayer to the Android build; in a release "
    "build with R8, also the keep rule "
    "\"-keep class androidx.media3.** { *; }\". See \"Playing audio\" in "
    "the Android packaging guide.")


class _Media3:
    '''The androidx.media3 classes the stream backend uses. They are only in
    the APK when the app declares the Maven dependency, so they are resolved
    on first use rather than at import.'''

    def __init__(self):
        self.Builder = autoclass("androidx.media3.exoplayer.ExoPlayer$Builder")
        self.MediaItem = autoclass("androidx.media3.common.MediaItem")
        self.AudioAttributesBuilder = autoclass(
            "androidx.media3.common.AudioAttributes$Builder")
        self.PlaybackParameters = autoclass(
            "androidx.media3.common.PlaybackParameters")
        self.Period = autoclass("androidx.media3.common.Timeline$Period")
        C = autoclass("androidx.media3.common.C")
        self.USAGE_MEDIA = C.USAGE_MEDIA
        self.AUDIO_CONTENT_TYPE_MUSIC = C.AUDIO_CONTENT_TYPE_MUSIC
        Player = autoclass("androidx.media3.common.Player")
        self.STATE_IDLE = Player.STATE_IDLE
        self.STATE_READY = Player.STATE_READY
        self.STATE_ENDED = Player.STATE_ENDED
        self.REPEAT_MODE_OFF = Player.REPEAT_MODE_OFF
        self.REPEAT_MODE_ONE = Player.REPEAT_MODE_ONE

_media3 = None


def _get_media3():
    '''The Media3 classes, or None when the app doesn't include Media3.'''
    global _media3
    if _media3 is None:
        try:
            _media3 = _Media3()
        except Exception as e:
            Logger.debug("AudioAndroid: no Media3: {}".format(_java_error(e)))
            Logger.info("AudioAndroid: " + _MISSING_MEDIA3)
            _media3 = False
    return _media3 or None


def _is_stream(source):
    return source.split("://", 1)[0].lower() in _STREAM_SCHEMES \
        if "://" in source else False


def _describe_error(error):
    '''One line for a ``PlaybackException``: its code name, its message, and
    the message of its cause, which is usually the specific one (an HTTP
    status, a host name).'''
    message = error.getErrorCodeName()
    if error.getMessage():
        message += ": {}".format(error.getMessage())
    cause = error.getCause()
    if cause is not None and cause.getMessage():
        message += " ({})".format(cause.getMessage())
    return message


class _Stream:
    '''An ExoPlayer for one http or https source.

    ExoPlayer may only be called on the thread it belongs to, here the
    players' thread. Every call is posted there in order, and a snapshot
    of the player's state is read there when Kivy's thread asks for one
    (:meth:`request_poll`), so Kivy's thread doesn't wait for a stream.
    '''

    def __init__(self, source, volume, speed, loop):
        media3 = _get_media3()
        if media3 is None:
            raise SoundLoadError(_MISSING_MEDIA3)
        context = get_app_context()
        if context is None:
            raise SoundLoadError("no Android Context to create a player in")
        self._lock = threading.Lock()
        self._snapshot = None
        self._async_error = None
        self._seq = 0
        self._applied_seq = 0
        self._poll_pending = False
        self.released = False
        try:
            builder = media3.Builder(context)
            builder.setLooper(_players_handler().getLooper())
            # No audio focus: the MediaPlayer backend doesn't request it
            # either.
            builder.setAudioAttributes(
                media3.AudioAttributesBuilder()
                .setUsage(media3.USAGE_MEDIA)
                .setContentType(media3.AUDIO_CONTENT_TYPE_MUSIC)
                .build(), False)
            self._player = builder.build()
            self._period = media3.Period()
            item = media3.MediaItem.fromUri(source)
            parameters = media3.PlaybackParameters(float(speed))
        except JavaException as e:
            raise SoundLoadError(
                "could not create the player: {}".format(_java_error(e)))
        repeat = media3.REPEAT_MODE_ONE if loop else media3.REPEAT_MODE_OFF

        def prepare(player):
            player.setVolume(float(volume))
            player.setPlaybackParameters(parameters)
            player.setRepeatMode(repeat)
            player.setMediaItem(item)
            player.prepare()

        # A failure to open the URL comes later, through the snapshot.
        self.prepare_seq = self.post(prepare)

    def post(self, fn):
        '''Runs ``fn(player)`` on the players' thread, after everything posted
        before. Returns its sequence number; snapshots taken after it ran
        have a ``seq`` at least as high.'''
        player = self._player
        self._seq += 1
        seq = self._seq

        def run():
            try:
                if not self.released:
                    fn(player)
            except Exception as e:
                with self._lock:
                    if self._async_error is None:
                        self._async_error = str(e)
            finally:
                self._applied_seq = seq

        _run(run)
        return seq

    def request_poll(self):
        if self._poll_pending or self.released:
            return
        self._poll_pending = True
        _run(self._poll)

    def _poll(self):
        # On the players' thread.
        try:
            if self.released:
                return
            player = self._player
            error = player.getPlayerError()
            live = player.isCurrentMediaItemLive()
            position = max(0, player.getCurrentPosition())
            if live:
                # The position is within the live window, which moves on
                # as the stream plays; the stream's own timeline (the
                # period's) doesn't go back.
                timeline = player.getCurrentTimeline()
                if not timeline.isEmpty():
                    period = timeline.getPeriod(
                        player.getCurrentPeriodIndex(), self._period)
                    position -= period.getPositionInWindowMs()
            snapshot = {
                "seq": self._applied_seq,
                "time": time.monotonic(),
                "state": player.getPlaybackState(),
                "playing": player.isPlaying(),
                "position": position / 1000.,
                # C.TIME_UNSET, a large negative number, until known.
                "duration": max(0, player.getDuration()) / 1000.,
                "live": live,
                "error": None if error is None else _describe_error(error),
            }
            with self._lock:
                self._snapshot = snapshot
        except Exception as e:
            with self._lock:
                if self._async_error is None:
                    self._async_error = str(e)
        finally:
            self._poll_pending = False

    def read(self):
        '''The latest snapshot (or None) and any error from a posted call.'''
        with self._lock:
            return self._snapshot, self._async_error

    def clear_error(self):
        with self._lock:
            self._async_error = None

    def release(self):
        if self.released:
            return
        self.released = True
        player = self._player
        # Calls posted earlier run first and find the stream released.
        _run(player.release)


def _start_stream(player):
    # On the players' thread. ExoPlayer's play() continues from the current
    # position, so it seeks first.
    if player.getPlaybackState() == _media3.STATE_IDLE:
        # After an error, or a live stream that stop() disconnected.
        player.seekToDefaultPosition()
        player.prepare()
    elif player.isCurrentMediaItemLive():
        # Restart at the live edge.
        player.stop()
        player.seekToDefaultPosition()
        player.prepare()
    else:
        player.seekTo(0)
    player.play()


def _rewind_stream(player):
    # On the players' thread.
    player.pause()
    if player.isCurrentMediaItemLive():
        # Position 0 is outside a live window: disconnect instead, and
        # _start_stream() reconnects at the live edge.
        player.stop()
    else:
        player.seekTo(0)


class _Listener(PythonJavaClass):
    '''Completion, errors, asynchronous preparation and seeks of one of a
    sound's players, called on the players' thread. Holds the sound weakly;
    the sound handles them through _call_later().'''

    __javainterfaces__ = ["android/media/MediaPlayer$OnCompletionListener",
                          "android/media/MediaPlayer$OnErrorListener",
                          "android/media/MediaPlayer$OnPreparedListener",
                          "android/media/MediaPlayer$OnSeekCompleteListener"]
    __javacontext__ = "app"

    def __init__(self, sound, index, **kwargs):
        super(_Listener, self).__init__(**kwargs)
        self._sound = weakref.ref(sound)
        self._index = index

    def _post(self, name, *args):
        sound = self._sound()
        if sound is not None:
            sound._post(getattr(sound, name), self._index, *args)

    @java_method("(Landroid/media/MediaPlayer;)V")
    def onCompletion(self, mp):
        sound = self._sound()
        if sound is not None:
            # In order with the calls the sound posted: the last start()
            # that ran, and which players play now.
            self._post("_on_completion", sound._started_seq,
                       _playing(sound._players))

    @java_method("(Landroid/media/MediaPlayer;II)Z")
    def onError(self, mp, what, extra):
        self._post("_on_native_error", what, extra)
        # Handled: no completion follows.
        return True

    @java_method("(Landroid/media/MediaPlayer;)V")
    def onPrepared(self, mp):
        self._post("_on_prepared")

    @java_method("(Landroid/media/MediaPlayer;)V")
    def onSeekComplete(self, mp):
        self._post("_on_seek_complete")


def _release(players, listeners):
    # The listeners are an argument so they stay alive while Java holds
    # them.
    released, held = list(players), list(listeners)

    def release():
        _release_now(released)
        del held[:]

    _run(release)
    del players[:]
    del listeners[:]


class SoundAndroidPlayer(Sound):
    _provider_name = 'android'

    @staticmethod
    def extensions():
        extensions = ("mp3", "mp4", "aac", "3gp", "flac", "mkv", "wav",
                      "ogg", "m4a", "gsm", "mid", "xmf", "mxmf", "rtttl",
                      "rtx", "ota", "imy")
        if api_version >= 21:
            # Ogg Opus needs Android 5+
            extensions += ("opus",)
        return extensions

    @staticmethod
    def schemes():
        # content:// URIs are resolved by Android's ContentResolver. SDL3
        # can open them too, but its audio device pauses with the activity,
        # which stops playback. http and https need Media3.
        if _get_media3() is None:
            return ("content",)
        return ("content",) + _STREAM_SCHEMES

    def __init__(self, **kwargs):
        # The ExoPlayer for an http or https source, instead of the
        # MediaPlayers.
        self._stream = None
        self._stream_event = None
        self._stream_release = None
        # (sequence number, position) that get_pos() reports until a
        # snapshot taken after that call arrives.
        self._override = None
        self._play_seq = 0
        self._error_reported = False
        # Whether the stream was ever ready; a URL that fails before that
        # can't be opened, and play() does nothing afterwards.
        self._stream_opened = False
        self._open_failed = False
        # One player, and a second while looping; _cur is the one playing.
        self._players = []
        self._listeners = []
        self._cur = 0
        # The other player while it prepares, then once it is queued with
        # setNextMediaPlayer().
        self._arming = None
        self._next = None
        self._context = None
        self._duration = 0.
        # Releases the players when unloaded, or when the sound is
        # collected without unload().
        self._release = None
        self._speed = 1.
        self._passes = 0
        self._passes_since = 0.
        # The next player takes over when the previous pass is decoded,
        # up to 0.5 s before it is heard, and reports wrong positions
        # until its own pass is heard. Until _settled, positions follow
        # on from _anchor, the (time, position) last read.
        self._anchor = None
        self._settled = 0.
        self._paused_at = 0.
        self._paused_since = 0.
        # Each start() posted is numbered; _started_seq is the last one
        # that ran, set on the players' thread.
        self._start_seq = 0
        self._started_seq = 0
        # Whether the current player hasn't started since it was prepared;
        # then, until its seeks are safe, when it first started and its
        # position then (ms, set on the players' thread). See
        # _FIRST_OUTPUT_WAIT.
        self._unstarted = False
        self._fresh_since = None
        self._first_pos = 0
        # A seek held until then (_Call).
        self._held_seek = None
        self._reset_transport()
        super(SoundAndroidPlayer, self).__init__(**kwargs)

    @property
    def _mediaplayer(self):
        if self._players:
            return self._players[self._cur]
        return None

    @_locked
    def load(self):
        self.unload()
        source = self.source
        if not source:
            return
        if _is_stream(source):
            self._load_stream()
            return
        context = None
        if source.startswith("content://"):
            context = get_app_context()
            if context is None:
                raise SoundLoadError(
                    "content:// URIs need an Android Context, and none is "
                    "available (no Activity and the bootstrap exposes no "
                    "get_context())")
        self._context = context
        self._release = weakref.finalize(
            self, _release, self._players, self._listeners)
        listener = _Listener(self, 0)
        volume = float(self.volume)

        def open_source():
            player = _new_player(listener, volume)
            try:
                _set_source(player, source, context)
                player.prepare()
                return player, player.getDuration()
            except Exception:
                _release_now([player])
                raise

        try:
            player, duration = _ask(open_source)
        except JavaException as e:
            raise SoundLoadError(_java_error(e))
        self._players.append(player)
        self._listeners.append(listener)
        if duration < 0 or self._too_big(duration):
            raise SoundLoadError("Android can't tell the duration; the file "
                                 "may be damaged")
        self._duration = duration / 1000.
        self._speed = 1.
        self._unstarted = True
        if self.loop:
            self._arm()

    @_locked
    def unload(self):
        if self._stream is not None:
            self._stream_event.cancel()
            self._stream_release()
            self._stream = self._stream_event = self._stream_release = None
            self._override = None
            self._stream_opened = self._open_failed = False
        if self._release is not None:
            self._release()
            self._release = None
        self._cur = 0
        self._arming = self._next = None
        self._duration = 0.
        self._unstarted = False
        self._fresh_since = None
        self._reset_transport()
        super(SoundAndroidPlayer, self).unload()

    @_locked
    def play(self):
        if self._open_failed:
            return
        if self.state != 'stop':
            self.stop()
        if self._stream is not None:
            self._stream_play()
            super(SoundAndroidPlayer, self).play()
            return
        if not self._players:
            return
        if self._seek_target != 0. and (self._seeking or self._moved):
            self._seek_to(0.)
        self._anchor = None
        self._settled = 0.
        self._start()
        super(SoundAndroidPlayer, self).play()
        self._mark_start(0.)
        self._count_passes_from_now()

    @_locked
    def stop(self):
        if self.state == 'stop':
            return
        if self._stream is not None:
            self._stream.post(_rewind_stream)
        elif self._players:
            self._rewind()
        super(SoundAndroidPlayer, self).stop()

    @_locked
    def pause(self):
        if self.state != 'play':
            return
        if self._stream is not None:
            position = self.get_pos()
            snapshot, _ = self._stream.read()
            # The player pauses a little later, and get_pos() lags it;
            # it goes back to the position reported now.
            target = (int(position * 1000)
                      if snapshot is not None and not snapshot["live"]
                      else None)

            def pause(player):
                player.pause()
                if target is not None:
                    player.seekTo(target)

            self._override = (self._stream.post(pause), position)
        elif self._players:
            self._paused_at = self.get_pos()
            self._paused_since = time.monotonic()
            self._halt()
        super(SoundAndroidPlayer, self).pause()

    @_locked
    def resume(self):
        if self.state != 'pause':
            return
        if self._stream is not None:
            self._stream.post(lambda player: player.play())
        elif self._players:
            now = time.monotonic()
            if self._paused_since < self._settled:
                self._settled += now - self._paused_since
                self._anchor = (now, self._paused_at)
            self._start()
        super(SoundAndroidPlayer, self).resume()
        self._count_passes_from_now(self._paused_at)

    @_locked
    def seek(self, position):
        if self._stream is not None:
            self._stream_seek(max(0., float(position)))
            return
        if not self._players:
            return
        position = max(0., float(position))
        self._seek_to(position)
        if self.state == 'play':
            self._start()
        self._anchor = None
        self._settled = 0.
        if self.state == 'pause':
            self._paused_at = position
        self._mark_start(position)
        self._count_passes_from_now(position)

    @_locked
    def get_pos(self):
        if self._stream is not None:
            return self._stream_pos()
        if not self._players or self.state == 'stop':
            return 0
        if self.state == 'pause':
            return self._paused_at
        if self._seek_target is not None:
            # The player doesn't play while it seeks.
            return self._seek_target
        now = time.monotonic()
        if self._anchor is not None and now < self._settled:
            then, position = self._anchor
            position += (now - then) * self._speed
            length = self.length
            return position % length if length > 0 else position
        position = _ask(self._mediaplayer.getCurrentPosition) / 1000.
        floor = self._floor
        if floor is not None and floor - 0.25 < position < floor:
            position = floor
        self._floor = position
        self._anchor = (now, position)
        return position

    @_locked
    def on_volume(self, instance, volume):
        volume = float(volume)
        if self._stream is not None:
            self._stream.post(lambda player: player.setVolume(volume))
            return
        # Not while it prepares; _on_prepared() sets it.
        players = [player for index, player in enumerate(self._players)
                   if index != self._arming]
        if not players:
            return

        def set_volume():
            for player in players:
                player.setVolume(volume, volume)

        _run(set_volume)

    @_locked
    def on_pitch(self, instance, pitch):
        if self._stream is not None:
            position = self.get_pos()
            parameters = _media3.PlaybackParameters(float(pitch))
            seq = self._stream.post(
                lambda player: player.setPlaybackParameters(parameters))
            if self.state != 'stop':
                # Positions follow on from here at the new speed.
                self._override = (seq, position)
            return
        # _start() sets the speed of a player that isn't started yet.
        if self._players and self.state == 'play' and self._started:
            self._anchor = (time.monotonic(), self.get_pos())
            self._apply_speed()

    @_locked
    def on_loop(self, instance, loop):
        if self._stream is not None:
            mode = (_media3.REPEAT_MODE_ONE if loop
                    else _media3.REPEAT_MODE_OFF)
            self._stream.post(lambda player: player.setRepeatMode(mode))
            return
        if not self._players:
            return
        if loop:
            self._arm()
        elif self._next is not None:
            _run(lambda player=self._mediaplayer:
                 player.setNextMediaPlayer(None))
            self._next = None

    @_locked
    def _get_length(self):
        if self._stream is not None:
            snapshot, _ = self._stream.read()
            if snapshot is None or snapshot["live"]:
                return 0.
            return snapshot["duration"]
        if self._players:
            return max(0., self._duration)
        return super(SoundAndroidPlayer, self)._get_length()

    def _post(self, callback, *args):
        # Like Sound._post(), which needs the Clock to tick; see
        # _call_later().
        generation = self._generation

        def run():
            if self._generation == generation:
                callback(*args)

        _call_later(run)

    # http and https, through Media3

    def _load_stream(self):
        # Returns at once; a URL that can't be opened gives on_error (C2).
        stream = _Stream(self.source, self.volume, self.pitch, self.loop)
        self._stream = stream
        self._stream_release = weakref.finalize(self, stream.release)
        self._error_reported = False
        self._stream_opened = self._open_failed = False
        self._play_seq = 0
        self._override = None
        stream.request_poll()
        self._poll_stream()

    def _poll_stream(self):
        # Every 1/20 s until unload(). Holds the sound weakly, so a sound
        # dropped without unload() is still collected, releasing its stream.
        ref, stream = weakref.ref(self), self._stream

        def poll():
            sound = ref()
            if sound is not None and sound._stream is stream:
                # Before _check_stream(), which may unload the sound.
                sound._poll_stream()
                sound._check_stream()

        self._stream_event = _call_later(poll, 1 / 20.)

    def _check_stream(self, dt=None):
        stream = self._stream
        if stream is None:
            return
        stream.request_poll()
        snapshot, error = stream.read()
        if (error is None and snapshot is not None
                and snapshot["seq"] >= stream.prepare_seq):
            error = snapshot["error"]
        if error is not None:
            if not self._error_reported:
                self._error_reported = True
                stream.post(lambda player: player.pause())
                if not self._stream_opened:
                    self._open_failed = True
                    self._do_error(error)
                elif self.state == 'stop':
                    # Already reported, as damaged data, when playback
                    # ended early; play() tries again.
                    Logger.debug("AudioAndroid: stopped stream failed: "
                                 "{} ({})".format(error, self.source))
                else:
                    self._do_error(error)
            return
        if (snapshot is not None and snapshot["seq"] >= stream.prepare_seq
                and snapshot["state"] in (_media3.STATE_READY,
                                          _media3.STATE_ENDED)):
            self._stream_opened = True
        if (snapshot is None or snapshot["state"] != _media3.STATE_ENDED
                or self.state != 'play' or snapshot["seq"] < self._play_seq):
            return
        if self.loop:
            # loop was turned on as the last pass ended.
            self._play_seq = stream.post(_start_stream)
            self._mark_start(0.)
        else:
            self._do_eos()

    def _stream_play(self):
        stream = self._stream
        seq = stream.post(_start_stream)
        if self._error_reported:
            # _start_stream prepares the player again.
            stream.clear_error()
            stream.prepare_seq = seq
            self._error_reported = False
        self._play_seq = seq
        self._override = (seq, 0.)

    def _stream_seek(self, position):
        snapshot, _ = self._stream.read()
        if snapshot is not None and snapshot["live"]:
            Logger.debug("AudioAndroid: seek() ignored on the live stream "
                         "{}".format(self.source))
            return
        target = int(position * 1000)
        seq = self._stream.post(lambda player: player.seekTo(target))
        if self.state != 'stop':
            self._override = (seq, position)
            self._mark_start(position)

    def _stream_pos(self):
        if self.state == 'stop':
            return 0
        snapshot, _ = self._stream.read()
        override = self._override
        if override is not None:
            if snapshot is None or snapshot["seq"] < override[0]:
                return override[1]
            self._override = None
        if snapshot is None:
            return 0
        position = snapshot["position"]
        if self.state == 'play' and snapshot["playing"]:
            # Snapshots come every 50 ms; positions in between follow on.
            position += (time.monotonic() - snapshot["time"]) * self.pitch
            length = snapshot["duration"]
            if length > 0 and not snapshot["live"]:
                position = (position % length if self.loop
                            else min(position, length))
        return position

    def _too_big(self, duration):
        # Android reads one frame of an ADTS file whose data is damaged,
        # and reports its length; a real sound under 0.1 s is far smaller
        # than a megabyte per second.
        source = self.source
        if (duration >= 100 or self._context is not None or "://" in source
                or source.lower().endswith(".wav")):
            return False
        try:
            size = os.path.getsize(source)
        except OSError:
            return False
        return size > 1000 * max(duration, 1)

    def _arm(self):
        '''Prepares the other player to follow the current one;
        _on_prepared() queues it.'''
        if self._arming is not None or self._next is not None:
            return
        other = 1 - self._cur
        source, context = self.source, self._context
        volume = float(self.volume)
        if other < len(self._players):
            player = self._players[other]

            def reset():
                player.reset()
                _set_attributes(player, volume)
        else:
            listener = _Listener(self, other)
            player = _ask(lambda: _new_player(listener, volume))
            self._players.append(player)
            self._listeners.append(listener)

            def reset():
                pass

        post = self._post

        def prepare():
            try:
                reset()
                _set_source(player, source, context)
                player.prepareAsync()
            except JavaException as e:
                post(self._on_arm_failed, other, _java_error(e))

        self._arming = other
        _run(prepare)

    def _reset_transport(self):
        # Whether the current player is started, and its seek: the target
        # (s) last asked for, and one waiting for the seek in progress.
        self._started = False
        self._start_pending = False
        self._seeking = False
        self._seek_queued = None
        self._seek_target = None
        # Whether the player may have moved from 0 since it was prepared.
        self._moved = False
        # The last position (s) read from the player. Early in a pass its
        # position runs ahead of the sound, then steps back once, by about
        # 50 ms; get_pos() reports this until the player catches up.
        self._floor = None
        if self._held_seek is not None:
            self._held_seek.cancel()
            self._held_seek = None

    def _start(self):
        # A player started before its seek completes can play from the
        # old position, or complete at once.
        if self._seeking:
            self._start_pending = True
            return
        self._start_seq += 1
        seq, player = self._start_seq, self._mediaplayer
        first, self._unstarted = self._unstarted, False

        def start():
            if first:
                self._first_pos = player.getCurrentPosition()
            player.start()
            self._started_seq = seq

        _run(start)
        if first:
            self._fresh_since = time.monotonic()
        self._started = self._moved = True
        self._apply_speed()

    def _halt(self):
        self._start_pending = False
        if self._started:
            _run(self._mediaplayer.pause)
            self._started = False

    def _rewind(self):
        # Pausing at 0 keeps the player prepared; MediaPlayer.stop() would
        # need another prepare() before start().
        self._halt()
        self._seek_to(0.)

    def _seek_to(self, position):
        '''Pauses the current player and seeks it to position (s). One seek
        at a time, so each gets a completion: MediaPlayer keeps only the
        last of the seeks waiting, and drops it if it goes where the one
        before it went.'''
        if self._started:
            _run(self._mediaplayer.pause)
            self._started = False
        self._seek_target = position
        self._floor = None
        target = int(position * 1000)
        if self._seeking:
            self._seek_queued = target
            return
        self._seeking = True
        wait = self._seek_wait()
        if wait > 0:
            self._seek_queued = target
            self._held_seek = _call_later(self._release_seek, wait)
            return
        _run(lambda player=self._mediaplayer: player.seekTo(target))

    def _seek_wait(self):
        '''Seconds until the current player can seek; see
        _FIRST_OUTPUT_WAIT.'''
        if self._fresh_since is None:
            return 0.
        wait = self._fresh_since + _FIRST_OUTPUT_WAIT - time.monotonic()
        player = self._mediaplayer
        if wait <= 0 or _ask(
                lambda: player.getCurrentPosition() != self._first_pos):
            self._fresh_since = None
            return 0.
        return wait

    def _release_seek(self, dt=None):
        self._held_seek = None
        self._fresh_since = None
        target, self._seek_queued = self._seek_queued, None
        if target is not None and self._players:
            _run(lambda player=self._mediaplayer: player.seekTo(target))

    def _apply_speed(self):
        # With a speed other than 0, setPlaybackParams() also starts
        # playback, so it's only called while playing.
        speed = float(self.pitch)
        if api_version < 23 or speed == self._speed or speed <= 0:
            return
        player = self._mediaplayer

        def set_speed():
            player.setPlaybackParams(
                player.getPlaybackParams().setSpeed(speed))

        _run(set_speed)
        self._speed = speed

    def _count_passes_from_now(self, position=0.):
        # Counted as if the current pass had played from 0: from position,
        # it has only the rest of the pass left to play.
        self._passes = 0
        self._passes_since = time.monotonic() - position / self._pass_speed()

    def _settle(self):
        # The new pass is heard once the rest of the previous one has
        # played, and its position is right about 0.25 s after that.
        length = self.length
        if self._anchor is None or length <= 0:
            self._settled = 0.
            return
        now = time.monotonic()
        then, position = self._anchor
        position = (position + (now - then) * self._speed) % length
        self._anchor = (now, position)
        self._settled = now + (length - position) / self._speed + 0.35

    def _passed(self):
        # Looping a damaged file: each pass ends at once, so the passes
        # add up to far more than the time played.
        self._passes += 1
        expected = self._passes * max(self.length, 0.05) / self._pass_speed()
        if expected > time.monotonic() - self._passes_since + 5:
            self._fail("each pass of the loop ends at once; the file may be "
                       "damaged")

    def _pass_speed(self):
        return max(float(self.pitch) if api_version >= 23 else 1., 0.01)

    def _fail(self, text):
        if self._release is not None:
            self._release()
            self._release = None
        self._arming = self._next = None
        self._reset_transport()
        self._do_error(text)

    def _on_arm_failed(self, index, text):
        if index != self._arming:
            return
        self._arming = None
        Logger.debug("AudioAndroid: can't prepare the next pass of "
                     "{}: {}".format(self.source, text))

    def _on_prepared(self, index):
        if index != self._arming:
            return
        self._arming = None
        volume = float(self.volume)
        player = self._players[index]
        follow = self.loop and index != self._cur
        current = self._mediaplayer

        def queue():
            player.setVolume(volume, volume)
            if follow:
                current.setNextMediaPlayer(player)

        _run(queue)
        if follow:
            self._next = index

    def _on_seek_complete(self, index):
        if index != self._cur or not self._players or not self._seeking \
                or self._held_seek is not None:
            return
        target, self._seek_queued = self._seek_queued, None
        if target is not None:
            _run(lambda player=self._mediaplayer: player.seekTo(target))
            return
        self._seeking = False
        self._seek_target = None
        if self._start_pending:
            self._start_pending = False
            self._start()

    def _on_completion(self, index, started_seq, playing):
        if index != self._cur or not self._players:
            return
        if started_seq != self._start_seq:
            # Started again (play() or resume()) after it completed.
            return
        following, self._next = self._next, None
        if following is not None and following < len(playing) \
                and playing[following]:
            # The next player took over without a gap.
            if self.state == 'play':
                self._settle()
            self._cur = following
            self._speed = 1.
            self._reset_transport()
            # Started by the player before it, from 0.
            self._fresh_since = time.monotonic()
            self._first_pos = 0
            self._started = self._moved = True
            if self.state == 'play':
                self._apply_speed()
                self._passed()
            elif self.state == 'pause':
                self._halt()
            else:
                self._rewind()
        elif self.state != 'play' or not self._started:
            # Stopped, paused or seeking since it completed.
            return
        elif self.loop:
            # The next pass wasn't ready in time.
            self._seek_to(0.)
            self._start()
            self._passed()
        else:
            self._started = False
            self._do_eos()
            return
        if self.loop and self._players:
            self._arm()

    def _on_native_error(self, index, what, extra):
        if not self._players:
            return
        text = "MediaPlayer error: {} ({}, {})".format(
            _ERRORS.get(extra) or _ERRORS.get(what, "error"), what, extra)
        if index != self._cur:
            # The player prepared for the next pass: loop without it.
            Logger.debug("AudioAndroid: next pass of {}: {}".format(
                self.source, text))
            if index == self._next:
                _run(lambda player=self._mediaplayer:
                     player.setNextMediaPlayer(None))
            self._arming = self._next = None
            return
        if self.state == 'stop':
            return
        # The player is unusable after an error.
        self._fail(text)


SoundLoader.register(SoundAndroidPlayer)
