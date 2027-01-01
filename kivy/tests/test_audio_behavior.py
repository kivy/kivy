"""
Audio behavior tests
====================

Plays real files through every registered audio provider and checks what
the provider rules in :class:`kivy.core.audio_output.Sound` require:
events and their order, state, position, pause, restart, unloading, and
files that can't be played. Each test constructs the provider class
directly, so a failing provider can't fall back to another one.

Needs an audio device. A provider that can't play here is skipped with
the reason; ``KIVY_TEST_AUDIO=0`` skips the whole file.

Each provider plays one format (``GATE_FORMATS``), plus the format cases
in ``_GATE_EXTRA`` and ``_ERROR_REQUIRED``, which check Kivy logic of
their own. ``KIVY_TEST_AUDIO_FORMATS=all`` plays every format, as CI does
when a change touches the audio providers or their dependencies; see
``kivy/tests/audio_common.py``.

How long a sound takes to start, and how late its end is reported, depend
on the provider and the platform. The tests wait up to ``LATE_END`` (1 s)
for either; a provider or device that needs more gets a
``_KNOWN_FAILURES`` entry saying so.

The ``test_timing_*`` tests check how fast a provider is: the end reported
within ``LATE_END``, a seek while playing landing within 0.15 s, a paused
position steady within 0.05 s. They run only with
``KIVY_TEST_AUDIO_TIMING=1``; the other tests check the same behavior
without a time limit a busy machine could miss.

Waits for a condition (a load, a start, an end) are longer under CI, and
``KIVY_TEST_AUDIO_REQUIRE`` turns a provider's skips into failures; see
``kivy/tests/audio_common.py``.
``test_audio_contracts.py`` checks the same rules without a device.

What CI doesn't check: runners have no audio device, so sdl3 plays to
SDL's dummy driver, and the ``test_timing_*`` tests are skipped: there
they would time the runner, not the provider. ``mediafoundation`` can't
open a file without a device, so its tests here skip; ``android`` and
``avplayer`` on devices run only as fakes (``test_audio_android.py``,
``test_audio_avplayer.py``), and ``ffpyplayer`` isn't run
(``_KNOWN_CRASHES``). For a change to a provider, run this file with
``KIVY_TEST_AUDIO_TIMING=1`` on a machine with an audio device.

Files in ``audio_fixtures/``, each in every format of ``EXTENSIONS``:

- ``short1``: a 1.0 s 440 Hz sine, 48 kHz mono.
- ``notaudio``: 4 KiB of random bytes.
- ``damaged``: the header of a 10 s file, then 64 KiB of random bytes.

A provider that opens ``http`` URLs (:meth:`Sound.schemes`) also runs every
test with the MP3 files served over HTTP from this process (``STREAM``).
"""

import functools
import io
import mimetypes
import os
import random
import re
import shutil
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

if os.environ.get('KIVY_TEST_AUDIO') == '0':
    pytest.skip('Audio is not available', allow_module_level=True)

from kivy.tests.audio_common import (
    audio_timing, formats_wanted, required_providers, skip_or_fail, timeout)

FIXTURES = os.path.join(os.path.dirname(__file__), 'audio_fixtures')
EXTENSIONS = ('wav', 'flac', 'mp3', 'ogg', 'opus', 'aiff', 'm4a', 'aac', 'caf')
# The ext of the stream cases: the MP3 fixtures over HTTP.
STREAM = 'http-mp3'

# (provider, platform, ext, test) tuples; all but provider may be '*'. A
# match is marked xfail(strict=True), so a fix fails the run until its
# entry is removed. Each provider's contract work removes its entries.
_KNOWN_FAILURES = {
    # AVAudioPlayer accepts random bytes that contain a false MP3 frame
    # sync, and plays 26 ms of noise. AVPlayer opens the same file over
    # HTTP, estimates a length of 2 s, and plays to the end.
    ('avplayer', '*', 'mp3', 'test_notaudio'),
    ('avplayer', '*', 'mp3', 'test_source_notaudio'),
    ('avplayer', '*', STREAM, 'test_notaudio'),
    ('avplayer', '*', STREAM, 'test_source_notaudio'),
}

# Cases that crash the test process, in the same format. They are reported
# as xfail without running; remove the entry with the fix.
_KNOWN_CRASHES = {
    # unload() leaves each MediaPlayer running until garbage collection,
    # and after a few dozen tests ffpyplayer segfaults in load() or
    # get_pts(); with damaged.ogg, whose duration never arrives, every time.
    ('ffpyplayer', '*', '*', '*'),
}

# Damaged files a provider must report through on_error: its native play
# fails, or playback ends having played nothing. Other damaged files may
# end normally instead, since some frameworks play the random bytes as
# noise.
_ERROR_REQUIRED = {
    ('sdl3', '*', 'flac'),
    ('sdl3', '*', 'ogg'),
    ('avplayer', '*', 'flac'),
    ('android', 'android', 'aac'),
    ('android', 'android', 'flac'),
    ('android', 'android', 'm4a'),
    ('android', 'android', 'ogg'),
    ('android', 'android', 'opus'),
    ('mediafoundation', 'win', 'flac'),
    ('mediafoundation', 'win', 'm4a'),
}

# Unless KIVY_TEST_AUDIO_FORMATS says otherwise, each test plays the first
# of these a provider claims. Every provider plays mp3, through a decoder
# plugin (the path of the GStreamer deadlock, see test_unload_cycles).
GATE_FORMATS = ('mp3', 'wav')

# Format cases that check Kivy logic of their own, run besides the gate
# format: (provider, platform, ext, test), as in _KNOWN_FAILURES. The
# damaged files in _ERROR_REQUIRED also run test_damaged.
_GATE_EXTRA = {
    # Raw ADTS has no duration field; providers estimate the length.
    ('*', '*', 'aac', 'test_load'),
    # Providers open and play a URL through code of its own.
    ('*', '*', STREAM, '*'),
}

LENGTH = 1.0
# The end may come this much before LENGTH after play(), or this much
# after it (start and end timing depend on the provider; see the module
# docstring).
EARLY_END = 0.3
LATE_END = 1.0
# After a restart, the position may be ahead of the time since play() by
# this much (audio the provider has already buffered).
RESTART_AHEAD = 0.18
VOLUME = 0.1


def _matches(entries, key):
    return any(
        all(want in ('*', got) for want, got in zip(entry, key))
        for entry in entries)


def _selected(key, claimed):
    '''Whether the case ``key`` (provider, platform, ext, test) runs.'''
    wanted = formats_wanted()
    name, platform, ext, test = key
    if wanted == 'all':
        return True
    if wanted:
        return ext in wanted
    gate = next((e for e in GATE_FORMATS + EXTENSIONS if e in claimed), None)
    return (ext == gate or _matches(_GATE_EXTRA, key)
            or test == 'test_damaged'
            and _matches(_ERROR_REQUIRED, (name, platform, ext)))


def pytest_generate_tests(metafunc):
    if 'provider' not in metafunc.fixturenames:
        return
    from kivy.core.audio_output import SoundLoader
    from kivy.utils import platform
    cases = []
    for provider in SoundLoader._classes:
        name = provider._provider_name
        claimed = [ext for ext in EXTENSIONS if ext in provider.extensions()]
        streams = [STREAM] if 'http' in provider.schemes() else []
        for ext in claimed + streams:
            key = (name, platform, ext, metafunc.function.__name__)
            if not _selected(key, claimed):
                continue
            marks = []
            if _matches(_KNOWN_CRASHES, key):
                marks.append(pytest.mark.xfail(
                    run=False, reason='listed in _KNOWN_CRASHES'))
            elif _matches(_KNOWN_FAILURES, key):
                marks.append(pytest.mark.xfail(
                    strict=True, reason='listed in _KNOWN_FAILURES'))
            cases.append(pytest.param(
                provider, ext, marks=marks, id='%s-%s' % (name, ext)))
    metafunc.parametrize(('provider', 'ext'), cases)


if sys.platform in ('darwin', 'ios'):
    import ctypes

    _cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/'
                      'CoreFoundation')
    _cf.CFRunLoopRunInMode.restype = ctypes.c_int32
    _cf.CFRunLoopRunInMode.argtypes = (
        ctypes.c_void_p, ctypes.c_double, ctypes.c_bool)
    _default_mode = ctypes.c_void_p.in_dll(_cf, 'kCFRunLoopDefaultMode')
    _RUN_FINISHED = 1

    def _sleep(seconds):
        # AVFoundation delivers delegate callbacks on the main run loop,
        # which an app's window runs and a test has to run itself.
        start = time.monotonic()
        if _cf.CFRunLoopRunInMode(_default_mode, seconds, False) == \
                _RUN_FINISHED:
            time.sleep(max(0., seconds - (time.monotonic() - start)))
else:
    _sleep = time.sleep


class _RangeHandler(SimpleHTTPRequestHandler):
    '''Serves FIXTURES, with the range requests media players make.'''

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        # GStreamer's first request has no Range header; without this on
        # that full response, it treats the file as not seekable.
        self.send_header('Accept-Ranges', 'bytes')
        super().end_headers()

    def send_head(self):
        match = re.fullmatch(r'bytes=(\d*)-(\d*)',
                             self.headers.get('Range', ''))
        if match is None:
            return super().send_head()
        try:
            with open(self.translate_path(self.path), 'rb') as f:
                data = f.read()
        except OSError:
            self.send_error(404)
            return None
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(int(last), len(data) - 1) if last else len(data) - 1
        else:
            start, end = max(0, len(data) - int(last or 0)), len(data) - 1
        if start >= len(data) or start > end:
            self.send_error(416)
            return None
        self.send_response(206)
        self.send_header('Content-Type', mimetypes.guess_type(self.path)[0]
                         or 'application/octet-stream')
        self.send_header('Content-Range',
                         'bytes %d-%d/%d' % (start, end, len(data)))
        self.send_header('Content-Length', str(end - start + 1))
        self.end_headers()
        return io.BytesIO(data[start:end + 1])


@functools.cache
def _server_url():
    server = ThreadingHTTPServer(
        ('127.0.0.1', 0),
        functools.partial(_RangeHandler, directory=FIXTURES))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return 'http://127.0.0.1:%d/' % server.server_address[1]


def _pump(clock):
    clock.tick()
    _sleep(0.01)


def _wait_for(clock, condition, seconds):
    deadline = time.monotonic() + timeout(seconds)
    while not condition():
        if time.monotonic() > deadline:
            return False
        _pump(clock)
    return True


class _Events(list):
    '''The names of the events a sound dispatches, in order.'''

    def __init__(self, sound):
        super().__init__()
        sound.bind(
            on_play=lambda *args: self.append('on_play'),
            on_stop=lambda *args: self.append('on_stop'),
            on_eos=lambda *args: self.append('on_eos'),
            on_error=lambda *args: self.append('on_error'))


# provider name -> why it can't play here, or None
_cannot_play = {}


def _why_cannot_play(provider, clock):
    # Any one format playing shows there's a device; formats the provider
    # fails on are reported by the tests instead.
    problems = []
    for ext in EXTENSIONS:
        if ext not in provider.extensions():
            continue
        name = 'short1.%s' % ext
        try:
            sound = provider(source=os.path.join(FIXTURES, name))
        except Exception as e:
            problems.append('%s: %s: %s' % (name, type(e).__name__, e))
            continue
        try:
            sound.volume = VOLUME
            sound.play()
            if _wait_for(clock, lambda: (sound.get_pos() or 0) > 0, 1.0):
                return None
            problems.append('%s: no playback' % name)
        finally:
            sound.unload()
    return 'nothing plays (no audio device?): ' + '; '.join(problems)


class _Harness:

    def __init__(self, provider, ext, clock):
        self.provider = provider
        self.ext = ext
        self.stream = ext == STREAM
        self.clock = clock
        self.sounds = []

    def path(self, kind='short1'):
        if self.stream:
            return '%s%s.mp3' % (_server_url(), kind)
        return os.path.join(FIXTURES, '%s.%s' % (kind, self.ext))

    def copy(self, tmp_path):
        '''Another source with the same audio.'''
        if self.stream:
            return self.path() + '?copy'
        other = str(tmp_path / ('other.' + self.ext))
        shutil.copy(self.path(), other)
        return other

    def load(self, kind='short1', source=None):
        '''Returns the sound and its _Events.'''
        sound = self.provider(source=source or self.path(kind))
        self.sounds.append(sound)
        sound.volume = VOLUME
        events = _Events(sound)
        if self.stream:
            # A URL opens after load() returns.
            self.wait_for(lambda: sound.length > 0 or events, 5.0)
        return sound, events

    def wait(self, seconds):
        '''A fixed wait, the same under CI: for checking that something
        does not happen.'''
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            _pump(self.clock)

    def wait_for(self, condition, seconds):
        '''Waits for ``condition``, up to ``seconds`` (longer under CI).'''
        return _wait_for(self.clock, condition, seconds)

    def close(self):
        for sound in self.sounds:
            sound.unload()


@pytest.fixture
def audio(provider, ext, kivy_clock):
    name = provider._provider_name
    if name not in _cannot_play:
        # Once more before deciding: a stall during the probe shouldn't
        # skip every test of the provider.
        _cannot_play[name] = (_why_cannot_play(provider, kivy_clock)
                              and _why_cannot_play(provider, kivy_clock))
    if _cannot_play[name]:
        skip_or_fail(name, '%s: %s' % (name, _cannot_play[name]))
    harness = _Harness(provider, ext, kivy_clock)
    try:
        yield harness
    finally:
        harness.close()


def _play_to_end(audio, sound):
    return audio.wait_for(lambda: sound.state == 'stop', LENGTH + LATE_END)


def _assert_restarted(sound, restarted):
    # A busy runner can stall the test well past a short wait while the
    # sound plays on, so compare with the time that actually passed. A
    # sound that kept its old position (about 0.5 s) is still caught.
    pos = sound.get_pos()
    assert pos < time.monotonic() - restarted + RESTART_AHEAD


def test_required_providers_are_registered():
    from kivy.core.audio_output import SoundLoader
    registered = {provider._provider_name
                  for provider in SoundLoader._classes}
    assert required_providers() <= registered, (
        'KIVY_TEST_AUDIO_REQUIRE names providers that are not registered')


def _assert_length(audio, sound):
    # Raw ADTS has no duration field; frameworks estimate it.
    tolerance = 0.1 if audio.ext == 'aac' else 0.05
    assert sound.length == pytest.approx(LENGTH, abs=tolerance)


def test_load(audio):
    sound, events = audio.load()
    assert isinstance(sound, audio.provider)
    _assert_length(audio, sound)
    assert sound.state == 'stop'
    assert events == []


def test_length_and_volume_kept_over_play(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.2)
    _assert_length(audio, sound)
    sound.stop()
    _assert_length(audio, sound)
    assert sound.volume == VOLUME


def test_play_to_end(audio):
    sound, events = audio.load()
    # Timed from before play(), so a stall anywhere only makes the sound
    # seem longer: an end reported early is still caught.
    started = time.monotonic()
    sound.play()
    assert sound.state == 'play'
    assert events == ['on_play']
    assert audio.wait_for(lambda: sound.state == 'stop', LENGTH + LATE_END + 1)
    assert time.monotonic() - started > LENGTH - EARLY_END
    audio.wait(0.2)
    assert events == ['on_play', 'on_eos', 'on_stop']


@audio_timing
def test_timing_end(audio):
    sound, events = audio.load()
    sound.play()
    started = time.monotonic()
    assert audio.wait_for(lambda: sound.state == 'stop', LENGTH + LATE_END + 1)
    assert time.monotonic() - started < LENGTH + LATE_END


def test_loop(audio):
    sound, events = audio.load()
    sound.loop = True
    sound.play()
    positions = []

    def wrapped():
        positions.append(sound.get_pos())
        return any(later < earlier - 0.5
                   for earlier, later in zip(positions, positions[1:]))
    assert audio.wait_for(wrapped, LENGTH + LATE_END + 0.5)
    # A late on_eos for the pass that just ended would arrive now.
    audio.wait(0.2)
    assert sound.state == 'play'
    assert events == ['on_play']
    sound.stop()
    assert sound.state == 'stop'
    assert events == ['on_play', 'on_stop']


def test_pause(audio):
    sound, events = audio.load()
    sound.play()
    # However long playback takes to start.
    assert audio.wait_for(lambda: sound.get_pos() > 0.2, LATE_END + 0.2)
    sound.pause()
    assert sound.state == 'pause'
    paused_at = sound.get_pos()
    assert paused_at > 0.15
    audio.wait(0.3)
    assert sound.state == 'pause'
    # A sound that kept playing would be 0.3 s on; how still a paused
    # position stays is test_timing_pause's.
    assert sound.get_pos() == pytest.approx(paused_at, abs=0.15)
    sound.resume()
    assert sound.state == 'play'
    assert audio.wait_for(lambda: sound.get_pos() > paused_at + 0.05,
                          LATE_END)
    assert _play_to_end(audio, sound)
    audio.wait(0.2)
    assert events == ['on_play', 'on_eos', 'on_stop']


@audio_timing
def test_timing_pause(audio):
    sound, events = audio.load()
    sound.play()
    assert audio.wait_for(lambda: sound.get_pos() > 0.2, LATE_END + 0.2)
    sound.pause()
    paused_at = sound.get_pos()
    audio.wait(0.3)
    assert sound.get_pos() == pytest.approx(paused_at, abs=0.05)


def test_seek_playing(audio):
    # Where the seek lands is test_seek_paused's and test_timing_seek's:
    # while the sound plays on, a check of the position is a race against
    # the clock.
    sound, events = audio.load()
    sound.play()
    audio.wait(0.1)
    sound.seek(0.5)
    audio.wait(0.15)
    assert sound.state == 'play'
    assert events == ['on_play']


@audio_timing
def test_timing_seek(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.1)
    sound.seek(0.5)
    # Some providers seek asynchronously. Playing on alone, the position
    # can't reach 0.4 s within this wait.
    audio.wait_for(lambda: abs(sound.get_pos() - 0.5) <= 0.1, 0.15)
    assert sound.get_pos() == pytest.approx(0.5, abs=0.1)


def test_seek_paused(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.2)
    sound.pause()
    assert sound.state == 'pause'
    sound.seek(0.6)
    # Paused, the position can't move by itself: waiting longer is safe.
    audio.wait_for(lambda: abs(sound.get_pos() - 0.6) <= 0.1, 0.3)
    assert sound.get_pos() == pytest.approx(0.6, abs=0.1)
    seeked = sound.get_pos()
    sound.resume()
    audio.wait(0.05)
    # Plays on from the seek, never from where it paused (about 0.2 s).
    positions = []

    def moved_on():
        if sound.state != 'play':
            return True
        positions.append(sound.get_pos())
        return positions[-1] > seeked + 0.1
    assert audio.wait_for(moved_on, LATE_END)
    assert all(pos > seeked - 0.05 for pos in positions)
    # A stall after resume() can let it play to its end.
    assert events in (['on_play'], ['on_play', 'on_eos', 'on_stop'])


def test_volume_pitch(audio):
    sound, events = audio.load()
    sound.volume = VOLUME / 2
    sound.pitch = 1.25
    sound.play()
    audio.wait(0.1)
    sound.volume = VOLUME
    sound.pitch = 0.8
    audio.wait(0.2)
    assert sound.state == 'play'
    assert events == ['on_play']


def test_notaudio(audio):
    from kivy.core.audio_output import SoundLoadError
    if audio.stream:
        # A URL's provider reports it through on_error instead.
        sound, events = audio.load('notaudio')
        assert events == ['on_error']
        assert sound.state == 'stop'
        return
    with pytest.raises(SoundLoadError):
        audio.load('notaudio')


def test_source_notaudio(audio):
    sound, events = audio.load()
    sound.source = audio.path('notaudio')
    assert audio.wait_for(lambda: events, 1.0)
    assert events == ['on_error']
    assert sound.state == 'stop'
    sound.play()
    audio.wait(0.3)
    assert sound.state == 'stop'
    assert events == ['on_error']


def test_restart(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.5)
    restarted = time.monotonic()
    sound.play()
    assert sound.state == 'play'
    assert events == ['on_play', 'on_stop', 'on_play']
    audio.wait(0.02)
    _assert_restarted(sound, restarted)


def test_restart_from_pause(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.5)
    sound.pause()
    assert sound.state == 'pause'
    restarted = time.monotonic()
    sound.play()
    assert sound.state == 'play'
    assert events == ['on_play', 'on_stop', 'on_play']
    audio.wait(0.02)
    _assert_restarted(sound, restarted)


def test_stop_when_stopped(audio):
    sound, events = audio.load()
    sound.stop()
    assert events == []
    sound.play()
    sound.stop()
    sound.stop()
    assert sound.state == 'stop'
    assert events == ['on_play', 'on_stop']


def test_unload_playing(audio):
    sound, events = audio.load()
    sound.play()
    audio.wait(0.2)
    sound.unload()
    assert sound.state == 'stop'
    audio.wait(1.5)
    assert sound.state == 'stop'
    assert events == ['on_play', 'on_stop']


def test_unload_loaded(audio):
    sound, events = audio.load()
    sound.unload()
    audio.wait(1.5)
    assert sound.state == 'stop'
    assert events == []


def test_source_change_stopped(audio, tmp_path):
    other = audio.copy(tmp_path)
    sound, events = audio.load()
    sound.source = other
    audio.wait(0.3)
    assert sound.state == 'stop'
    assert events == []


def test_source_change_playing(audio, tmp_path):
    other = audio.copy(tmp_path)
    sound, events = audio.load()
    sound.play()
    audio.wait(0.2)
    sound.source = other
    audio.wait(0.5)
    assert sound.state == 'stop'
    assert events == ['on_play', 'on_stop']


def _skip_gstreamer_deadlock(audio):
    '''GStreamer before 1.28.10 can deadlock while a pipeline starts: its
    urisourcebin sets up parsebin on typefind's streaming thread while the
    pipeline goes from READY to PAUSED, and each thread waits for a lock the
    other holds (GStreamer issue 4472, fixed in 1.28.10). On Windows CI
    runners, with the 1.28.9 wheels, it hangs a gstplayer load now and then,
    and the 50 loads per format of test_unload_cycles hit it most; the hung
    pipeline can make the next loads fail too. Kivy pins 1.28.10 on Windows,
    so this only skips the test with an older GStreamer.
    '''
    module = sys.modules[audio.provider.__module__]
    if (module.__name__.endswith('.audio_gstplayer')
            and sys.platform == 'win32'
            and tuple(module._version[:3]) < (1, 28, 10)):
        pytest.skip(
            'GStreamer %s can deadlock starting a pipeline (fixed in '
            '1.28.10): https://gitlab.freedesktop.org/gstreamer/gstreamer'
            '/-/issues/4472' % '.'.join(map(str, module._version[:3])))


def test_unload_cycles(audio):
    _skip_gstreamer_deadlock(audio)
    recorded = []
    for _ in range(50):
        sound = audio.provider(source=audio.path())
        events = _Events(sound)
        sound.volume = VOLUME
        sound.play()
        sound.unload()
        recorded.append(events)
        _pump(audio.clock)
    audio.wait(0.5)
    assert recorded == [['on_play', 'on_stop']] * 50


_OPERATIONS = (
    lambda sound, rng: sound.play(),
    lambda sound, rng: sound.pause(),
    lambda sound, rng: sound.resume(),
    lambda sound, rng: sound.stop(),
    lambda sound, rng: sound.seek(rng.uniform(0, 0.8)),
    lambda sound, rng: setattr(sound, 'volume', VOLUME * rng.random()),
    lambda sound, rng: setattr(sound, 'pitch', rng.uniform(0.5, 2)),
)


def test_random_operations(audio):
    # Faster than some players carry commands out.
    rng = random.Random(9)
    sound, events = audio.load()
    for _ in range(200):
        rng.choice(_OPERATIONS)(sound, rng)
        audio.wait(rng.uniform(0, 0.02))
    sound.pitch = 1.
    sound.stop()
    audio.wait(0.5)
    assert sound.state == 'stop'
    playing = False
    for event in events:
        assert event != 'on_error'
        if event == 'on_play':
            assert not playing
            playing = True
        elif event == 'on_stop':
            assert playing
            playing = False
    del events[:]
    sound.play()
    assert _play_to_end(audio, sound)
    audio.wait(0.2)
    assert events == ['on_play', 'on_eos', 'on_stop']


def test_damaged(audio):
    from kivy.core.audio_output import SoundLoadError
    from kivy.utils import platform
    try:
        sound, events = audio.load('damaged')
    except SoundLoadError:
        return
    terminal = ('on_error', 'on_eos', 'on_stop')
    sound.play()
    timeout = sound.length + 2 if sound.length > 0 else 12
    assert audio.wait_for(
        lambda: sound.state == 'stop'
        and any(event in terminal for event in events), timeout)
    # Late duplicates would arrive now.
    audio.wait(0.3)
    assert sound.state == 'stop'
    assert events.count('on_play') <= 1
    ends = [event for event in events if event != 'on_play']
    if _matches(_ERROR_REQUIRED,
                (audio.provider._provider_name, platform, audio.ext)):
        assert ends == ['on_error']
    else:
        assert ends in (['on_error'], ['on_eos', 'on_stop'])
