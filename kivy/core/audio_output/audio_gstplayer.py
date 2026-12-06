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
'''

import time

from kivy.lib.gstplayer import (
    GstPlayer, get_runtime_info, init_status, init_wait, filename_to_uri,
    STATE_PAUSED, STATE_PLAYING)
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


class SoundGstplayer(Sound):
    _provider_name = 'gstplayer'

    @staticmethod
    def extensions():
        return ('wav', 'ogg', 'oga', 'opus', 'mp3', 'm4a', 'aac', 'flac',
                'mp4', 'webm')

    def __init__(self, **kwargs):
        self._player = None
        self._tick = None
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
        is_url = '://' in source
        uri = source if is_url else filename_to_uri(source)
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
        player = GstPlayer(uri, sink=None)
        try:
            player.build()
        except RuntimeError as e:
            raise SoundLoadError(str(e))
        self._player = player
        player.set_volume(self.volume)
        player.set_state(STATE_PAUSED)
        if is_url:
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
        if self._player is not None:
            self._player.teardown()
            self._player = None
        self._length = 0
        self._segment = False
        self._pending = []
        super(SoundGstplayer, self).unload()

    def play(self):
        if self.state != 'stop':
            self.stop()
        if self._player is None:
            return
        self._player.set_volume(self.volume)
        self._seek_native(0.)
        self._player.set_state(STATE_PLAYING)
        self._start_tick()
        super(SoundGstplayer, self).play()
        # get_pos() may still report where the pipeline was before the seek.
        self._mark_start(0.)

    def stop(self):
        if self.state == 'stop':
            return
        if self._player is not None:
            self._player.set_state(STATE_PAUSED)
            self._seek_native(0.)
        self._stop_tick()
        super(SoundGstplayer, self).stop()

    def pause(self):
        if self.state != 'play':
            return
        if self._player is not None:
            self._player.set_state(STATE_PAUSED)
        self._stop_tick()
        super(SoundGstplayer, self).pause()

    def resume(self):
        if self.state != 'pause':
            return
        if self._player is not None:
            self._player.set_state(STATE_PLAYING)
        self._last_pos = None
        self._start_tick()
        super(SoundGstplayer, self).resume()

    def seek(self, position):
        if self._player is None or self.state == 'stop':
            return
        self._seek_native(max(0., float(position)))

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
        if self._player is not None and self.state != 'stop':
            self._seek_native(self.get_pos())

    def on_loop(self, instance, loop):
        if self._player is not None and self.state != 'stop' and \
                bool(loop) != self._segment:
            # Turned off, the pass playing ends with EOS (C4).
            self._seek_native(self.get_pos())

    # ---------- GStreamer ----------

    def _seek_native(self, position):
        # Messages from before a flushing seek are stale: a segment-done
        # would queue a pass the seek just discarded.
        self._pending.extend(
            m for m in self._player.pop_messages()
            if m[0] in ('error', 'missing-plugin'))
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
            elif errors or self.state != 'play':
                continue
            elif kind == 'eos':
                self._on_eos()
            elif kind == 'segment-done':
                self._on_segment_done()
        if errors:
            self._stop_tick()
            player.teardown()
            self._player = None
            self._do_error(error_text(errors, missing))
        elif self.state != 'play':
            # A URL that finished loading, or the sound ended.
            self._stop_tick()

    def _on_eos(self):
        if self.loop and self._ended_early() is None:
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
