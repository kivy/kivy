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

.. versionchanged:: 3.0.0
    Pause, ``on_eos``, ``on_error``, ``pitch``, gapless loops, and
    ``SoundLoadError`` from :meth:`~kivy.core.audio_output.Sound.load`;
    :meth:`stop` and the end of a sound dispatch ``on_stop``.
"""

__all__ = ("SoundAndroidPlayer", )

import collections
import os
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
# need. It never waits for Kivy's thread, so Kivy's thread can wait for it.
_handler = None
# One Runnable for the life of the app: Java only holds a pointer to it.
_pump = None
_waiting = collections.deque()


def _run(fn):
    '''Runs ``fn()`` on the players' thread, after everything posted
    before.'''
    global _handler, _pump
    if _handler is None:
        thread = HandlerThread("KivyAudio")
        thread.start()
        _handler = Handler(thread.getLooper())
        _pump = _Pump()
    _waiting.append(fn)
    _handler.post(_pump)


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


class _Listener(PythonJavaClass):
    '''Completion, errors, asynchronous preparation and seeks of one of a
    sound's players, called on the players' thread. Holds the sound weakly;
    the sound handles them on Kivy's thread.'''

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
        # which stops playback.
        return ("content",)

    def __init__(self, **kwargs):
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
        # A seek held until then (Clock event).
        self._held_seek = None
        self._reset_transport()
        super(SoundAndroidPlayer, self).__init__(**kwargs)

    @property
    def _mediaplayer(self):
        if self._players:
            return self._players[self._cur]
        return None

    def load(self):
        self.unload()
        source = self.source
        if not source:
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

    def unload(self):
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

    def play(self):
        if self.state != 'stop':
            self.stop()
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

    def stop(self):
        if self.state == 'stop':
            return
        if self._players:
            self._rewind()
        super(SoundAndroidPlayer, self).stop()

    def pause(self):
        if self.state != 'play':
            return
        if self._players:
            self._paused_at = self.get_pos()
            self._paused_since = time.monotonic()
            self._halt()
        super(SoundAndroidPlayer, self).pause()

    def resume(self):
        if self.state != 'pause':
            return
        if self._players:
            now = time.monotonic()
            if self._paused_since < self._settled:
                self._settled += now - self._paused_since
                self._anchor = (now, self._paused_at)
            self._start()
        super(SoundAndroidPlayer, self).resume()
        self._count_passes_from_now()

    def seek(self, position):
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
        self._count_passes_from_now()

    def get_pos(self):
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

    def on_volume(self, instance, volume):
        volume = float(volume)
        # Not while it prepares; _on_prepared() sets it.
        players = [player for index, player in enumerate(self._players)
                   if index != self._arming]
        if not players:
            return

        def set_volume():
            for player in players:
                player.setVolume(volume, volume)

        _run(set_volume)

    def on_pitch(self, instance, pitch):
        # _start() sets the speed of a player that isn't started yet.
        if self._players and self.state == 'play' and self._started:
            self._anchor = (time.monotonic(), self.get_pos())
            self._apply_speed()

    def on_loop(self, instance, loop):
        if not self._players:
            return
        if loop:
            self._arm()
        elif self._next is not None:
            _run(lambda player=self._mediaplayer:
                 player.setNextMediaPlayer(None))
            self._next = None

    def _get_length(self):
        if self._players:
            return max(0., self._duration)
        return super(SoundAndroidPlayer, self)._get_length()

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
            self._held_seek = Clock.schedule_once(self._release_seek, wait)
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

    def _release_seek(self, dt):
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

    def _count_passes_from_now(self):
        self._passes = 0
        self._passes_since = time.monotonic()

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
        speed = float(self.pitch) if api_version >= 23 else 1.
        expected = self._passes * max(self.length, 0.05) / max(speed, 0.01)
        if expected > time.monotonic() - self._passes_since + 5:
            self._fail("each pass of the loop ends at once; the file may be "
                       "damaged")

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
