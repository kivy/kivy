'''
AVFoundation audio provider
===========================

Implementation of Sound using AVFoundation's AVAudioPlayer through
`rubicon-objc <https://github.com/beeware/rubicon-objc>`_. Works on macOS
and iOS.

Kivy's provider order puts ``sdl3`` first, so this provider plays the
formats SDL3_mixer can't decode, such as m4a, aac and caf.

AVAudioPlayer's ``play`` and ``pause`` block the calling thread for tens
of milliseconds, so they run on a background queue. :attr:`state`,
:meth:`get_pos` after :meth:`seek` or :meth:`pause`, and the events change
at once on Kivy's thread; the player follows a moment later.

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
    open the file. Playback commands run off Kivy's thread.
'''

__all__ = ('SoundAvplayer', )

import importlib.util
import os
import threading
from functools import cache, partial

from kivy.core.audio_output import (
    Sound, SoundLoader, SoundLoadError, _audio_category)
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
    from ctypes import byref
    from types import SimpleNamespace

    from rubicon.objc import (
        NSObject, ObjCClass, ObjCInstance, ObjCProtocol, objc_const, objc_id,
        objc_method, objc_property)
    from rubicon.objc.runtime import autoreleasepool, load_library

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
                sound._post(sound._on_finished, self.token, sound._starts,
                            bool(flag))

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

    return SimpleNamespace(
        open_player=open_player, Delegate=_AVAudioPlayerDelegate,
        enqueue=enqueue, queue=queue,
        set_session_category=set_session_category)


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

    def __init__(self, **kwargs):
        self._avplayer = None
        self._delegate = None
        # Guards the desired native state below, which _apply() reads on
        # the queue.
        self._lock = threading.Lock()
        self._queued = False
        self._prepare = False
        self._target = 'stop'
        self._seek_to = None
        self._seek_id = 0
        self._settings = None
        # Playback commands requested, and the last one _apply() took.
        self._requested = 0
        self._applied = 0
        # Native play() calls, counted on the queue; an end reported before
        # the latest one is stale.
        self._starts = 0
        super().__init__(**kwargs)

    def load(self):
        self.unload()
        if not self.source:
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
        super().unload()

    def play(self):
        if self._avplayer is None:
            return
        if self.state != 'stop':
            self.stop()
        self._request('play', 0.)
        super().play()

    def stop(self):
        if self._avplayer is not None:
            self._request('stop', 0.)
        super().stop()

    def pause(self):
        if self.state != 'play' or self._avplayer is None:
            return
        # The player pauses a little later; it goes back to this position.
        self._request('pause', self.get_pos())
        super().pause()

    def resume(self):
        if self.state != 'pause' or self._avplayer is None:
            return
        self._request('play')
        super().resume()

    def seek(self, position):
        if self._avplayer is None:
            return
        position = max(0., float(position))
        self._request(seek=position)
        if self.state == 'play':
            self._mark_start(position)

    def get_pos(self):
        player = self._avplayer
        if player is None:
            return 0
        position = self._seek_to
        if position is not None:
            return position
        return float(player.currentTime)

    def _get_length(self):
        player = self._avplayer
        if player is not None:
            return float(player.duration)
        return super()._get_length()

    def on_volume(self, instance, volume):
        self._update_settings()

    def on_pitch(self, instance, pitch):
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
            prepare, self._prepare = self._prepare, False
            target = self._target
            seek, seek_id = self._seek_to, self._seek_id
            volume, rate, loops = self._settings
            requested = self._applied = self._requested
        if prepare:
            if platform == 'ios':
                # prepareToPlay activates the session; activated with
                # iOS's default category, it stops other apps' audio.
                _check_session()
            player.prepareToPlay()
        player.volume = volume
        player.rate = rate
        player.numberOfLoops = loops
        if target == 'play':
            if seek is not None:
                playing = player.isPlaying()
                here = float(player.currentTime)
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
                player.currentTime = seek
            if not player.isPlaying():
                self._starts += 1
                if not player.play():
                    self._post(self._on_play_failed, requested)
        else:
            if target == 'stop':
                # Rewinding a paused player without stop() can make the
                # next play() of a FLAC end at once (about 1 in 13 times).
                if player.isPlaying() or player.currentTime > 0:
                    player.stop()
            elif player.isPlaying():
                player.pause()
            if seek is not None:
                player.currentTime = seek
        with self._lock:
            if self._seek_id == seek_id:
                self._seek_to = None

    def _on_play_failed(self, requested):
        if requested != self._requested or self.state != 'play':
            return
        self._request('stop', 0.)
        self._do_error('AVAudioPlayer could not start playback; the audio '
                       'data may be damaged')

    def _on_finished(self, token, starts, successfully):
        # A pending command decides the outcome instead, for example a
        # seek or restart that arrived as the sound ended, and so does one
        # the queue already ran: it started the player again after the end.
        if (token != self._generation or self.state != 'play'
                or self._applied != self._requested
                or starts != self._starts):
            return
        self._request('stop', 0.)
        if successfully:
            self._do_eos()
        else:
            self._do_error('Playback stopped: the audio data could not be '
                           'decoded')

    def _on_decode_error(self, token, error):
        if token != self._generation or self.state == 'stop':
            return
        self._request('stop', 0.)
        self._do_error('Unable to decode the audio: ' + error)


SoundLoader.register(SoundAvplayer)
