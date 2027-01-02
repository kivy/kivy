'''
AVFoundation audio provider
===========================

Implementation of Sound using AVFoundation's AVAudioPlayer (local files)
and AVPlayer (``http`` and ``https`` URLs) through
`rubicon-objc <https://github.com/beeware/rubicon-objc>`_. Works on macOS
and iOS.

Kivy's provider order puts ``sdl3`` first, so this provider plays the
formats SDL3_mixer can't decode, such as m4a, aac and caf.

AVAudioPlayer's ``play`` and ``pause`` block the calling thread for tens
of milliseconds, so they run on a background queue. :attr:`state`,
:meth:`get_pos` after :meth:`seek` or :meth:`pause`, and the events change
at once on Kivy's thread; the player follows a moment later.

Streams
-------

On macOS and iOS this provider opens ``http://`` and ``https://`` URLs,
progressive files (such as MP3) and HLS playlists. :meth:`load` returns at
once; :attr:`length` is 0 until the stream's duration is known, and a
stream that can't be opened dispatches ``on_error``. A stream that drops
while playing dispatches ``on_error`` when AVFoundation gives up on it,
about 25 s after the sound goes silent (it keeps retrying until then);
:meth:`play` then reconnects.

Live streams have no end: :attr:`length` is 0, :meth:`seek` and
:attr:`pitch` are ignored, :meth:`get_pos` reports the stream's own
timeline (not 0 at the start), and :meth:`play` after :meth:`stop`
reconnects at the live edge.

On macOS, App Transport Security refuses plain ``http://`` to a named host
(``localhost`` and IP addresses are allowed), even outside an app bundle.
Use ``https://``, or set ``NSAllowsArbitraryLoadsForMedia`` in the app's
``Info.plist``.

.. note::

    :attr:`~kivy.core.audio_output.Sound.pitch` is a time-stretch here:
    it changes the speed but keeps the pitch, and is clamped to 0.5-2.0,
    AVAudioPlayer's range. The ``sdl3`` provider changes both speed and
    pitch.

iOS audio session
-----------------

If this provider loads a sound before ``sdl3`` has opened its audio device,
it sets the audio session category ``sdl3`` would set (see
``KIVY_AUDIO_CATEGORY`` in the ``sdl3`` provider), so a sound plays the
same whichever provider plays it. It leaves a category the app has already
set.

.. versionchanged:: 3.0.0
    Uses rubicon-objc instead of pyobjus. Added support for
    :attr:`~kivy.core.audio_output.Sound.loop`,
    :attr:`~kivy.core.audio_output.Sound.pitch`,
    :meth:`~kivy.core.audio_output.Sound.pause`, ``on_eos`` and
    ``on_error``. :meth:`~kivy.core.audio_output.Sound.load` raises
    :class:`~kivy.core.audio_output.SoundLoadError` when AVAudioPlayer can't
    open the file. Playback commands run off Kivy's thread. Plays
    ``http://`` and ``https://`` streams.
'''

__all__ = ('SoundAvplayer', )

import importlib.util
import math
import os
import threading
import weakref
from functools import cache, partial

from kivy.clock import Clock
from kivy.core.audio_output import (
    Sound, SoundLoader, SoundLoadError, _audio_category, _URL_RE)
from kivy.logger import Logger
from kivy.utils import platform

if importlib.util.find_spec('rubicon') is None:
    raise ImportError('AudioAvplayer: rubicon-objc is not installed')

MIN_RATE = 0.5
MAX_RATE = 2.0

# AudioToolbox errors, which AVAudioPlayer reports as a bare OSStatus.
_OSSTATUS_REASONS = {
    'typ?': 'unsupported file type',
    'fmt?': 'unsupported data format',
    'dta?': 'invalid file',
    'wht?': 'unrecognized file',
    'perm': 'permission denied',
}

# AVAudioSessionCategoryOptions
_MIX = 0x1
_DUCK = 0x2
_BLUETOOTH = 0x4
_SPEAKER = 0x8
_A2DP = 0x20
_AIRPLAY = 0x40

# The options SDL3 sets with each category (UpdateAudioSession() in
# SDL_coreaudio.m), so the session is the same whichever provider plays
# first. None is SDL3's default.
_SESSION = {
    None: ('AVAudioSessionCategoryPlayback', _MIX | _DUCK),
    'AVAudioSessionCategoryAmbient': ('AVAudioSessionCategoryAmbient', _MIX),
    'AVAudioSessionCategorySoloAmbient': (
        'AVAudioSessionCategorySoloAmbient', 0),
    'AVAudioSessionCategoryPlayback': (
        'AVAudioSessionCategoryPlayback', _DUCK),
    'AVAudioSessionCategoryPlayAndRecord': (
        'AVAudioSessionCategoryPlayAndRecord',
        _MIX | _SPEAKER | _BLUETOOTH | _A2DP | _AIRPLAY | _DUCK),
}

_session_checked = False

# Seconds between AVPlayerItem.status checks while a stream opens.
_STATUS_INTERVAL = 0.1

_ATS_BLOCKED = (
    "plain http:// blocked by App Transport Security; use https:// or "
    "allow it in the app's Info.plist (NSAllowsArbitraryLoadsForMedia)")


def _get(obj, name):
    # rubicon-objc returns some properties as bound methods.
    value = getattr(obj, name)
    return value() if callable(value) else value


def _describe(error):
    if error is None:
        return 'unknown error'
    if str(error.domain) == 'NSOSStatusErrorDomain':
        code = int(error.code)
        if 0 < code <= 0xFFFFFFFF:
            fourcc = code.to_bytes(4, 'big').decode('latin-1')
            if fourcc.isprintable():
                return '%s (OSStatus %r)' % (
                    _OSSTATUS_REASONS.get(fourcc, 'error'), fourcc)
        return 'OSStatus %d' % code
    return str(error.localizedDescription)


@cache
def _objc():
    # Importing rubicon-objc takes about 100 ms on iOS. Deferring it to the
    # first load keeps it off app startup for apps that never use avplayer.
    from ctypes import (
        Structure, byref, c_double, c_int32, c_int64, c_uint32)
    from types import SimpleNamespace

    from rubicon.objc import (
        NSObject, ObjCClass, ObjCInstance, ObjCProtocol, objc_const, objc_id,
        objc_method, objc_property)
    from rubicon.objc.runtime import autoreleasepool, load_library
    from rubicon.objc.types import ctype_for_encoding, register_encoding

    avfoundation = load_library('AVFoundation')
    AVAudioPlayer = ObjCClass('AVAudioPlayer')
    NSURL = ObjCClass('NSURL')

    def error_of(error):
        if error is None:
            return None
        if not isinstance(error, ObjCInstance):
            error = ObjCInstance(error)
        return error

    class _AVAudioPlayerDelegate(
            NSObject, protocols=[ObjCProtocol('AVAudioPlayerDelegate')],
            auto_rename=True):

        sound = objc_property(object, weak=True)
        # The sound's load generation; callbacks from an older player are
        # dropped. (rubicon-objc 0.6 can't set a weak property to None.)
        token = objc_property(object)

        @objc_method
        def audioPlayerDidFinishPlaying_successfully_(
                self, player, flag: bool) -> None:
            sound = self.sound
            if sound is not None:
                sound._on_native_end(self.token, bool(flag))

        @objc_method
        def audioPlayerDecodeErrorDidOccur_error_(
                self, player, error) -> None:
            sound = self.sound
            if sound is not None:
                sound._post(sound._on_decode_error, self.token,
                            _describe(error_of(error)))

    def open_player(path):
        error = objc_id()
        player = AVAudioPlayer.alloc().initWithContentsOfURL(
            NSURL.fileURLWithPath(path), error=byref(error))
        if player is None:
            return None, _describe(error_of(error) if error.value else None)
        return player, None

    queue = ObjCClass('NSOperationQueue').alloc().init()
    queue.maxConcurrentOperationCount = 1

    def enqueue(fn):
        def block() -> None:
            try:
                fn()
            except Exception:
                Logger.exception('AudioAvplayer: playback command failed')
        # The operation is autoreleased; without a pool, a thread that
        # doesn't drain one keeps it, its block and fn alive forever.
        with autoreleasepool():
            queue.addOperationWithBlock(block)

    def set_session_category(name, options):
        session = ObjCClass('AVAudioSession').sharedInstance()
        if str(session.category) != 'AVAudioSessionCategorySoloAmbient':
            # Set by SDL3 or by the app.
            return
        if name == 'AVAudioSessionCategorySoloAmbient':
            return
        error = objc_id()
        if not session.setCategory(
                objc_const(avfoundation, name),
                mode=objc_const(avfoundation, 'AVAudioSessionModeDefault'),
                options=options, error=byref(error)):
            Logger.warning(
                'AudioAvplayer: Unable to set the audio session category: '
                + _describe(error_of(error) if error.value else None))

    # Streams: AVPlayer. Its calls return in well under a millisecond, so
    # they run on Kivy's thread.

    class _CMTime(Structure):
        _fields_ = [('value', c_int64), ('timescale', c_int32),
                    ('flags', c_uint32), ('epoch', c_int64)]

    register_encoding(b'{?=qiIq}', _CMTime)
    # register_encoding() keeps a type registered before (by the app, or by
    # rubicon-objc for a CMTime it has already returned), and rubicon-objc
    # only accepts arguments of the registered type. Its fields are in this
    # order whatever they're named.
    CMTime = ctype_for_encoding(b'{?=qiIq}')
    flags_field = CMTime._fields_[2][0]
    coremedia = load_library('CoreMedia')
    coremedia.CMTimeGetSeconds.restype = c_double
    coremedia.CMTimeGetSeconds.argtypes = [CMTime]
    time_valid = 0x1
    time_indefinite = 0x10
    zero = CMTime(0, 1, time_valid, 0)

    AVPlayer = ObjCClass('AVPlayer')
    AVPlayerItem = ObjCClass('AVPlayerItem')
    NSError = ObjCClass('NSError')
    center = _get(ObjCClass('NSNotificationCenter'), 'defaultCenter')
    spectral = objc_const(avfoundation, 'AVAudioTimePitchAlgorithmSpectral')
    failed_key = objc_const(
        avfoundation, 'AVPlayerItemFailedToPlayToEndTimeErrorKey')
    statuses = {0: 'unknown', 1: 'ready', 2: 'failed'}
    # NSURLErrorAppTransportSecurityRequiresSecureConnection; AVFoundation
    # passes it on as an OSStatus.
    ats_requires_secure_connection = -1022

    def describe_stream_error(error):
        # The description, then each underlying cause's domain and code,
        # with its description where it says more than the generic text
        # for that code; AVFoundation often keeps the cause there (-11800,
        # "The operation could not be completed"). As in the AVFoundation
        # video provider.
        def underlying(error):
            info = _get(error, 'userInfo')
            cause = (info.objectForKey('NSUnderlyingError')
                     if info is not None else None)
            return cause if cause is not None and cause.isKindOfClass(
                NSError) else None

        if error is None:
            return 'unknown error'
        codes = ['%s %d' % (_get(error, 'domain'), _get(error, 'code'))]
        details = []
        seen = {int(_get(error, 'code'))}
        cause = underlying(error)
        for _ in range(4):
            if cause is None:
                break
            domain, code = str(_get(cause, 'domain')), int(_get(cause, 'code'))
            text = str(_get(cause, 'localizedDescription'))
            cause = underlying(cause)
            if code in seen:
                continue
            seen.add(code)
            codes.append('%s %d' % (domain, code))
            if code == ats_requires_secure_connection:
                details.append(_ATS_BLOCKED)
            elif text != str(_get(NSError.errorWithDomain(
                    domain, code=code, userInfo=None),
                    'localizedDescription')):
                details.append(text)
        return '%s (%s)%s' % (
            _get(error, 'localizedDescription'), ', '.join(codes),
            ''.join(': ' + text for text in details))

    def notify(sound_ref, token, method, *args):
        sound = sound_ref()
        if sound is not None:
            sound._post(getattr(sound, method), token, *args)

    # The blocks hold the sound weakly: NSNotificationCenter keeps each
    # block until its observer is removed. A block's argument arrives as a
    # bare objc_id.

    def on_end(sound_ref, token):
        def block(note: ObjCInstance) -> None:
            notify(sound_ref, token, '_on_stream_end')
        return block

    def on_failed(sound_ref, token):
        def block(note: ObjCInstance) -> None:
            try:
                info = _get(ObjCInstance(note), 'userInfo')
                error = describe_stream_error(
                    info.objectForKey(failed_key) if info is not None
                    else None)
            except Exception:
                Logger.exception('AudioAvplayer: unreadable stream error')
                error = 'unknown error'
            notify(sound_ref, token, '_on_stream_failed', error)
        return block

    def on_stalled(url):
        def block(note: ObjCInstance) -> None:
            Logger.debug('AudioAvplayer: stream stalled (%s)' % url)
        return block

    def on_error_log(url):
        def block(note: ObjCInstance) -> None:
            try:
                item = _get(ObjCInstance(note), 'object')
                events = _get(_get(item, 'errorLog'), 'events')
                if events is not None and len(events):
                    event = events[len(events) - 1]
                    Logger.debug(
                        'AudioAvplayer: stream error %s %s, retrying (%s)'
                        % (_get(event, 'errorStatusCode'),
                           _get(event, 'errorComment'), url))
            except Exception:
                Logger.exception('AudioAvplayer: unreadable stream error log')
        return block

    def on_seek_done(sound_ref, token, seek_id):
        def block(finished: bool) -> None:
            notify(sound_ref, token, '_on_stream_seek_done', seek_id)
        return block

    def remove_observers(observers):
        for observer in observers:
            center.removeObserver(observer)
        del observers[:]

    def release_stream(player, observers):
        remove_observers(observers)
        player.pause()
        player.replaceCurrentItemWithPlayerItem(None)

    observed = (
        ('AVPlayerItemDidPlayToEndTimeNotification', on_end),
        ('AVPlayerItemFailedToPlayToEndTimeNotification', on_failed),
    )
    logged = (
        ('AVPlayerItemPlaybackStalledNotification', on_stalled),
        ('AVPlayerItemNewErrorLogEntryNotification', on_error_log),
    )

    class Stream:
        '''An AVPlayer for one URL. Notifications and seek completions
        reach the sound through ``sound._post``, with the sound's load
        generation as the first argument.'''

        def __init__(self, url, sound):
            self._url = url
            self._nsurl = NSURL.URLWithString(url)
            if self._nsurl is None:
                raise SoundLoadError('Not a valid URL')
            self._sound = weakref.ref(sound)
            self._token = sound._generation
            self._player = AVPlayer.alloc().init()
            self._item = None
            self._observers = []
            # Also runs if the sound is dropped without unload().
            self._release = weakref.finalize(
                self, release_stream, self._player, self._observers)
            self.renew()

        def renew(self):
            '''A new item for the URL; a failed item can't play again.'''
            remove_observers(self._observers)
            item = AVPlayerItem.playerItemWithURL(self._nsurl)
            item.audioTimePitchAlgorithm = spectral
            self._player.replaceCurrentItemWithPlayerItem(item)
            self._item = item
            for name, factory in observed:
                self._observers.append(center.addObserverForName(
                    objc_const(avfoundation, name), object=item, queue=None,
                    usingBlock=factory(self._sound, self._token)))
            for name, factory in logged:
                self._observers.append(center.addObserverForName(
                    objc_const(avfoundation, name), object=item, queue=None,
                    usingBlock=factory(self._url)))

        def status(self):
            return statuses.get(int(_get(self._item, 'status')), 'unknown')

        def error(self):
            return describe_stream_error(_get(self._item, 'error'))

        def is_live(self):
            # The duration is also indefinite until the item is ready.
            if self.status() != 'ready':
                return False
            duration = _get(self._item, 'duration')
            return bool(getattr(duration, flags_field) & time_indefinite)

        def duration(self):
            seconds = coremedia.CMTimeGetSeconds(_get(self._item, 'duration'))
            return 0. if math.isnan(seconds) else seconds

        def position(self):
            seconds = coremedia.CMTimeGetSeconds(
                _get(self._player, 'currentTime'))
            return 0. if math.isnan(seconds) else seconds

        def play(self, rate):
            self._player.play()
            self._player.rate = rate

        def pause(self):
            self._player.pause()

        def set_rate(self, rate):
            self._player.rate = rate

        def set_volume(self, volume):
            self._player.volume = volume

        def seek(self, position, seek_id):
            self._player.seekToTime(
                CMTime(round(position * 1000000), 1000000, time_valid, 0),
                toleranceBefore=zero, toleranceAfter=zero,
                completionHandler=on_seek_done(
                    self._sound, self._token, seek_id))

        def close(self):
            self._release()

    return SimpleNamespace(
        open_player=open_player, Delegate=_AVAudioPlayerDelegate,
        enqueue=enqueue, queue=queue,
        set_session_category=set_session_category, Stream=Stream)


def _check_session():
    global _session_checked
    if _session_checked:
        return
    _session_checked = True
    name = _audio_category()
    _objc().set_session_category(*_SESSION.get(name, _SESSION[None]))


def _release(player, delegate):
    # Runs on the queue after any command still pending for the player.
    # The delegate (AVAudioPlayer.delegate is weak) lives until here.
    player.stop()
    player.delegate = None


class SoundAvplayer(Sound):
    _provider_name = 'avplayer'

    @staticmethod
    def extensions():
        # taken from https://goo.gl/015kvU
        return ("aac", "adts", "aif", "aiff", "aifc", "caf", "mp3", "mp4",
                "m4a", "snd", "au", "sd2", "wav", "flac")

    @staticmethod
    def schemes():
        return ('http', 'https')

    def __init__(self, **kwargs):
        self._avplayer = None
        self._delegate = None
        # A URL source: the Stream, and the Clock event checking its status
        # while it opens.
        self._stream = None
        self._status_event = None
        self._stream_failed = False
        # Not played since it was opened, so no rewind is needed.
        self._stream_fresh = True
        # It reached the end while paused.
        self._stream_ended = False
        # Guards the desired native state below, which _apply() reads on
        # the queue.
        self._lock = threading.Lock()
        self._queued = False
        self._prepare = False
        self._target = 'stop'
        self._seek_to = None
        self._seek_id = 0
        self._settings = None
        # Playback commands requested, and the last one _apply() carried out.
        self._requested = 0
        self._applied = 0
        # Used on the queue only, each the load generation of the player or
        # None: the player was started and hasn't been stopped, paused or
        # reported at its end; commands wait for the report of its end.
        self._running = None
        self._waiting = None
        super().__init__(**kwargs)

    def load(self):
        self.unload()
        if not self.source:
            return
        url = _URL_RE.match(self.source)
        if url and url.group(1).lower() in self.schemes():
            # The URL's owner returns at once; a stream that can't be
            # opened dispatches on_error.
            if platform == 'ios':
                _check_session()
            self._stream = _objc().Stream(self.source, self)
            self._stream.set_volume(float(self.volume))
            self._reset_stream()
            return
        if not os.path.isfile(self.source):
            raise SoundLoadError('No such file')
        objc = _objc()
        player, error = objc.open_player(self.source)
        if player is None:
            raise SoundLoadError('AVAudioPlayer could not open the file: '
                                 + error)
        delegate = objc.Delegate.alloc().init()
        delegate.sound = self
        delegate.token = self._generation
        # rate only works if enabled before prepareToPlay
        player.enableRate = True
        player.delegate = delegate
        with self._lock:
            self._avplayer = player
            self._delegate = delegate
            self._prepare = True
            self._target = 'stop'
            self._seek_to = None
            self._settings = self._current_settings()
        self._schedule()

    def unload(self):
        player, delegate = self._avplayer, self._delegate
        if player is not None:
            with self._lock:
                self._avplayer = None
                self._delegate = None
            _objc().enqueue(partial(_release, player, delegate))
        stream = self._stream
        if stream is not None:
            self._stream = None
            self._seek_to = None
            if self._status_event is not None:
                self._status_event.cancel()
                self._status_event = None
            stream.close()
        super().unload()

    def play(self):
        if self._stream is not None:
            if self.state != 'stop':
                self.stop()
            self._start_stream()
            super().play()
            return
        if self._avplayer is None:
            return
        if self.state != 'stop':
            self.stop()
        self._request('play', 0.)
        super().play()

    def stop(self):
        if self._stream is not None:
            self._stream.pause()
        elif self._avplayer is not None:
            self._request('stop', 0.)
        super().stop()

    def pause(self):
        if self.state != 'play':
            return
        if self._stream is not None:
            self._stream.pause()
            super().pause()
            return
        if self._avplayer is None:
            return
        # The player pauses a little later; it goes back to this position.
        self._request('pause', self.get_pos())
        super().pause()

    def resume(self):
        if self.state != 'pause':
            return
        if self._stream is not None:
            if not self._stream_ended:
                self._stream.play(self._rate())
            super().resume()
            if self._stream_ended:
                self._stream_ended = False
                # It didn't end early: it ended before the pause.
                self._start_mark = None
                self._finish_stream()
            return
        if self._avplayer is None:
            return
        self._request('play')
        super().resume()

    def seek(self, position):
        position = max(0., float(position))
        if self._stream is not None:
            if self._stream.is_live():
                Logger.debug('AudioAvplayer: seek ignored on a live stream')
                return
            self._seek_stream(position)
        elif self._avplayer is not None:
            self._request(seek=position)
        else:
            return
        if self.state == 'play':
            self._mark_start(position)

    def get_pos(self):
        if self._stream is not None:
            if self.state == 'stop':
                return 0
            if self._seek_to is not None:
                return self._seek_to
            return self._stream.position()
        player = self._avplayer
        if player is None:
            return 0
        position = self._seek_to
        if position is not None:
            return position
        return float(player.currentTime)

    def _get_length(self):
        if self._stream is not None:
            return self._stream.duration()
        player = self._avplayer
        if player is not None:
            return float(player.duration)
        return super()._get_length()

    def on_volume(self, instance, volume):
        if self._stream is not None:
            self._stream.set_volume(float(volume))
        self._update_settings()

    def on_pitch(self, instance, pitch):
        if self._stream is not None and self.state == 'play':
            # Setting the rate of a paused AVPlayer starts it.
            self._stream.set_rate(self._rate())
        self._update_settings()

    def on_loop(self, instance, loop):
        self._update_settings()

    def _current_settings(self):
        pitch = float(self.pitch)
        rate = min(max(pitch, MIN_RATE), MAX_RATE)
        if rate != pitch:
            Logger.debug('AudioAvplayer: pitch %g clamped to %g'
                         % (pitch, rate))
        return float(self.volume), rate, -1 if self.loop else 0

    def _rate(self):
        return self._current_settings()[1]

    def _update_settings(self):
        if self._avplayer is None:
            return
        settings = self._current_settings()
        with self._lock:
            self._settings = settings
        self._schedule()

    def _request(self, target=None, seek=None):
        with self._lock:
            if target is not None:
                self._target = target
            if seek is not None:
                self._seek_to = seek
                self._seek_id += 1
            self._requested += 1
        self._schedule()

    def _schedule(self):
        # At most one queued _apply() per sound: commands issued faster
        # than the player runs them only update the desired state.
        with self._lock:
            if self._queued:
                return
            self._queued = True
        _objc().enqueue(self._apply)

    def _apply(self):
        # On the queue: bring the player to the latest desired state.
        with self._lock:
            self._queued = False
            player = self._avplayer
            if player is None:
                return
            generation = self._generation
            prepare, self._prepare = self._prepare, False
            target = self._target
            seek, seek_id = self._seek_to, self._seek_id
            volume, rate, loops = self._settings
            requested = self._requested
        if prepare:
            if platform == 'ios':
                # prepareToPlay activates the session; activated with
                # iOS's default category, it stops other apps' audio.
                _check_session()
            player.prepareToPlay()
        player.volume = volume
        player.rate = rate
        player.numberOfLoops = loops
        if requested == self._applied:
            # Only a setting changed. Don't go on to play(): a player that
            # isn't playing has reached its end.
            return
        playing = player.isPlaying()
        here = float(player.currentTime)
        if not playing and here == 0 and self._running == generation:
            # The player has reached its end (it rewinds), but the main run
            # loop hasn't reported it yet. Until then AVAudioPlayer ignores
            # play(), or stops again when the report arrives. Wait for it:
            # _check_end() applies the command. (A player the system
            # stopped, for example for a phone call, isn't at 0.)
            self._waiting = generation
            return
        if target == 'play':
            if seek is not None:
                # Setting currentTime while playing does not rewind a WAV
                # on macOS 26: get_pos() keeps the old position. stop()
                # first. A paused player needs that too, or the next
                # play() of a FLAC can end at once. Assign currentTime
                # even when it is already there: skipping it on the
                # first play() stops a looping MP3, M4A or AAC at its
                # end instead of looping it.
                if (playing and seek == 0.) or (
                        not playing and here > 0 and here != seek):
                    player.stop()
                    playing = False
                player.currentTime = seek
            if not player.isPlaying():
                if playing:
                    # It reached its end just now.
                    self._waiting = generation
                    return
                if player.play():
                    self._running = generation
                else:
                    self._running = None
                    self._post(self._on_play_failed, requested)
        else:
            self._running = None
            if target == 'stop':
                # Rewinding a paused player without stop() can make the
                # next play() of a FLAC end at once (about 1 in 13 times).
                if playing or here > 0:
                    player.stop()
            elif playing:
                player.pause()
            if seek is not None:
                player.currentTime = seek
        self._applied = requested
        with self._lock:
            if self._seek_id == seek_id:
                self._seek_to = None

    def _on_play_failed(self, requested):
        if requested != self._requested or self.state != 'play':
            return
        self._request('stop', 0.)
        self._do_error('AVAudioPlayer could not start playback; the audio '
                       'data may be damaged')

    def _on_native_end(self, token, successfully):
        # On the main thread, when its run loop gets to it: by then there
        # may be newer commands. Sort that out on the queue, where no
        # command is halfway through.
        _objc().enqueue(partial(self._check_end, token, successfully))

    def _check_end(self, token, successfully):
        with self._lock:
            player = self._avplayer
            if player is None or token != self._generation:
                return
        if player.isPlaying():
            # Started again between the report and now.
            return
        if not self._end_wait(token):
            self._post(self._on_finished, token, self._applied, successfully)

    def _end_wait(self, token):
        # On the queue: the player stopped by itself and has said so.
        # Returns True if commands were waiting for that.
        if self._running == token:
            self._running = None
        if self._waiting != token:
            return False
        self._waiting = None
        self._apply()
        return True

    def _on_finished(self, token, applied, successfully):
        # A command issued since the player was seen at its end decides the
        # outcome instead, for example a seek or restart.
        if (token != self._generation or self.state != 'play'
                or applied != self._requested):
            return
        self._request('stop', 0.)
        if successfully:
            self._do_eos()
        else:
            self._do_error('Playback stopped: the audio data could not be '
                           'decoded')

    def _on_decode_error(self, token, error):
        # No end may be reported after this.
        _objc().enqueue(partial(self._end_wait, token))
        if token != self._generation or self.state == 'stop':
            return
        self._request('stop', 0.)
        self._do_error('Unable to decode the audio: ' + error)

    # Streams, on Kivy's thread

    def _reset_stream(self):
        self._stream_failed = False
        self._stream_fresh = True
        self._stream_ended = False
        self._seek_to = None
        # Load errors (refused, 404, DNS, App Transport Security) only show
        # in the item's status, which has no notification without KVO.
        if self._status_event is None:
            self._status_event = Clock.schedule_interval(
                self._check_stream_status, _STATUS_INTERVAL)

    def _check_stream_status(self, dt):
        stream = self._stream
        status = stream.status()
        if status == 'unknown':
            return None
        self._status_event = None
        if status == 'failed':
            self._stream_failed = True
            stream.pause()
            self._do_error('Unable to open the stream: ' + stream.error())
        elif self._seek_to is not None:
            if stream.is_live():
                self._seek_to = None
            else:
                stream.seek(self._seek_to, self._seek_id)
        return False

    def _start_stream(self):
        stream = self._stream
        rewinding = False
        if self._stream_failed or (
                not self._stream_fresh and stream.is_live()):
            # A failed item can't play again, and a live stream restarts
            # at its live edge.
            stream.renew()
            self._reset_stream()
        elif not self._stream_fresh or self._seek_to is not None:
            rewinding = self._seek_stream(0.)
        self._stream_fresh = False
        self._stream_ended = False
        if not rewinding:
            stream.play(self._rate())

    def _seek_stream(self, position):
        # Returns True if the seek was sent to the player; its completion
        # (_on_stream_seek_done) then starts a playing sound, so the player
        # never plays on from the old position, or past the end, meanwhile.
        self._seek_id += 1
        self._seek_to = position
        self._stream_ended = False
        # While the stream opens, _check_stream_status() seeks once it
        # knows whether the stream is live.
        if self._status_event is None and not self._stream_failed:
            self._stream.pause()
            self._stream.seek(position, self._seek_id)
            return True
        return False

    def _on_stream_seek_done(self, token, seek_id):
        if token != self._generation or seek_id != self._seek_id:
            return
        self._seek_to = None
        if self.state == 'play':
            self._stream.play(self._rate())

    def _on_stream_end(self, token):
        # A pending seek decides the outcome instead.
        if token != self._generation or self._seek_to is not None:
            return
        if self.state == 'pause':
            self._stream_ended = True
        elif self.state == 'play':
            self._finish_stream()

    def _finish_stream(self):
        if self.loop and self._ended_early() is None:
            if not self._seek_stream(0.):
                self._stream.play(self._rate())
            self._mark_start(0.)
            return
        self._do_eos()

    def _on_stream_failed(self, token, error):
        if token != self._generation or self._stream_failed:
            return
        self._stream_failed = True
        self._stream.pause()
        if self.state == 'stop':
            Logger.debug('AudioAvplayer: stopped stream failed: %s (%s)'
                         % (error, self.source))
            return
        self._do_error('The stream failed: ' + error)


SoundLoader.register(SoundAvplayer)
