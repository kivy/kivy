# distutils: language = c++
'''
Media Foundation audio provider
===============================

Plays sounds through Microsoft Media Foundation (``IMFMediaEngine`` in
audio-only mode) on Windows, with no extra package. It adds the formats
SDL3 doesn't play: m4a and aac (AAC), wma, and the audio of mp4, 3gp and
3g2 files. It also opens mp3, wav and flac, which ``sdl3`` takes first, so
``audio_output_provider='mediafoundation'`` and the fallback after a failed
load work for them too.

Decoding uses the Media Foundation sources and decoders installed on the
system; Kivy ships none. AAC, MP3, WMA, WAV and FLAC are part of Windows.
Windows "N" and "KN" editions ship without Media Foundation unless the user
installs the Media Feature Pack; there the provider fails to import and
Kivy uses the next one.

- :attr:`~kivy.core.audio_output.Sound.pitch` changes the speed and keeps
  the pitch. Changing it after :meth:`~kivy.core.audio_output.Sound.play`
  reopens the file at the new speed, which pauses a playing sound for about
  60 ms. It has no effect on flac files, which Media Foundation plays at
  normal speed.
- :attr:`~kivy.core.audio_output.Sound.loop` restarts at once, but a
  compressed file replays its encoder delay and padding at each wrap: about
  45 ms of silence for AAC (m4a, aac) and 32 ms for mp3. wav and flac loop
  without a gap.
- :attr:`~kivy.core.audio_output.Sound.length` includes that encoder delay
  (1.045 s for one second of AAC in an m4a file). A raw aac (ADTS) file has
  no duration in it, so its length is estimated from the bitrate and can be
  off by several seconds; the sound still plays to its real end.
- With no audio output device, :meth:`~kivy.core.audio_output.Sound.load`
  fails after 2 s and Kivy tries the next provider.

.. versionadded:: 3.0.0
'''

__all__ = ('SoundMediaFoundation', )

from kivy.clock import Clock
from kivy.core.audio_output import Sound, SoundLoader, SoundLoadError


cdef extern from "audio_mediafoundation_implem.h":
    cppclass AudioPlayer:
        AudioPlayer(const char *url)
        int waitReady(int timeout_ms) nogil
        void play()
        void pause()
        void stop()
        void seek(double seconds)
        double position()
        double duration()
        void setVolume(double v)
        void setLoop(bint loop)
        void setRate(double rate)
        bint isEOS()
        bint hasError()
        const char *lastError()
        void shutdown()


# C2: how long load() waits for Media Foundation to open a local file.
cdef int _LOAD_TIMEOUT_MS = 2000
_POLL_INTERVAL = 1 / 20.


cdef class _MFAudioStorage:
    cdef AudioPlayer *player

    def __cinit__(self):
        self.player = NULL

    def __dealloc__(self):
        self.release()

    cdef void release(self):
        if self.player != NULL:
            self.player.shutdown()
            del self.player
            self.player = NULL


class SoundMediaFoundation(Sound):
    '''Plays a sound through Media Foundation on Windows. See the module
    documentation for the formats and the behavior of ``pitch`` and
    ``loop``.

    .. versionadded:: 3.0.0
    '''

    _provider_name = 'mediafoundation'

    @staticmethod
    def extensions():
        return ('m4a', 'mp4', 'aac', 'adts', 'wma', '3gp', '3g2', 'mp3',
                'wav', 'flac')

    def __init__(self, **kwargs):
        self._storage = _MFAudioStorage()
        self._poll_ev = None
        super().__init__(**kwargs)

    def load(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        cdef bytes url
        cdef int result
        storage.release()
        if not self.source:
            return
        url = self.source.encode('utf-8')
        storage.player = new AudioPlayer(<const char *>url)
        with nogil:
            result = storage.player.waitReady(_LOAD_TIMEOUT_MS)
        if result != 1:
            if result == 0:
                error = ('Media Foundation did not open the file within '
                         '%d s (is an audio output device available?)'
                         % (_LOAD_TIMEOUT_MS // 1000))
            else:
                storage.player.hasError()
                error = storage.player.lastError().decode('utf-8', 'replace')
            storage.release()
            raise SoundLoadError(error)
        storage.player.setVolume(self.volume)
        storage.player.setLoop(self.loop)
        storage.player.setRate(self.pitch)

    def unload(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        self._stop_polling()
        storage.release()
        super().unload()

    def play(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if self.state in ('play', 'pause'):
            self.stop()
        if storage.player == NULL:
            return
        # IMFMediaEngine::Play continues from the current position.
        storage.player.seek(0)
        storage.player.play()
        self._start_polling()
        super().play()

    def stop(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        self._stop_polling()
        if storage.player != NULL:
            storage.player.stop()
        super().stop()

    def pause(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if self.state != 'play':
            return
        if storage.player != NULL:
            storage.player.pause()
        super().pause()

    def resume(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if self.state != 'pause':
            return
        if storage.player != NULL:
            storage.player.play()
        super().resume()

    def seek(self, position):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player == NULL:
            return
        storage.player.seek(position)
        if self.state == 'play':
            self._mark_start(position)

    def get_pos(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player == NULL or self.state == 'stop':
            return 0
        return storage.player.position()

    def _get_length(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player == NULL:
            return 0
        return storage.player.duration()

    def on_volume(self, instance, volume):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player != NULL:
            storage.player.setVolume(volume)

    def on_pitch(self, instance, pitch):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player != NULL:
            storage.player.setRate(pitch)

    def on_loop(self, instance, loop):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player != NULL:
            storage.player.setLoop(loop)

    def _start_polling(self):
        if self._poll_ev is None:
            self._poll_ev = Clock.schedule_interval(self._poll, _POLL_INTERVAL)

    def _stop_polling(self):
        if self._poll_ev is not None:
            self._poll_ev.cancel()
            self._poll_ev = None

    def _poll(self, dt):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player == NULL or self.state == 'stop':
            self._poll_ev = None
            return False
        if storage.player.hasError():
            error = storage.player.lastError().decode('utf-8', 'replace')
            self._stop_polling()
            storage.player.stop()
            self._do_error(error)
            return False
        if storage.player.isEOS():
            self._stop_polling()
            self._do_eos()
            return False


SoundLoader.register(SoundMediaFoundation)
