'''
GStreamer audio provider tests
==============================

They skip without GStreamer, and without an audio output device to play a
generated WAV file on, unless ``KIVY_TEST_AUDIO_REQUIRE`` names
``gstplayer``; see ``kivy/tests/audio_common.py``.
'''

import ctypes
import gc
import math
import os
import socket
import struct
import threading
import time
import wave
import weakref
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from kivy.tests.audio_common import skip_or_fail, timeout

RATE = 44100


@pytest.fixture
def provider():
    try:
        from kivy.core.audio_output import audio_gstplayer
    except ImportError as e:
        skip_or_fail('gstplayer', 'GStreamer is not available: %s' % e)
    return audio_gstplayer.SoundGstplayer


@pytest.fixture
def tone(tmp_path):
    '''One second of 440 Hz.'''
    path = str(tmp_path / 'tone.wav')
    with wave.open(path, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(b''.join(
            struct.pack('<h', int(8000 * math.sin(2 * math.pi * 440 * i
                                                  / RATE)))
            for i in range(RATE)))
    return path


@pytest.fixture
def load(provider, tone, kivy_clock):
    from kivy.core.audio_output import SoundLoadError
    sounds = []

    def load():
        try:
            sound = provider(source=tone)
        except SoundLoadError as e:
            skip_or_fail('gstplayer', 'GStreamer cannot play here: %s' % e)
        sound.volume = 0.1
        sounds.append(sound)
        return sound
    yield load
    for sound in sounds:
        sound.unload()


def _players():
    from kivy.lib.gstplayer import _gstplayer
    gc.collect()
    return len(_gstplayer._players)


def _pump(clock, seconds, until=None):
    # Waiting for a condition: longer under CI. A fixed wait stays fixed.
    if until is not None:
        seconds = timeout(seconds)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        clock.tick()
        if until is not None and until():
            return True
        time.sleep(0.01)
    return False


def test_loads_when_the_source_starts_first(provider, tone, monkeypatch):
    '''GStreamer issue 5450: the source delivers the stream while the thread
    changing the pipeline's state hasn't brought decodebin3 to PAUSED yet.

    uridecodebin3 notifies current-uri between the two, on that thread, so
    a handler that sleeps makes the source win the race. The handlers are
    GLib's own functions: set_state() holds the GIL, so a Python handler
    could deadlock with GStreamer's threads.
    '''
    from kivy.core.audio_output import SoundLoadError, audio_gstplayer
    from kivy.lib.gstplayer import _gstplayer
    try:
        provider(source=tone).unload()
    except SoundLoadError as e:
        skip_or_fail('gstplayer', 'GStreamer cannot play here: %s' % e)
    glib, gobject = _glib_libraries(_gstplayer.get_runtime_info()[1])
    connect = gobject.g_signal_connect_data
    connect.restype = ctypes.c_ulong
    connect.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p,
                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
    swapped = 2     # the handler's first argument is the user data
    calls = ctypes.c_int(0)

    class HeldPlayer(_gstplayer.GstPlayer):
        def build(self):
            super().build()
            for handler, data in (
                    (glib.g_atomic_int_inc, ctypes.addressof(calls)),
                    (glib.g_usleep, 200000)):
                assert connect(
                    self.pipeline_address, b'deep-notify::current-uri',
                    ctypes.cast(handler, ctypes.c_void_p), data, None,
                    swapped)

    monkeypatch.setattr(audio_gstplayer, 'GstPlayer', HeldPlayer)
    sound = provider(source=tone)
    try:
        if not calls.value:
            pytest.skip("this GStreamer doesn't notify current-uri there")
        assert sound.length == pytest.approx(1, abs=0.1)
    finally:
        sound.unload()


def _glib_libraries(gst_path):
    '''GLib and GObject, as loaded with the GStreamer at `gst_path`.'''
    directory, name = os.path.split(gst_path)
    libs = []
    for lib in 'glib', 'gobject':
        lib_name = name.replace('gstreamer-1.0', lib + '-2.0')
        libs.append(ctypes.CDLL(os.path.join(directory, lib_name)))
    return libs


def test_polls_only_while_playing(load, kivy_clock):
    sound = load()
    idle = len(kivy_clock.get_events())
    sound.play()
    assert len(kivy_clock.get_events()) == idle + 1
    sound.pause()
    assert len(kivy_clock.get_events()) == idle
    sound.resume()
    assert len(kivy_clock.get_events()) == idle + 1
    sound.stop()
    assert len(kivy_clock.get_events()) == idle


def test_loop_off_ends_the_pass_playing(load, kivy_clock):
    sound = load()
    events = []
    sound.bind(on_eos=lambda *args: events.append('on_eos'),
               on_stop=lambda *args: events.append('on_stop'))
    sound.loop = True
    sound.play()
    _pump(kivy_clock, 1.3)
    assert sound.state == 'play'
    assert events == []
    sound.loop = False
    assert _pump(kivy_clock, 1.3, lambda: sound.state == 'stop')
    assert events == ['on_eos', 'on_stop']


def test_unload_releases_the_pipeline(provider, tone, load, kivy_clock):
    load()
    before = _players()
    for _ in range(50):
        sound = provider(source=tone)
        sound.play()
        sound.unload()
    kivy_clock.tick()
    assert _players() == before


def test_dropped_stopped_sound_is_released(provider, tone, load,
                                           kivy_clock):
    load()
    before = _players()
    sound = provider(source=tone)
    sound.play()
    sound.stop()
    ref = weakref.ref(sound)
    del sound
    kivy_clock.tick()
    assert _players() == before
    assert ref() is None


def test_dropped_sound_plays_to_the_end(provider, tone, load, kivy_clock):
    load()
    before = _players()
    ended = []
    sound = provider(source=tone)
    sound.volume = 0.1
    sound.bind(on_eos=lambda *args: ended.append(True))
    sound.play()
    del sound
    assert _players() == before + 1
    assert _pump(kivy_clock, 1.5, lambda: ended)
    assert _players() == before


@pytest.fixture
def silent_server():
    '''A server that accepts connections and never answers.'''
    server = socket.socket()
    server.bind(('127.0.0.1', 0))
    server.listen(4)
    yield 'http://127.0.0.1:%d' % server.getsockname()[1]
    server.close()


class _NotFound(BaseHTTPRequestHandler):

    def do_GET(self):
        self.send_error(404)

    def log_message(self, *args):
        pass


@pytest.fixture
def not_found_server():
    '''An HTTP server that answers 404 to everything.'''
    server = ThreadingHTTPServer(('127.0.0.1', 0), _NotFound)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield 'http://127.0.0.1:%d' % server.server_address[1]
    server.shutdown()
    server.server_close()


def test_schemes(provider):
    assert provider.schemes() == ('http', 'https', 'rtsp', 'rtspt')


def test_url_load_returns_at_once(provider, load, silent_server):
    load()
    start = time.monotonic()
    sound = provider(source=silent_server + '/radio.mp3')
    try:
        assert time.monotonic() - start < 1
        assert sound.state == 'stop'
        assert sound.length == 0
    finally:
        sound.unload()


def test_url_failure_dispatches_on_error(provider, load, not_found_server,
                                        kivy_clock):
    load()
    errors = []
    sound = provider(source=not_found_server + '/missing.mp3')
    sound.bind(on_error=lambda sound, error: errors.append(error))
    assert _pump(kivy_clock, 10, lambda: errors)
    assert 'Not Found' in errors[0]
    assert sound.state == 'stop'
    # A URL that never opened doesn't play; load() tries again.
    sound.play()
    _pump(kivy_clock, 0.3)
    assert sound.state == 'stop'
    assert len(errors) == 1
    sound.load()
    assert _pump(kivy_clock, 10, lambda: len(errors) == 2)
    assert 'Not Found' in errors[1]
    sound.unload()


def test_stream_without_progress_dispatches_on_error(
        provider, load, silent_server, kivy_clock, monkeypatch):
    from kivy.core.audio_output import audio_gstplayer
    load()
    monkeypatch.setattr(audio_gstplayer, '_STALL_TIMEOUT', 1)
    errors = []
    sound = provider(source=silent_server + '/radio.mp3')
    sound.bind(on_error=lambda sound, error: errors.append(error))
    sound.play()
    assert _pump(kivy_clock, 10, lambda: errors)
    assert errors == ['no audio received for 1 s']
    assert sound.state == 'stop'
    sound.unload()
