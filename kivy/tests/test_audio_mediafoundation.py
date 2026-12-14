'''
Media Foundation audio provider tests
=====================================

The provider is compiled only on Windows (when
``c_options['use_mediafoundation']`` is True in ``setup.py``). The
registration tests run everywhere; the others skip elsewhere and on Windows
builds without it. None of them needs an audio output device.
'''

import importlib.util
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

_AUDIO_INIT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'core', 'audio_output', '__init__.py')


def _providers_for(monkeypatch, platform):
    '''Runs a copy of ``kivy/core/audio_output/__init__.py`` as if on
    ``platform`` and returns the providers it asks to register.
    '''
    import kivy.core
    import kivy.utils
    requested = []

    def record(category, libs, base='kivy.core'):
        requested.extend(name for name, _ in libs)
        return []

    monkeypatch.setattr(kivy.utils, 'platform', platform)
    monkeypatch.setattr(kivy.core, 'core_register_libs', record)
    spec = importlib.util.spec_from_file_location(
        '_audio_output_copy', _AUDIO_INIT)
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    return requested


class TestRegistration:

    def test_provider_configs_order(self):
        from kivy.core import PROVIDER_CONFIGS
        configs = PROVIDER_CONFIGS['audio_output']
        assert ('mediafoundation', 'audio_mediafoundation') in configs
        names = [name for name, _ in configs]
        i = names.index('mediafoundation')
        assert names[i - 1:i + 2] == ['avplayer', 'mediafoundation', 'android']

    def test_imported_on_windows(self, monkeypatch):
        assert 'mediafoundation' in _providers_for(monkeypatch, 'win')

    @pytest.mark.parametrize('platform', [
        'linux', 'macosx', 'android', 'ios'])
    def test_not_imported_elsewhere(self, monkeypatch, platform):
        assert 'mediafoundation' not in _providers_for(
            monkeypatch, platform)


@pytest.fixture
def provider():
    if sys.platform != 'win32':
        pytest.skip('Media Foundation audio provider is Windows only')
    if importlib.util.find_spec(
            'kivy.core.audio_output.audio_mediafoundation') is None:
        pytest.skip('audio_mediafoundation not built in this environment')
    # Built but not importable (for example, a name missing from
    # kivy.core.audio_output) is a failure, not a skip.
    from kivy.core.audio_output import audio_mediafoundation
    return audio_mediafoundation.SoundMediaFoundation


def test_extensions(provider):
    assert provider.extensions() == (
        'm4a', 'mp4', 'aac', 'adts', 'wma', '3gp', '3g2', 'mp3', 'wav',
        'flac')


def test_missing_file_raises(provider, tmp_path):
    from kivy.core.audio_output import SoundLoadError
    with pytest.raises(SoundLoadError, match='file not found'):
        provider(source=str(tmp_path / 'missing.m4a'))


def test_file_that_is_not_audio_raises(provider, tmp_path):
    from kivy.core.audio_output import SoundLoadError
    path = tmp_path / 'notaudio.m4a'
    path.write_bytes(b'This is not audio data.\n' * 64)
    with pytest.raises(SoundLoadError):
        provider(source=str(path))


@pytest.fixture
def silent_server():
    '''A server that accepts connections and never answers.

    It listens on 127.0.0.2, not 127.0.0.1. Media Foundation allows 2 HTTP
    connections per host, and unload() doesn't cancel a connection still
    waiting for an answer. Two of those left on 127.0.0.1 would make
    not_found_server's 404 wait until they fail.
    '''
    server = socket.socket()
    server.bind(('127.0.0.2', 0))
    server.listen(4)
    yield 'http://127.0.0.2:%d' % server.getsockname()[1]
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
    assert provider.schemes() == ('http', 'https')


def test_url_load_returns_at_once(provider, silent_server):
    start = time.monotonic()
    sound = provider(source=silent_server + '/radio.mp3')
    try:
        assert time.monotonic() - start < 1
        assert sound.state == 'stop'
        assert sound.length == 0
    finally:
        sound.unload()


def test_soundloader_gives_http_to_mediafoundation(provider, silent_server):
    from kivy.core.audio_output import SoundLoader
    if provider not in SoundLoader._classes:
        pytest.skip('mediafoundation is not a selected provider')
    sound = SoundLoader.load(silent_server + '/radio.mp3')
    try:
        assert isinstance(sound, provider)
    finally:
        sound.unload()


def test_url_failure_dispatches_on_error(provider, not_found_server):
    from kivy.clock import Clock
    errors = []
    sound = provider(source=not_found_server + '/missing.mp3')
    sound.bind(on_error=lambda sound, error: errors.append(error))
    end = time.monotonic() + 10
    while not errors and time.monotonic() < end:
        Clock.tick()
        time.sleep(0.02)
    if errors and 'no audio output device' in errors[0]:
        sound.unload()
        pytest.skip('no audio output device')
    # A URL that never opened doesn't play; load() tries again.
    sound.play()
    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        Clock.tick()
        time.sleep(0.02)
    sound.unload()
    assert len(errors) == 1
    assert 'not found on the server' in errors[0]
    assert sound.state == 'stop'


def test_stream_without_progress_dispatches_on_error(
        provider, silent_server, monkeypatch):
    from kivy.clock import Clock
    from kivy.core.audio_output import audio_mediafoundation
    monkeypatch.setattr(audio_mediafoundation, '_STALL_TIMEOUT', 1)
    errors = []
    sound = provider(source=silent_server + '/radio.mp3')
    sound.bind(on_error=lambda sound, error: errors.append(error))
    sound.play()
    end = time.monotonic() + 10
    while not errors and time.monotonic() < end:
        Clock.tick()
        time.sleep(0.02)
    sound.unload()
    assert errors == ['no audio received for 1 s']
    assert sound.state == 'stop'


def test_hls_error_suggests_gstplayer(provider):
    from kivy.core.audio_output.audio_mediafoundation import _explain
    assert "audio_output_provider='gstplayer'" in _explain(
        'error', 'https://example.com/live/index.m3u8?token=1')
    assert _explain('error', 'https://example.com/a.mp3') == 'error'
    assert _explain('error', 'C:\\music\\index.m3u8') == 'error'
