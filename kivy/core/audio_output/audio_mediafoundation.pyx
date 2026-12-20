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

Streams
-------

On Windows this provider opens ``http`` and ``https`` URLs (see
:meth:`~kivy.core.audio_output.Sound.schemes`): audio files on a web
server, and internet radio (Icecast or Shoutcast, MP3 or AAC).

- :meth:`~kivy.core.audio_output.Sound.load` returns at once. A URL that
  can't be opened dispatches ``on_error``: within a second for a 404 or an
  unknown host, after about 25 s for a refused connection.
- HLS (``.m3u8``) and DASH (``.mpd``) don't play: Windows has no Media
  Foundation source for them. Install GStreamer and pass
  ``audio_output_provider='gstplayer'`` to
  :meth:`~kivy.core.audio_output.SoundLoader.load`.
- A live stream has no end: :attr:`~kivy.core.audio_output.Sound.length`
  is 0, :meth:`~kivy.core.audio_output.Sound.seek` does nothing, and
  :meth:`~kivy.core.audio_output.Sound.get_pos` counts from 0 where
  playback started. After a stop,
  :meth:`~kivy.core.audio_output.Sound.play` joins the stream again where
  it is now; :meth:`~kivy.core.audio_output.Sound.resume` continues from
  where it paused.
- Media Foundation never gives up on a stream that stops sending, or on a
  server that never answers, so Kivy dispatches ``on_error`` after 30 s of
  playing without progress. A live stream that the server closes
  dispatches ``on_error``, not ``on_eos``.
- A server that accepts the connection but never answers keeps it open
  after :meth:`~kivy.core.audio_output.Sound.unload`, until the server
  answers or closes it, or until no sound or video in the app uses Media
  Foundation. Windows allows 2 connections per host, so after two such
  URLs, every later URL to the same host waits for one of them to close.
- :meth:`~kivy.core.audio_output.Sound.play` after ``on_error`` opens the
  URL again if the stream had played; after a URL that couldn't be
  opened, it does nothing, and
  :meth:`~kivy.core.audio_output.Sound.load` tries again.
- A live stream starts once the server is a few seconds ahead of real
  time; internet radio servers send that much when a player connects.

.. versionadded:: 3.0.0
'''

__all__ = ('SoundMediaFoundation', )

import time
from urllib.parse import urlsplit

from kivy.clock import Clock
from kivy.core.audio_output import Sound, SoundLoader, SoundLoadError
from kivy.logger import Logger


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
        bint isLive()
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
# C3: Media Foundation waits forever for a stream that stops sending; give
# up after this many seconds of playing without the position moving. Longer
# than the 25 s it takes to report a refused connection itself.
_STALL_TIMEOUT = 30


def _explain(error, source):
    '''Adds what to do when a stream fails because Media Foundation
    doesn't play its kind.'''
    if '://' not in source:
        return error
    path = urlsplit(source).path.lower()
    if path.endswith(('.m3u8', '.mpd')):
        return ("%s; Media Foundation doesn't play HLS (.m3u8) or DASH "
                "(.mpd) streams, use audio_output_provider='gstplayer'"
                % error)
    return error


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

    @staticmethod
    def schemes():
        return ('http', 'https')

    def __init__(self, **kwargs):
        self._storage = _MFAudioStorage()
        self._poll_ev = None
        # A URL is opening: _poll waits for it.
        self._opening = False
        # play() wasn't called since the source was opened.
        self._fresh = False
        # For a stream: the position last seen moving, and when.
        self._moved = (None, 0)
        # The position moved since the source was opened.
        self._flowed = False
        # The URL failed before any audio played: play() does nothing (C2).
        self._failed = False
        super().__init__(**kwargs)

    def _open(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        cdef bytes url = self.source.encode('utf-8')
        storage.release()
        storage.player = new AudioPlayer(<const char *>url)
        storage.player.setVolume(self.volume)
        storage.player.setLoop(self.loop)
        storage.player.setRate(self.pitch)
        self._fresh = True
        self._flowed = False
        self._failed = False

    def load(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        cdef int result
        self._stop_polling()
        storage.release()
        self._opening = False
        if not self.source:
            return
        self._open()
        if '://' in self.source:
            # C2: a URL load returns at once; _poll reports a failure
            # through on_error.
            self._opening = True
            self._start_polling()
            return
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

    def unload(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        self._stop_polling()
        self._opening = False
        storage.release()
        super().unload()

    def play(self):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if self.state in ('play', 'pause'):
            self.stop()
        if storage.player == NULL or self._failed:
            return
        if storage.player.hasError() or (
                storage.player.isLive() and not self._fresh):
            # Open again: after the stream failed while playing, or to
            # rejoin a live stream where it is now.
            self._open()
            self._opening = True
        elif not self._opening:
            # IMFMediaEngine::Play continues from the current position.
            storage.player.seek(0)
        self._fresh = False
        storage.player.play()
        self._moved = (None, 0)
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
        self._moved = (None, 0)
        super().resume()

    def seek(self, position):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        if storage.player == NULL:
            return
        if storage.player.isLive():
            Logger.debug('Audio: mediafoundation: seek() ignored on a live '
                         'stream (%s)' % self.source)
            return
        storage.player.seek(position)
        self._moved = (None, 0)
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
        if storage.player == NULL:
            self._poll_ev = None
            return False
        if self._opening and storage.player.waitReady(0) != 0:
            self._opening = False
            # Decided now, before the end of a live stream gives it a
            # duration.
            storage.player.isLive()
        if storage.player.hasError():
            error = storage.player.lastError().decode('utf-8', 'replace')
            self._fail(_explain(error, self.source))
            return False
        if self.state == 'stop':
            if self._opening:
                return
            self._poll_ev = None
            return False
        if storage.player.isEOS():
            if storage.player.isLive():
                self._fail('the stream ended (the server closed the '
                           'connection)')
            else:
                self._stop_polling()
                self._do_eos()
            return False
        if self.state == 'play' and '://' in self.source:
            position = storage.player.position()
            now = time.monotonic()
            if position != self._moved[0]:
                self._moved = (position, now)
                self._flowed = self._flowed or position > 0
            elif now - self._moved[1] >= _STALL_TIMEOUT:
                self._fail('no audio received for %d s' % _STALL_TIMEOUT)
                return False

    def _fail(self, error):
        cdef _MFAudioStorage storage = <_MFAudioStorage>self._storage
        self._stop_polling()
        storage.player.stop()
        self._failed = '://' in self.source and not self._flowed
        self._do_error(error)


SoundLoader.register(SoundMediaFoundation)
