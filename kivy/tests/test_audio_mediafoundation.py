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
import sys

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
