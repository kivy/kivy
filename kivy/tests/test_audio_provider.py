"""
Tests for the audio provider selection API.

Tests the provider selection capabilities for audio:
- `available_providers()` method on SoundLoader
- `audio_output_provider` parameter for SoundLoader.load()
- KIVY_PROVIDER_STRICT mode behavior
"""

import os
import pytest


class TestAvailableProviders:
    """Tests for SoundLoader.available_providers() method."""

    def test_available_providers_returns_list(self):
        """available_providers() should return a list."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        assert isinstance(providers, list)

    def test_available_providers_not_empty(self):
        """available_providers() should return at least one provider."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        assert len(providers) > 0, "At least one audio provider should be available"

    def test_available_providers_contains_strings(self):
        """available_providers() should return list of strings."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        for provider in providers:
            assert isinstance(provider, str)

    def test_available_providers_lowercase(self):
        """Provider names should be lowercase."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        for provider in providers:
            assert provider == provider.lower(), (
                f"Provider {provider!r} should be lowercase"
            )

    def test_available_providers_matches_classes(self):
        """available_providers() should match registered classes."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()

        # Get provider names from _provider_name attribute
        class_provider_names = []
        for classobj in SoundLoader._classes:
            provider_name = getattr(classobj, '_provider_name', None)
            if provider_name:
                class_provider_names.append(provider_name.lower())

        # All available providers should correspond to registered classes
        for provider in providers:
            assert provider in class_provider_names, (
                f"Provider {provider!r} not in registered class provider names"
            )

    def test_available_providers_no_sound_prefix(self):
        """Provider names should not have 'Sound' prefix."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        for provider in providers:
            assert not provider.startswith("sound"), (
                f"Provider {provider!r} should not start with 'sound'"
            )


class TestProviderExtensionSupport:
    """Tests for provider extension support checking."""

    def test_providers_have_extensions(self):
        """Each loader should report supported extensions."""
        from kivy.core.audio_output import SoundLoader

        for classobj in SoundLoader._classes:
            extensions = classobj.extensions()
            assert isinstance(extensions, (list, tuple)), (
                f"{classobj.__name__} extensions() should return list/tuple"
            )
            # Extensions should be strings without dots
            for ext in extensions:
                assert isinstance(ext, str)
                assert not ext.startswith("."), (
                    f"Extension {ext!r} should not start with dot"
                )


class TestAudioOutputProviderParameter:
    """Tests for audio_output_provider parameter on SoundLoader.load()."""

    @pytest.fixture
    def test_audio_path(self):
        """Path to test audio file."""
        # Use a path that exists for testing - the actual loading may fail
        # if the audio file doesn't exist, but we can test the provider logic
        return os.path.join(os.path.dirname(__file__), "sample1.ogg")

    def test_load_with_explicit_provider(self, test_audio_path):
        """Loading with explicit audio_output_provider should attempt that provider."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        if not providers:
            pytest.skip("No audio providers available")

        # This test just verifies the parameter is accepted
        # The actual load may fail if file doesn't exist
        provider = providers[0]
        # We can't guarantee the file exists, so we just test the API
        sound = SoundLoader.load(test_audio_path, audio_output_provider=provider)
        # Result may be None if file doesn't exist, but no exception should be raised

    def test_provider_case_insensitive(self, test_audio_path):
        """Provider name should be case-insensitive."""
        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        if not providers:
            pytest.skip("No audio providers available")

        provider = providers[0]
        # Test with uppercase - should not raise
        sound = SoundLoader.load(test_audio_path,
                                 audio_output_provider=provider.upper())


class TestInvalidProviderHandling:
    """Tests for invalid provider name handling."""

    @pytest.fixture
    def test_audio_path(self):
        """Path to test audio file."""
        return os.path.join(os.path.dirname(__file__), "sample1.ogg")

    def test_invalid_provider_lenient_mode(self, test_audio_path, monkeypatch):
        """Invalid provider in lenient mode should fallback."""
        # Ensure strict mode is off
        monkeypatch.delenv("KIVY_PROVIDER_STRICT", raising=False)

        from kivy.core.audio_output import SoundLoader

        # Should not raise, but log warning and fallback to default providers
        sound = SoundLoader.load(
            test_audio_path, audio_output_provider="nonexistent_provider_xyz"
        )
        # Result may be None if no provider can handle it, but no exception

    def test_invalid_provider_strict_mode(self, test_audio_path, monkeypatch):
        """Invalid provider in strict mode should raise exception."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        from kivy.core.audio_output import SoundLoader

        # In strict mode, invalid provider should raise an exception
        with pytest.raises(ValueError):
            SoundLoader.load(
                test_audio_path, audio_output_provider="nonexistent_provider_xyz"
            )

    def test_unsupported_format_strict_mode(self, monkeypatch):
        """Provider that doesn't support format should raise in strict mode."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        from kivy.core.audio_output import SoundLoader

        providers = SoundLoader.available_providers()
        if not providers:
            pytest.skip("No audio providers available")

        # Try to load a file with an extension the provider likely doesn't support
        provider = providers[0]
        fake_file = "test.xyz_unsupported_format"

        with pytest.raises(ValueError):
            SoundLoader.load(fake_file, audio_output_provider=provider)


class TestProviderOrder:
    """sdl3 first, then the platform's provider, gstplayer, ffpyplayer."""

    def test_provider_configs_order(self):
        from kivy.core import PROVIDER_CONFIGS

        assert PROVIDER_CONFIGS['audio_output'] == [
            ('sdl3', 'audio_sdl3'),
            ('avplayer', 'audio_avplayer'),
            ('mediafoundation', 'audio_mediafoundation'),
            ('android', 'audio_android'),
            ('gstplayer', 'audio_gstplayer'),
            ('ffpyplayer', 'audio_ffpyplayer'),
        ]

    def test_registration_follows_kivy_options(self, monkeypatch):
        import types
        import kivy
        import kivy.core
        from kivy.core import PROVIDER_CONFIGS

        imported = []

        def fake_import(name, *args, **kwargs):
            imported.append(name.rsplit('.', 1)[-1])

        monkeypatch.setattr(kivy.core, 'importlib',
                            types.SimpleNamespace(__import__=fake_import))
        monkeypatch.delenv('KIVY_DOC', raising=False)
        configs = PROVIDER_CONFIGS['audio_output']
        monkeypatch.setitem(kivy.kivy_options, 'audio_output',
                            tuple(name for name, _ in configs))

        kivy.core.core_register_libs('audio_output', list(reversed(configs)))

        assert imported == [module for _, module in configs]


class TestSDL3DecoderExtensions:

    @pytest.fixture
    def sdl3(self):
        return pytest.importorskip('kivy.core.audio_output.audio_sdl3')

    def test_every_decoder_is_mapped(self, sdl3):
        names = ['WAV', 'VORBIS', 'STBVORBIS', 'OPUS', 'FLAC', 'DRFLAC',
                 'MPG123', 'DRMP3', 'AIFF', 'AU', 'VOC', 'WAVPACK', 'XMP',
                 'GME']
        assert set(sdl3.DECODER_EXTENSIONS) == set(names)
        for name in names:
            assert sdl3.decoder_extensions([name], 3002004), name

    def test_midi_and_generators_are_not_mapped(self, sdl3):
        names = ['TIMIDITY', 'FLUIDSYNTH', 'SINEWAVE', 'RAW']
        assert sdl3.decoder_extensions(names, 3002004) == []
        assert not set(names) & set(sdl3.DECODER_EXTENSIONS)
        for ext in ('mid', 'midi'):
            assert not any(ext in exts
                           for exts in sdl3.DECODER_EXTENSIONS.values())

    def test_aiff_needs_mixer_3_2_2(self, sdl3):
        assert sdl3.decoder_extensions(['AIFF'], 3002000) == []
        assert sdl3.decoder_extensions(['AIFF'], 3002001) == []
        assert sdl3.decoder_extensions(['AIFF'], 3002002) == ['aif', 'aiff']

    def test_apple_build(self, sdl3):
        names = ['WAV', 'STBVORBIS', 'DRFLAC', 'DRMP3', 'SINEWAVE', 'RAW']
        assert sdl3.decoder_extensions(names, 3002004) == [
            'flac', 'mp3', 'oga', 'ogg', 'wav']


def _fake_provider(name, extensions=("mp3", "ogg"), schemes=None):
    """A provider that records construction instead of loading audio."""
    if schemes is None:
        schemes = ("content",) if name == "android" else ()

    class _FakeProvider:
        _provider_name = name
        calls = []

        def __init__(self, **kwargs):
            self.source = kwargs.get("source")
            self.calls.append(self.source)

        @classmethod
        def extensions(cls):
            return extensions

        @classmethod
        def schemes(cls):
            return schemes

    _FakeProvider.__name__ = "FakeProvider_" + name
    return _FakeProvider


class TestContentUriRouting:
    """A content:// source must reach the android provider by scheme."""

    @pytest.fixture
    def registry(self, monkeypatch):
        from kivy.core.audio_output import SoundLoader

        sdl3 = _fake_provider("sdl3")
        android = _fake_provider("android")
        saved_classes = list(SoundLoader._classes)
        saved_by_name = dict(SoundLoader._loaders_by_name)
        # `android` registers last (PROVIDER_CONFIGS order), which is exactly
        # the ordering a loosened extension check would get wrong.
        SoundLoader._classes = [sdl3, android]
        SoundLoader._loaders_by_name = {"sdl3": sdl3, "android": android}
        monkeypatch.delenv("KIVY_PROVIDER_STRICT", raising=False)
        try:
            yield sdl3, android
        finally:
            SoundLoader._classes = saved_classes
            SoundLoader._loaders_by_name = saved_by_name

    def test_mediastore_uri_goes_to_android(self, registry):
        from kivy.core.audio_output import SoundLoader

        sdl3, android = registry
        uri = "content://media/external/audio/media/42"

        sound = SoundLoader.load(uri)

        assert android.calls == [uri]
        assert sdl3.calls == []
        assert sound.source == uri

    def test_dotted_content_uri_does_not_go_to_sdl3(self, registry):
        from kivy.core.audio_output import SoundLoader

        sdl3, android = registry
        uri = ("content://com.android.providers.downloads.documents/"
               "document/msf%3A42.mp3")

        SoundLoader.load(uri)

        assert android.calls == [uri]
        assert sdl3.calls == []

    def test_plain_path_still_prefers_the_first_match(self, registry):
        from kivy.core.audio_output import SoundLoader

        sdl3, android = registry

        SoundLoader.load("/music/song.mp3")

        assert sdl3.calls == ["/music/song.mp3"]
        assert android.calls == []

    def test_explicit_sdl3_on_a_content_uri_falls_back_to_android(
            self, registry):
        from kivy.core.audio_output import SoundLoader

        sdl3, android = registry
        uri = "content://media/external/audio/media/42"

        SoundLoader.load(uri, audio_output_provider="sdl3")

        assert android.calls == [uri]
        assert sdl3.calls == []

    def test_strict_mode_rejects_sdl3_for_a_content_uri(
            self, registry, monkeypatch):
        from kivy.core.audio_output import SoundLoader

        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        with pytest.raises(ValueError, match="'content://'"):
            SoundLoader.load(
                "content://com.android.providers.downloads.documents/"
                "document/msf%3A42.mp3",
                audio_output_provider="sdl3")

    def test_resource_find_is_skipped_for_content_uris(
            self, registry, monkeypatch):
        import kivy.core.audio_output as audio_output

        def _unexpected(*_args, **_kwargs):
            pytest.fail("resource_find() should not be called for content://")

        monkeypatch.setattr(audio_output, "resource_find", _unexpected)
        audio_output.SoundLoader.load(
            "content://media/external/audio/media/42")

    def test_no_android_provider_still_returns_none(self, monkeypatch):
        from kivy.core.audio_output import SoundLoader

        sdl3 = _fake_provider("sdl3")
        saved_classes = list(SoundLoader._classes)
        saved_by_name = dict(SoundLoader._loaders_by_name)
        SoundLoader._classes = [sdl3]
        SoundLoader._loaders_by_name = {"sdl3": sdl3}
        monkeypatch.delenv("KIVY_PROVIDER_STRICT", raising=False)
        try:
            assert SoundLoader.load(
                "content://media/external/audio/media/42") is None
            assert sdl3.calls == []
        finally:
            SoundLoader._classes = saved_classes
            SoundLoader._loaders_by_name = saved_by_name


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

