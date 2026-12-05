'''
Audio Gstplayer
===============

.. versionadded:: 1.8.0

.. versionchanged:: 3.0.0
    Rewritten on the new GStreamer core shared with the ``gstplayer`` video
    provider: GStreamer is loaded at run time, and end of stream and errors
    are polled from the Clock instead of delivered on GStreamer's threads.
    The provider is now tried after ``sdl3``, so it plays the formats SDL3
    doesn't; ``KIVY_AUDIO_OUTPUT=gstplayer`` makes it the first choice.

Implementation of :class:`~kivy.core.audio_output.Sound` with GStreamer 1.x
(``playbin3``, audio only). See :mod:`kivy.core.video.video_gstplayer` for
where GStreamer comes from.

- :meth:`~kivy.core.audio_output.Sound.load` waits for GStreamer to open
  a local file (up to 2 s; usually under 100 ms) and raises
  :class:`~kivy.core.audio_output.SoundLoadError` with GStreamer's error
  when it can't. The first sound also waits for GStreamer to initialize,
  which takes several seconds the first time GStreamer runs on a machine
  (up to 30 s).
- :attr:`~kivy.core.audio_output.Sound.pitch` changes the speed and the
  pitch together (2 is an octave higher).
- :attr:`~kivy.core.audio_output.Sound.loop` wraps without a gap for wav,
  ogg, opus and flac. mp3 and AAC (m4a, aac) files replay their encoder
  delay and padding at each wrap: about 30 ms of silence for mp3 and 45 ms
  for AAC.
- :meth:`~kivy.core.audio_output.Sound.seek` is ignored while the sound
  is stopped.

Streams
-------

This provider opens ``http``, ``https``, ``rtsp`` and ``rtspt`` URLs (see
:meth:`~kivy.core.audio_output.Sound.schemes`): audio files on a web
server, internet radio (Icecast or Shoutcast), HLS (``.m3u8``) and DASH
(``.mpd``) streams, and RTSP. On Windows, ``mediafoundation`` comes first
for ``http`` and ``https``; pass ``audio_output_provider='gstplayer'`` to
:meth:`~kivy.core.audio_output.SoundLoader.load` to play them here.

- :meth:`~kivy.core.audio_output.Sound.load` returns at once. A URL that
  can't be opened dispatches ``on_error`` with GStreamer's error.
- A live stream has no end: :attr:`~kivy.core.audio_output.Sound.length`
  is 0, :meth:`~kivy.core.audio_output.Sound.seek` does nothing, and
  :meth:`~kivy.core.audio_output.Sound.get_pos` counts from 0 where
  playback started. After a stop,
  :meth:`~kivy.core.audio_output.Sound.play` joins the stream again where
  it is now; :meth:`~kivy.core.audio_output.Sound.resume` continues from
  where it paused.
- A live stream that fails after it started dispatches ``on_error`` with
  GStreamer's error after "the stream stopped: ". One that the server
  closes, or stops sending, dispatches ``on_error``, not ``on_eos``:
  GStreamer gives up after 15 s for ``http`` and about 27 s for RTSP.
- GStreamer can wait forever for an RTSP stream whose audio never
  arrives, so Kivy dispatches ``on_error`` after 30 s of playing without
  progress.
- :meth:`~kivy.core.audio_output.Sound.play` after ``on_error`` opens the
  URL again if the stream had played; after a URL that couldn't be
  opened, it does nothing, and
  :meth:`~kivy.core.audio_output.Sound.load` tries again.
'''

import time

from kivy.lib.gstplayer import (
    GstPlayer, get_runtime_info, init_status, init_wait, filename_to_uri,
    STATE_PAUSED, STATE_PLAYING, STATE_CHANGE_NO_PREROLL)
from kivy.lib.gstplayer._policy import BusError, error_text
from kivy.core.audio_output import Sound, SoundLoader, SoundLoadError
from kivy.logger import Logger
from kivy.clock import Clock

_version = get_runtime_info()[0]
Logger.info('AudioGstplayer: Using GStreamer {}'.format(
    '.'.join(map(str, _version[:3]))))

# Preroll (or an error) for a local file (C2).
_LOAD_TIMEOUT = 2.0
# GStreamer's initialization. The first run on a machine scans the plugins:
# 4-5 s on Windows, and over 10 s when they aren't in the file cache.
_INIT_TIMEOUT = 30.0
_POLL_INTERVAL = 1 / 30.
# How far ahead of the output GStreamer may read, in seconds of audio. A
# loop that wraps faster than its audio plus this is playing damaged data.
_READ_AHEAD = 5.0
# A stream with no duration this long after preroll is live. Raw AAC (ADTS)
# gets its duration just after preroll.
_LIVE_WAIT = 1.0
# C3: GStreamer can wait forever for an RTSP stream whose audio never
# arrives; give up after this many seconds of playing with neither the
# position nor the buffer moving. Longer than GStreamer takes to give up on
# a stream that stops sending: 15 s for http, about 27 s for RTSP.
_STALL_TIMEOUT = 30


class SoundGstplayer(Sound):
    _provider_name = 'gstplayer'

    @staticmethod
    def extensions():
        return ('wav', 'ogg', 'oga', 'opus', 'mp3', 'm4a', 'aac', 'flac',
                'mp4', 'webm')

    @staticmethod
    def schemes():
        return ('http', 'https', 'rtsp', 'rtspt')

    def __init__(self, **kwargs):
        self._player = None
        self._tick = None
        self._uri = None
        self._url = False
        # Prerolled and known to be live or not (or a live source, which
        # doesn't preroll).
        self._opened = False
        # When a stream prerolled, while _opened waits for its duration.
        self._prerolled = None
        # A stream with no end: live HLS, internet radio, RTSP.
        self._live = False
        # A live source in GStreamer's sense (RTSP): not held for buffering.
        self._live_source = False
        # play() wasn't called since the pipeline was built.
        self._fresh = False
        self._buffer = 100
        # A seek() made while a stream was opening.
        self._pending_seek = None
        # For a stream: the position last seen moving, and when.
        self._moved = (None, 0)
        # The position moved since the pipeline was built.
        self._flowed = False
        # The URL failed before any audio played: play() does nothing (C2).
        self._failed = False
        self._length = 0
        # Whether the last flushing seek was a segment seek (loop on).
        self._segment = False
        self._seeked_at = 0
        self._wraps = 0
        # (time, position) of the last get_pos() the sink got right.
        self._last_pos = None
        # Errors popped from the bus by a seek, reported by _poll.
        self._pending = []
        super(SoundGstplayer, self).__init__(**kwargs)

    # ---------- Sound API ----------

    def load(self):
        self.unload()
        source = self.source
        if not source:
            return
        self._url = '://' in source
        uri = source if self._url else filename_to_uri(source)
        if uri is None:
            raise SoundLoadError('not a valid file name')
        state, error = init_status()
        if state != 'ok':
            state, error = init_wait(_INIT_TIMEOUT)
        if state == 'error':
            raise SoundLoadError(error)
        if state != 'ok':
            raise SoundLoadError("GStreamer didn't finish initializing in "
                                 "{:g} s".format(_INIT_TIMEOUT))
        self._uri = uri
        self._build()
        if self._url:
            # Errors arrive later and are reported with on_error (C2).
            self._start_tick()
        else:
            self._wait_preroll()

    def unload(self):
        if self.state != 'stop':
            if self._player is not None:
                self._player.set_state(STATE_PAUSED)
            Sound.stop(self)
        self._stop_tick()
        self._teardown()
        self._uri = None
        self._length = 0
        super(SoundGstplayer, self).unload()

    def play(self):
        if self.state != 'stop':
            self.stop()
        if self._url and not self._failed and (self._player is None or (
                self._live and not self._fresh)):
            # Open the stream again: after it failed while playing, or to
            # join a live stream where it is now.
            self._teardown()
            try:
                self._build()
            except SoundLoadError as e:
                self._do_error(str(e))
                return
        if self._player is None:
            return
        self._fresh = False
        self._player.set_volume(self.volume)
        if self._opened and not self._live:
            self._seek_native(0.)
        super(SoundGstplayer, self).play()
        self._apply_state()
        self._moved = (None, time.monotonic())
        self._start_tick()
        # get_pos() may still report where the pipeline was before the seek.
        self._mark_start(0.)

    def stop(self):
        if self.state == 'stop':
            return
        if self._player is not None:
            if self._live:
                # Disconnect; play() joins the stream again.
                self._teardown()
            else:
                self._player.set_state(STATE_PAUSED)
                if self._opened:
                    self._seek_native(0.)
        if self._opened or self._player is None:
            self._stop_tick()
        super(SoundGstplayer, self).stop()

    def pause(self):
        if self.state != 'play':
            return
        super(SoundGstplayer, self).pause()
        self._apply_state()
        self._stop_tick()

    def resume(self):
        if self.state != 'pause':
            return
        super(SoundGstplayer, self).resume()
        self._apply_state()
        self._last_pos = None
        self._moved = (None, time.monotonic())
        self._start_tick()

    def seek(self, position):
        if self._player is None or self.state == 'stop':
            return
        if self._live:
            Logger.debug('AudioGstplayer: seek() ignored on a live stream '
                         '({})'.format(self.source))
            return
        position = max(0., float(position))
        if not self._opened:
            self._pending_seek = position
            return
        self._seek_native(position)

    def get_pos(self):
        if self._player is None or self.state == 'stop':
            return 0
        pos = max(0., self._player.position())
        now = time.monotonic()
        last = self._last_pos
        if self._segment and self.state == 'play' and last is not None:
            # Up to 0.5 s before a wrap, the sink already holds the next
            # pass's segment and reports 0.
            guess = last[1] + (now - last[0]) * self.pitch
            if pos < guess - 0.1 and guess < self.length:
                return guess
        self._last_pos = (now, pos)
        return pos

    def _get_length(self):
        if self._player is not None:
            duration = self._player.duration()
            if duration > 0:
                self._length = duration
        return self._length

    def on_volume(self, instance, volume):
        if self._player is not None:
            self._player.set_volume(volume)

    def on_pitch(self, instance, pitch):
        if self._seekable() and self.state != 'stop':
            self._seek_native(self.get_pos())

    def on_loop(self, instance, loop):
        if self._seekable() and self.state != 'stop' and \
                bool(loop) != self._segment:
            # Turned off, the pass playing ends with EOS (C4).
            self._seek_native(self.get_pos())

    # ---------- GStreamer ----------

    def _build(self):
        player = GstPlayer(self._uri, sink=None)
        try:
            player.build()
        except RuntimeError as e:
            raise SoundLoadError(str(e))
        self._player = player
        self._opened = False
        self._prerolled = None
        self._live = self._live_source = False
        self._fresh = True
        self._flowed = False
        self._failed = False
        self._buffer = 100
        self._pending_seek = None
        player.set_volume(self.volume)
        if player.set_state(STATE_PAUSED) == STATE_CHANGE_NO_PREROLL:
            # RTSP: a live source has nothing to preroll or seek.
            self._live = self._live_source = True
            self._opened = True

    def _teardown(self):
        if self._player is not None:
            self._player.teardown()
            self._player = None
        self._opened = False
        self._segment = False
        self._pending = []

    def _seekable(self):
        return self._player is not None and self._opened and not self._live

    def _apply_state(self):
        '''PLAYING while the sound plays, except while a stream that isn't
        a live source refills its buffer.'''
        if self._player is None:
            return
        self._player.set_state(
            STATE_PLAYING if self.state == 'play' and (
                self._live_source or self._buffer >= 100) else STATE_PAUSED)

    def _seek_native(self, position):
        # Messages from before a flushing seek are stale: a segment-done
        # would queue a pass the seek just discarded.
        self._pending.extend(
            m for m in self._player.pop_messages()
            if m[0] in ('error', 'missing-plugin', 'buffering'))
        self._segment = bool(self.loop)
        self._player.segment_seek(position, self.pitch, flush=True,
                                  segment=self._segment)
        self._seeked_at = time.monotonic()
        self._wraps = 0
        self._last_pos = None
        self._mark_start(position)

    def _wait_preroll(self):
        player = self._player
        deadline = time.monotonic() + _LOAD_TIMEOUT
        errors, missing = [], []
        while True:
            prerolled = False
            for m in player.pop_messages():
                if m[0] == 'error':
                    errors.append(BusError(*m[1:]))
                elif m[0] == 'missing-plugin':
                    missing.append(m[1])
                elif m[0] == 'async-done':
                    prerolled = True
            if errors:
                raise SoundLoadError(error_text(errors, missing))
            if prerolled:
                break
            if time.monotonic() > deadline:
                raise SoundLoadError(
                    "GStreamer didn't open the file in {:g} s".format(
                        _LOAD_TIMEOUT))
            time.sleep(0.005)
        # Raw AAC (ADTS) has no duration field; GStreamer's estimate comes
        # just after preroll.
        deadline = time.monotonic() + 0.25
        while player.duration() <= 0 and time.monotonic() < deadline:
            time.sleep(0.005)
        self._opened = True
        self._get_length()

    def _start_tick(self):
        if self._tick is None:
            self._tick = Clock.schedule_interval(self._poll, _POLL_INTERVAL)

    def _stop_tick(self):
        if self._tick is not None:
            self._tick.cancel()
            self._tick = None

    def _poll(self, dt):
        player = self._player
        if player is None:
            self._stop_tick()
            return
        messages = self._pending + player.pop_messages()
        self._pending = []
        errors, missing = [], []
        for m in messages:
            kind = m[0]
            if kind == 'error':
                errors.append(BusError(*m[1:]))
            elif kind == 'missing-plugin':
                missing.append(m[1])
            elif errors:
                continue
            elif kind == 'async-done':
                if not self._opened and self._prerolled is None:
                    self._prerolled = time.monotonic()
            elif kind == 'buffering':
                self._buffer = m[1]
                self._moved = (None, time.monotonic())
                self._apply_state()
            elif self.state != 'play':
                continue
            elif kind == 'eos':
                self._on_eos()
            elif kind == 'segment-done':
                self._on_segment_done()
            if self._player is not player:
                return
        if not errors and not self._opened and self._prerolled is not None \
                and (player.duration() > 0 or
                     time.monotonic() - self._prerolled > _LIVE_WAIT):
            self._on_opened()
        if errors:
            played = self._live and self._flowed
            self._stop_tick()
            self._teardown()
            self._failed = not self._flowed
            text = error_text(errors, missing)
            self._do_error('the stream stopped: ' + text if played else text)
        elif self.state != 'play':
            if self._opened:
                # A URL that finished loading, or the sound ended.
                self._stop_tick()
        elif self._url and self._stalled():
            self._stop_tick()
            self._teardown()
            self._failed = not self._flowed
            self._do_error('no audio received for {:g} s'.format(
                _STALL_TIMEOUT))

    def _stalled(self):
        position = self._player.position()
        now = time.monotonic()
        if position != self._moved[0]:
            self._moved = (position, now)
            self._flowed = self._flowed or position > 0
        return now - self._moved[1] > _STALL_TIMEOUT

    def _on_opened(self):
        self._opened = True
        # A stream with no duration once open has no end.
        self._live = self._player.duration() <= 0
        if self._live:
            return
        position, self._pending_seek = self._pending_seek, None
        if position is not None or (self.state != 'stop' and (
                self.loop or self.pitch != 1)):
            self._seek_native(position if position is not None
                              else self.get_pos())

    def _on_eos(self):
        if self._live:
            # RTSP also ends a stream whose server stopped sending.
            reason = ('the server closed the connection or stopped sending'
                      if self._live_source else
                      'the server closed the connection')
            self._stop_tick()
            self._teardown()
            self._do_error('the stream ended ({})'.format(reason))
        elif self.loop and self._ended_early() is None:
            # loop was turned on after this pass's last flushing seek.
            self._seek_native(0.)
        else:
            self._end()

    def _on_segment_done(self):
        if not self._segment:
            return
        # Damaged data can end each pass at once; without this, the loop
        # would go on silently forever.
        self._wraps += 1
        played = (time.monotonic() - self._seeked_at) * self.pitch
        if self._wraps * max(self.length, 0.05) > played + _READ_AHEAD:
            self._stop_tick()
            self._player.set_state(STATE_PAUSED)
            self._do_error('each pass ended at once; the audio data may '
                           'be damaged')
            return
        # Queued after the audio still playing, so the wrap has no gap.
        self._player.segment_seek(0., self.pitch, flush=False, segment=True)

    def _end(self):
        self._stop_tick()
        self._player.set_state(STATE_PAUSED)
        self._do_eos()


SoundLoader.register(SoundGstplayer)
