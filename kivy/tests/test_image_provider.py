"""
Tests for the image provider selection API.

Tests the new provider selection capabilities added in Kivy 3.0.0:
- `available_providers()` method
- `image_provider` parameter for CoreImage and Image.load()
- `@image_provider:providername(path)` URI scheme
- KIVY_PROVIDER_STRICT mode behavior
- Provider validation and error handling
"""

import gc
import os
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic
from unittest.mock import Mock

import pytest

from kivy.tests.common import requires_graphics


# Fixture to ensure Window is initialized for tests that need textures
@pytest.fixture(scope="module")
def kivy_window():
    """Initialize Kivy Window for tests that need OpenGL context."""
    from kivy.core.window import Window

    yield Window


class TestAvailableProviders:
    """Tests for CoreImage.available_providers() method."""

    def test_available_providers_returns_list(self):
        """available_providers() should return a list."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        assert isinstance(providers, list)

    def test_available_providers_not_empty(self):
        """available_providers() should return at least one provider."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        assert len(providers) > 0, "At least one image provider should be available"

    def test_available_providers_contains_strings(self):
        """available_providers() should return list of strings."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        for provider in providers:
            assert isinstance(provider, str)

    def test_available_providers_lowercase(self):
        """Provider names should be lowercase."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        for provider in providers:
            assert provider == provider.lower(), (
                f"Provider {provider!r} should be lowercase"
            )

    def test_available_providers_matches_loaders(self):
        """available_providers() should match registered loaders."""
        from kivy.core.image import ImageLoader, Image as CoreImage

        providers = CoreImage.available_providers()

        # Get provider names from _provider_name attribute
        loader_provider_names = []
        for loader in ImageLoader.loaders:
            provider_name = getattr(loader, '_provider_name', None)
            if provider_name:
                loader_provider_names.append(provider_name.lower())

        # All available providers should correspond to registered loaders
        for provider in providers:
            assert provider in loader_provider_names, (
                f"Provider {provider!r} not in registered loader provider names"
            )


class TestImageProviderParameter:
    """Tests for image_provider parameter on CoreImage."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_load_with_default_provider(self, test_image_path, kivy_window):
        """Loading without image_provider should use default provider."""
        from kivy.core.image import Image as CoreImage

        img = CoreImage(test_image_path)
        assert img is not None
        assert img.texture is not None

    def test_load_with_explicit_provider(self, test_image_path, kivy_window):
        """Loading with explicit image_provider should work."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        img = CoreImage(test_image_path, image_provider=provider)
        assert img is not None
        assert img.texture is not None

    def test_load_static_method_with_provider(self, test_image_path, kivy_window):
        """Image.load() with image_provider parameter should work."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        img = CoreImage.load(test_image_path, image_provider=provider)
        assert img is not None

    def test_provider_case_insensitive(self, test_image_path, kivy_window):
        """Provider name should be case-insensitive."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        # Test with uppercase
        img = CoreImage(test_image_path, image_provider=provider.upper())
        assert img is not None
        assert img.texture is not None

    def test_all_available_providers_can_load(self, test_image_path, kivy_window):
        """Each available provider should be able to load the test image."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        for provider in providers:
            img = CoreImage(test_image_path, image_provider=provider)
            assert img is not None, f"Provider {provider!r} failed to create image"
            # Note: Some providers might not support PNG, so texture could be None
            # but the image object should still be created


class TestImageProviderURIScheme:
    """Tests for @image_provider:providername(path) URI scheme."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_uri_scheme_basic(self, test_image_path, kivy_window):
        """Basic @image_provider: URI scheme should work."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        uri = f"@image_provider:{provider}({test_image_path})"
        img = CoreImage(uri)
        assert img is not None
        assert img.texture is not None

    def test_uri_scheme_regex_pattern(self):
        """Test that URI scheme regex matches expected patterns."""
        from kivy.core.image import _provider_uri_re

        # Should match — (provider, params_block, path)
        valid_uris = [
            ("@image_provider:pil(image.png)", "pil", None, "image.png"),
            (
                "@image_provider:sdl3(/path/to/image.jpg)",
                "sdl3",
                None,
                "/path/to/image.jpg",
            ),
            (
                "@image_provider:imageio(../images/icon.png)",
                "imageio",
                None,
                "../images/icon.png",
            ),
            ("@image_provider:PIL(image.png)", "PIL", None, "image.png"),
        ]

        for uri, expected_provider, expected_params, expected_path in valid_uris:
            match = _provider_uri_re.match(uri)
            assert match is not None, f"URI {uri!r} should match"
            assert match.group(1) == expected_provider
            # group(2) is the optional params block; group(3) is the path
            assert match.group(2) == expected_params
            assert match.group(3) == expected_path

    def test_uri_scheme_regex_with_params_block(self):
        """URI regex must capture the optional [params] block in group(2)."""
        from kivy.core.image import _provider_uri_re

        cases = [
            # Single param
            (
                "@image_provider:thorvg_svg[size=256](icon.svg)",
                "thorvg_svg",
                "size=256",
                "icon.svg",
            ),
            # Multiple params
            (
                "@image_provider:thorvg_svg[size=512,mode=fit](a.svg)",
                "thorvg_svg",
                "size=512,mode=fit",
                "a.svg",
            ),
            # Params with absolute path
            (
                "@image_provider:thorvg_svg[size=128](/abs/path/icon.svg)",
                "thorvg_svg",
                "size=128",
                "/abs/path/icon.svg",
            ),
        ]

        for uri, expected_provider, expected_params, expected_path in cases:
            match = _provider_uri_re.match(uri)
            assert match is not None, f"URI {uri!r} should match"
            assert match.group(1) == expected_provider, (
                f"URI {uri!r}: expected provider {expected_provider!r}, "
                f"got {match.group(1)!r}"
            )
            assert match.group(2) == expected_params, (
                f"URI {uri!r}: expected params {expected_params!r}, "
                f"got {match.group(2)!r}"
            )
            assert match.group(3) == expected_path, (
                f"URI {uri!r}: expected path {expected_path!r}, "
                f"got {match.group(3)!r}"
            )

    def test_uri_scheme_invalid_patterns_dont_match(self):
        """Test that invalid URI patterns don't match."""
        from kivy.core.image import _provider_uri_re

        # Should NOT match
        invalid_uris = [
            "image.png",  # No URI scheme
            "@provider:pil(image.png)",  # Wrong prefix
            "@image_provider:(image.png)",  # Missing provider name
            "@image_provider:pil",  # Missing path
            "@image_provider:pil()",  # Empty path
        ]

        for uri in invalid_uris:
            match = _provider_uri_re.match(uri)
            # Empty path case might match regex but should be handled elsewhere
            if uri != "@image_provider:pil()":
                assert match is None, f"URI {uri!r} should NOT match"

    def test_uri_with_spaces_in_path(self, test_image_path):
        """URI scheme should handle paths with spaces."""
        from kivy.core.image import _provider_uri_re

        uri = "@image_provider:pil(my images/photo.jpg)"
        match = _provider_uri_re.match(uri)
        assert match is not None
        # group(2) is the optional params block; group(3) is the path
        assert match.group(2) is None
        assert match.group(3) == "my images/photo.jpg"


class TestParseUriParams:
    """Pure unit tests for the URI parameter parser (_parse_uri_params)."""

    @pytest.fixture(autouse=True)
    def import_helper(self):
        from kivy.core.image import _parse_uri_params
        self.fn = _parse_uri_params

    def test_none_returns_empty(self):
        assert self.fn(None) == {}

    def test_empty_string_returns_empty(self):
        assert self.fn('') == {}

    def test_single_int_param(self):
        assert self.fn('size=512') == {'size': 512}

    def test_multiple_params(self):
        result = self.fn('size=256,quality=high')
        assert result['size'] == 256
        assert result['quality'] == 'high'

    def test_int_conversion(self):
        result = self.fn('size=128')
        assert isinstance(result['size'], int)

    def test_non_int_stays_string(self):
        result = self.fn('mode=contain')
        assert result['mode'] == 'contain'

    def test_whitespace_around_tokens_ignored(self):
        result = self.fn(' size = 512 ')
        assert result['size'] == 512

    def test_token_without_equals_ignored(self):
        result = self.fn('badtoken,size=64')
        assert 'badtoken' not in result
        assert result['size'] == 64


class TestInvalidProviderHandling:
    """Tests for invalid provider name handling."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_invalid_provider_lenient_mode(
        self, test_image_path, kivy_window, monkeypatch
    ):
        """Invalid provider in lenient mode should fallback."""
        # Ensure strict mode is off
        monkeypatch.delenv("KIVY_PROVIDER_STRICT", raising=False)

        from kivy.core.image import ImageLoader

        # Use ImageLoader.load() directly to bypass Image class caching
        # Should not raise, but log warning and fallback to default providers
        img = ImageLoader.load(
            test_image_path, image_provider="nonexistent_provider_xyz"
        )
        # In lenient mode, it should fallback to default providers and succeed
        assert img is not None

    def test_invalid_provider_strict_mode(
        self, test_image_path, kivy_window, monkeypatch
    ):
        """Invalid provider in strict mode should raise exception."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        from kivy.core.image import ImageLoader

        # Use ImageLoader.load() directly to bypass Image class caching
        # In strict mode, invalid provider should raise an exception
        with pytest.raises(ValueError):
            ImageLoader.load(test_image_path, image_provider="nonexistent_provider_xyz")


class TestProviderPriority:
    """Tests for provider priority and selection order."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_instance_provider_overrides_default(self, test_image_path, kivy_window):
        """Instance image_provider should override default selection."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if len(providers) < 2:
            pytest.skip("Need at least 2 providers to test override")

        # Load with second provider (not default)
        second_provider = providers[1]
        img = CoreImage(test_image_path, image_provider=second_provider)
        assert img is not None
        assert img.texture is not None


class TestProviderExtensionSupport:
    """Tests for provider extension support checking."""

    def test_providers_have_extensions(self):
        """Each loader should report supported extensions."""
        from kivy.core.image import ImageLoader

        for loader in ImageLoader.loaders:
            extensions = loader.extensions()
            assert isinstance(extensions, (list, tuple)), (
                f"{loader.__name__} extensions() should return list/tuple"
            )
            # Extensions should be strings without dots
            for ext in extensions:
                assert isinstance(ext, str)
                assert not ext.startswith("."), (
                    f"Extension {ext!r} should not start with dot"
                )


class TestCoreImageProviderProperty:
    """Tests for provider-related properties on CoreImage instances."""

    @pytest.mark.parametrize("animated", [True, False])
    def test_anim_available_before_texture(self, tmp_path, animated):
        from kivy.core.image import Image as CoreImage

        PILImage = pytest.importorskip("PIL.Image")
        if "pil" not in CoreImage.available_providers():
            pytest.skip("The PIL image provider is not enabled")
        path = tmp_path / "frames.gif"
        first = PILImage.new("RGB", (4, 4), "red")
        extra = [PILImage.new("RGB", (4, 4), "blue")] if animated else []
        first.save(path, save_all=True, append_images=extra)

        img = CoreImage.load(path, image_provider="pil")
        assert img.anim_available is animated
        assert img.image._textures is None
        assert img._anim_ev is None

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_image_stores_provider(self, test_image_path, kivy_window):
        """CoreImage should store the image_provider parameter."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        img = CoreImage(test_image_path, image_provider=provider)

        # Check internal _image_provider attribute
        assert hasattr(img, "_image_provider")
        assert img._image_provider == provider


class TestWidgetImageProvider:
    """Tests for image_provider on Image widget."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_image_widget_provider_property(self, test_image_path, kivy_window):
        """Image widget should have image_provider property."""
        from kivy.uix.image import Image
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]

        # Create widget with provider
        img_widget = Image(source=test_image_path, image_provider=provider)
        assert img_widget.image_provider == provider

    def test_image_widget_default_provider_none(self, test_image_path, kivy_window):
        """Image widget image_provider should default to None."""
        from kivy.uix.image import Image

        img_widget = Image(source=test_image_path)
        assert img_widget.image_provider is None

    def test_image_widget_change_provider(self, test_image_path, kivy_window):
        """Changing image_provider should trigger reload."""
        from kivy.uix.image import Image
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if len(providers) < 2:
            pytest.skip("Need at least 2 providers")

        img_widget = Image(source=test_image_path, image_provider=providers[0])

        # Change provider
        img_widget.image_provider = providers[1]
        assert img_widget.image_provider == providers[1]


class TestAsyncImageProvider:
    """Tests for image_provider on AsyncImage widget."""

    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return os.path.join(os.path.dirname(__file__), "test_button.png")

    def test_async_image_has_provider_property(self, test_image_path, kivy_window):
        """AsyncImage should have image_provider property."""
        from kivy.uix.image import AsyncImage
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]

        # Create AsyncImage with provider
        img_widget = AsyncImage(source=test_image_path, image_provider=provider)
        assert img_widget.image_provider == provider

    @pytest.mark.parametrize("names", [
        ("source", "image_provider"), ("image_provider", "source")
    ])
    def test_async_image_provider_order_in_constructor(
        self, test_image_path, kivy_window, monkeypatch, names
    ):
        """The first request should use the provider in either order."""
        from kivy.uix import image

        loader = Mock()
        loader.image.return_value.texture = None
        monkeypatch.setattr(image, "Loader", loader)
        values = {"source": test_image_path, "image_provider": "pil"}
        image.AsyncImage(**{name: values[name] for name in names})

        loader.image.assert_called_once()
        assert loader.image.call_args.kwargs["image_provider"] == "pil"

    def test_async_image_provider_after_source_in_kv(
        self, test_image_path, kivy_window
    ):
        """A provider set after the source should load the image again."""
        from kivy.clock import Clock
        from kivy.core.image import Image as CoreImage
        from kivy.lang import Builder
        from kivy.loader import Loader

        if "pil" not in CoreImage.available_providers():
            pytest.skip("PIL image provider not available")

        img_widget = Builder.load_string(
            f"AsyncImage:\n"
            f"    source: {test_image_path!r}\n"
            f"    image_provider: 'pil'\n"
        )
        loaded = []
        img_widget.bind(on_load=lambda widget: loaded.append(
            type(widget._coreimage.image).__name__
        ))
        end = monotonic() + 5
        while Loader._client and monotonic() < end:
            Clock.tick()

        assert loaded == ["ImageLoaderPIL"]

    def test_async_image_on_load_when_cached_image_replaces_request(
        self, test_image_path, kivy_window
    ):
        """on_load should fire once if a cached image replaces a request."""
        from kivy.clock import Clock
        from kivy.core.image import Image as CoreImage
        from kivy.lang import Builder
        from kivy.loader import Loader
        from kivy.uix.image import AsyncImage

        if "pil" not in CoreImage.available_providers():
            pytest.skip("PIL image provider not available")

        def count_loads(*widgets):
            loads = [0] * len(widgets)

            def on_load(index, *args):
                loads[index] += 1

            for index, widget in enumerate(widgets):
                widget.bind(on_load=partial(on_load, index))
            end = monotonic() + 5
            while Loader._client and monotonic() < end:
                Clock.tick()
            Clock.tick()
            Clock.tick()
            return loads

        def async_image(**kwargs):
            return AsyncImage(source=test_image_path, **kwargs)

        # Keep a reference to the widget, so that the image stays cached.
        cached = async_image(image_provider="pil")
        count_loads(cached)
        # The default provider must have to load the image again.
        Loader.remove_from_cache(test_image_path)

        in_kv = Builder.load_string(
            f"AsyncImage:\n"
            f"    source: {test_image_path!r}\n"
            f"    image_provider: 'pil'\n"
        )
        cleared = async_image()
        cleared.image_provider = "pil"
        cleared.source = ""
        from_cache = async_image(image_provider="pil")

        assert count_loads(in_kv, cleared, from_cache) == [1, 0, 0]
        assert in_kv.texture is not None


class TestZipImageProvider:
    """Tests for image_provider with zip file images."""

    @pytest.fixture
    def test_zip_path(self, tmp_path):
        """Create a temporary zip file with a test image."""
        # Get the test image
        test_image = Path(__file__).parent / "test_button.png"

        # Create a zip file containing the image
        zip_path = tmp_path / "test_images.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(test_image, "test_button.png")

        return str(zip_path)

    def test_zip_with_default_provider(self, test_zip_path, kivy_window):
        """Loading from zip without provider should work."""
        from kivy.core.image import Image as CoreImage

        img = CoreImage(test_zip_path, nocache=True)
        assert img is not None
        assert img.texture is not None

    def test_zip_with_explicit_provider(self, test_zip_path, kivy_window):
        """Loading from zip with explicit provider should work."""
        from kivy.core.image import Image as CoreImage

        providers = CoreImage.available_providers()
        if not providers:
            pytest.skip("No image providers available")

        provider = providers[0]
        img = CoreImage(test_zip_path, image_provider=provider, nocache=True)
        assert img is not None
        assert img.texture is not None

    def test_zip_with_invalid_provider_strict_mode(
        self, test_zip_path, kivy_window, monkeypatch
    ):
        """Invalid provider with zip in strict mode should raise."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        from kivy.core.image import ImageLoader

        with pytest.raises(ValueError):
            ImageLoader.load(
                test_zip_path, image_provider="nonexistent_provider_xyz"
            )

    def test_zip_with_invalid_provider_lenient_mode(
        self, test_zip_path, kivy_window, monkeypatch
    ):
        """Invalid provider with zip in lenient mode should fallback."""
        monkeypatch.delenv("KIVY_PROVIDER_STRICT", raising=False)

        from kivy.core.image import ImageLoader

        img = ImageLoader.load(
            test_zip_path, image_provider="nonexistent_provider_xyz"
        )
        assert img is not None


class TestZipLazyLoading:
    """Tests for lazy frame decoding and uploading in zip image sequences."""

    @pytest.fixture
    def multi_frame_zip_path(self, tmp_path):
        """Create a temporary zip sequence with 3 frames."""
        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "sequence.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("subdir/", "")
            zf.writestr("._frame_0.png", "appledouble")
            zf.writestr("README.txt", "ignore me")
            zf.write(test_image, "frame_0.png")
            zf.write(test_image, "frame_1.png")
            zf.write(test_image, "frame_2.png")
        return str(zip_path)

    def test_anim_reset_starts_before_texture(
        self, multi_frame_zip_path, kivy_window
    ):
        from kivy.core.image import Image as CoreImage

        img = CoreImage(multi_frame_zip_path, nocache=True)
        on_texture = Mock()
        img.bind(on_texture=on_texture)
        try:
            img.anim_reset(True)
            assert img._anim_ev is not None
            on_texture.assert_called_once_with(img)
            assert img.texture is img.image.textures[0]
            on_texture.assert_called_once()
        finally:
            img.anim_reset(False)

    def test_anim_reset_stops_before_texture(
        self, multi_frame_zip_path, kivy_window
    ):
        from kivy.core.image import Image as CoreImage

        img = CoreImage(multi_frame_zip_path, nocache=True)
        on_texture = Mock()
        img.bind(on_texture=on_texture)
        try:
            img.anim_reset(False)
            assert img._texture is None
            assert img.texture is img.image.textures[0]
            assert img._anim_ev is None
            on_texture.assert_not_called()
            img.anim_reset(True)
            assert img._anim_ev is not None
            on_texture.assert_called_once_with(img)
        finally:
            img.anim_reset(False)

    def test_zip_sequence_lazy_decode_and_upload(
        self, multi_frame_zip_path, kivy_window, monkeypatch
    ):
        """Only frame 0 is decoded on load; later frames decode lazily."""
        from kivy.core.image import Image as CoreImage, ImageLoader

        decoded = []
        orig_load_single = ImageLoader._load_single

        def spy_load_single(filename, *args, **kwargs):
            decoded.append(filename)
            return orig_load_single(filename, *args, **kwargs)

        monkeypatch.setattr(
            ImageLoader, "_load_single", staticmethod(spy_load_single)
        )

        img = CoreImage(multi_frame_zip_path, anim_delay=-1, nocache=True)
        assert img.width > 0
        assert img.height > 0
        assert img.anim_available
        assert len(img.image.textures) == 3
        assert "frame_0.png" in decoded
        assert "frame_1.png" not in decoded
        assert "frame_2.png" not in decoded

        # Frame 0 texture is already available without decoding frames 1 or 2
        t0 = img.texture
        assert t0 is not None
        assert "frame_1.png" not in decoded
        assert "frame_2.png" not in decoded

        # Accessing frame 2 decodes only frame 2, and caches it
        t2 = img.image.textures[2]
        assert t2 is not None
        assert decoded.count("frame_2.png") == 1
        assert "frame_1.png" not in decoded
        assert img.image.textures[2] is t2
        assert decoded.count("frame_2.png") == 1

        # Accessing frame 1 decodes frame 1 and closes the zip
        t1 = img.image.textures[1]
        assert t1 is not None
        assert decoded.count("frame_1.png") == 1
        assert img.image.textures._zip is None

    def test_zip_sequence_uses_texture_cache(
        self, multi_frame_zip_path, kivy_window, monkeypatch
    ):
        """Cached zip frame textures should be reused without re-decoding."""
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage, ImageLoader

        img1 = CoreImage(multi_frame_zip_path)
        t1 = img1.image.textures[1]
        assert t1 is not None
        uid1 = f"{multi_frame_zip_path}|0|1"
        assert Cache.get("kv.texture", uid1) is t1

        decoded = []
        orig_load_single = ImageLoader._load_single

        def spy_load_single(filename, *args, **kwargs):
            decoded.append(filename)
            return orig_load_single(filename, *args, **kwargs)

        monkeypatch.setattr(
            ImageLoader, "_load_single", staticmethod(spy_load_single)
        )

        img2 = ImageLoader.load(multi_frame_zip_path)
        assert img2.textures[1] is t1
        assert "frame_1.png" not in decoded

    def test_zip_sequence_corrupt_frame_holds_previous(
        self, tmp_path, kivy_window, monkeypatch
    ):
        """Corrupt frame holds nearest earlier texture and logs once."""
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage
        from kivy.logger import Logger

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "corrupt_seq.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(test_image, "frame_0.png")
            zf.writestr("frame_1.png", b"not a valid png")
            zf.write(test_image, "frame_2.png")

        warnings = []
        orig_warning = Logger.warning
        monkeypatch.setattr(
            Logger,
            "warning",
            lambda msg, *a, **kw: (
                warnings.append(msg),
                orig_warning(msg, *a, **kw),
            ),
        )

        img = CoreImage(str(zip_path), anim_delay=-1, keep_data=False)
        t0 = img.image.textures[0]
        t1 = img.image.textures[1]
        t2 = img.image.textures[2]

        assert t1 is t0
        assert t2 is not None
        assert img.image.textures._zip is None
        assert Cache.get("kv.texture", f"{zip_path}|0|1") is None

        # Second pass should not retry or emit another warning
        zip_warns = [
            w for w in warnings if "Unable to load image<frame_1.png>" in w
        ]
        assert len(zip_warns) == 1
        warn_count = sum("frame_1.png" in w for w in warnings)
        assert warn_count >= 1
        assert img.image.textures[1] is t0
        assert sum("frame_1.png" in w for w in warnings) == warn_count

    def test_zip_sequence_remove_from_cache_out_of_order(
        self, multi_frame_zip_path, kivy_window
    ):
        """remove_from_cache() clears out-of-order cached frames."""
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage

        img = CoreImage(
            multi_frame_zip_path, anim_delay=-1, keep_data=False
        )
        t2 = img.image.textures[2]
        assert t2 is not None
        uid2 = f"{multi_frame_zip_path}|0|2"
        assert Cache.get("kv.texture", uid2) is t2

        img.remove_from_cache()
        assert Cache.get("kv.texture", uid2) is None

    def test_zip_sequence_texture_reload(
        self, multi_frame_zip_path, kivy_window
    ):
        """Texture reload on GL context loss works for lazy zip frames > 0."""
        from kivy.utils import platform

        if platform == "macosx":
            pytest.skip(
                "get_context().reload() fails on macOS CI with "
                "Shader: <fragment> failed to compile (gl:0), leaving t0.id == 0"
            )

        from kivy.core.image import Image as CoreImage
        from kivy.graphics.context import get_context

        img = CoreImage(
            multi_frame_zip_path, anim_delay=-1, nocache=True, keep_data=False
        )
        t0 = img.image.textures[0]
        t2 = img.image.textures[2]
        assert t0 is not None
        assert t2 is not None

        get_context().reload()
        # _id is GLuint: failed Texture.reload() leaves _id at -1 (0xFFFFFFFF)
        assert t0.id not in (0, 0xFFFFFFFF)
        assert t2.id not in (0, 0xFFFFFFFF)

    def test_zip_sequence_eager_mode(
        self, multi_frame_zip_path, kivy_window, monkeypatch
    ):
        """_lazy=False decodes all frames upfront (used by Loader)."""
        from kivy.core.image import ImageLoader

        decoded = []
        orig_load_single = ImageLoader._load_single

        def spy_load_single(filename, *args, **kwargs):
            decoded.append(filename)
            return orig_load_single(filename, *args, **kwargs)

        monkeypatch.setattr(
            ImageLoader, "_load_single", staticmethod(spy_load_single)
        )

        img = ImageLoader.load(
            multi_frame_zip_path, nocache=True, _lazy=False
        )
        assert isinstance(img.textures, list)
        assert len(img.textures) == 3
        assert "frame_0.png" in decoded
        assert "frame_1.png" in decoded
        assert "frame_2.png" in decoded

    def test_zip_sequence_finder_metadata_ignored(
        self, tmp_path, kivy_window
    ):
        """Finder __MACOSX/ and dotfile entries are excluded from frame count."""
        from kivy.core.image import Image as CoreImage

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "finder.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr(".DS_Store", b"finder")
            zf.writestr("._frame_0.png", b"appledouble")
            zf.writestr("__MACOSX/", "")
            zf.writestr("__MACOSX/._frame_1.png", b"appledouble")
            zf.write(test_image, "frame_0.png")
            zf.write(test_image, "frame_1.png")
            zf.write(test_image, "frame_2.png")

        img = CoreImage(str(zip_path), anim_delay=-1, nocache=True)
        assert len(img.image.textures) == 3

    def test_zip_sequence_strict_mode_unsupported_later_frame(
        self, tmp_path, kivy_window, monkeypatch
    ):
        """Strict mode raises ValueError up front for unsupported later frames."""
        from kivy.core.image import ImageLoader

        providers = ImageLoader.loaders_by_name
        pil = providers.get("pil")
        if pil is None or not pil.can_load_memory():
            pytest.skip("Need 'pil' memory-capable image provider")

        pil_exts = set(pil.extensions())
        unsupported_ext = None
        for loader in ImageLoader.loaders:
            if loader.can_load_memory():
                for ext in loader.extensions():
                    if ext not in pil_exts:
                        unsupported_ext = ext
                        break
            if unsupported_ext:
                break
        if unsupported_ext is None:
            pytest.skip("No memory-capable extension unsupported by 'pil'")

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "mixed_strict.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(test_image, "frame_0.png")
            zf.writestr(f"frame_1.{unsupported_ext}", b"dummy")

        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")
        with pytest.raises(ValueError):
            ImageLoader.load(str(zip_path), image_provider="pil", nocache=True)

    def test_zip_sequence_keep_data(self, multi_frame_zip_path, kivy_window):
        """keep_data=True retains ImageData for lazily decoded frames."""
        from kivy.core.image import Image as CoreImage

        img = CoreImage(
            multi_frame_zip_path, anim_delay=-1, nocache=True, keep_data=True
        )
        assert img.image._data[0] is not None
        assert img.image._data[2] is None

        t2 = img.image.textures[2]
        assert t2 is not None
        assert img.image._data[2] is not None

    def test_zip_sequence_corrupt_frame_out_of_order(
        self, tmp_path, kivy_window
    ):
        """Out-of-order access to corrupt frame_2 loads and holds frame_1."""
        from kivy.core.image import Image as CoreImage

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "corrupt_ooo.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(test_image, "frame_0.png")
            zf.write(test_image, "frame_1.png")
            zf.writestr("frame_2.png", b"not a valid png")

        img = CoreImage(
            str(zip_path), anim_delay=-1, nocache=True, keep_data=False
        )
        t2 = img.image.textures[2]
        t1 = img.image.textures[1]
        assert t2 is t1

    def test_zip_sequence_keep_data_when_texture_cached(
        self, multi_frame_zip_path, kivy_window
    ):
        """keep_data=True fills _data[2] even when kv.texture already has it."""
        from kivy.core.image import ImageLoader

        a = ImageLoader.load(multi_frame_zip_path, keep_data=False)
        _ = a.textures[2]

        b = ImageLoader.load(multi_frame_zip_path, keep_data=True)
        _ = b.textures[2]
        assert b._data[2] is not None

    def test_zip_sequence_eager_corrupt_frame_keep_data_false(
        self, tmp_path, kivy_window, monkeypatch
    ):
        """Eager mode with corrupt frame and keep_data=False keeps pixels.

        The failed slot holds its own copy of the previous frame's
        ImageData, so releasing frame 0's data after its upload must not
        leave frame 1 without pixels.

        The pixels are checked on the CPU side, as they are handed to each
        texture upload. Comparing ``Texture.pixels`` read-backs was flaky on
        the macOS Intel CI runner: there the GL read-back can leave its
        buffer unwritten, so both sides held stale heap memory.
        """
        from types import SimpleNamespace

        import kivy.core.image as core_image
        from kivy.core.image import ImageLoader

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = tmp_path / "eager_corrupt.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(test_image, "frame_0.png")
            zf.writestr("frame_1.png", b"not a valid png")
            zf.write(test_image, "frame_2.png")

        img = ImageLoader.load(
            str(zip_path), nocache=True, keep_data=False, _lazy=False
        )
        frame_pixels = img._data[0].data
        assert frame_pixels
        assert img._data[1] is not img._data[0]

        # Record what each frame's texture is uploaded from.
        real_texture = core_image.Texture
        uploads = []

        def create_from_data(imagedata, mipmap=False):
            uploads.append((imagedata, imagedata.data))
            return real_texture.create_from_data(imagedata, mipmap=mipmap)

        with monkeypatch.context() as m:
            m.setattr(
                core_image, "Texture",
                SimpleNamespace(create_from_data=create_from_data)
            )
            textures = img.textures

        assert len(textures) == 3
        assert all(t is not None for t in textures)
        assert len(uploads) == 3
        for idx, (imagedata, pixels) in enumerate(uploads):
            assert imagedata is img._data[idx]
            assert pixels == frame_pixels, f"frame {idx} uploaded no pixels"
        # keep_data=False still releases each frame once it is uploaded
        assert all(data.data is None for data in img._data)

    def test_zip_sequence_closes_without_frame_zero(
        self, multi_frame_zip_path, kivy_window
    ):
        """Archive closes once frames 1..N-1 are shown even without frame 0."""
        from kivy.core.image import Image as CoreImage

        img = CoreImage(
            multi_frame_zip_path, anim_delay=-1, nocache=True, keep_data=False
        )
        assert img.image.textures[1] is not None
        assert img.image.textures[2] is not None
        assert img.image.textures._zip is None


class TestTextureReload:
    """Images must look the same after the graphics context is reloaded."""

    COLORS = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]

    @pytest.fixture
    def reload_graphics(self, kivy_window):
        from kivy.graphics.context import get_context
        from kivy.utils import platform

        if platform == "macosx":
            pytest.skip(
                "get_context().reload() fails on macOS CI with "
                "Shader: <fragment> failed to compile (gl:0)"
            )
        return get_context().reload

    def _save_frames(self, path):
        """Save an animated image with one frame per color."""
        PILImage = pytest.importorskip("PIL.Image")

        frames = [PILImage.new("RGB", (4, 4), c) for c in self.COLORS]
        if path.suffix == ".zip":
            with zipfile.ZipFile(path, "w") as zf:
                for i, frame in enumerate(frames):
                    with zf.open(f"frame_{i}.png", "w") as f:
                        frame.save(f, "png")
            return str(path)
        frames[0].save(
            path, save_all=True, append_images=frames[1:], lossless=True
        )
        return str(path)

    @staticmethod
    def _get_colors(textures):
        return [tuple(texture.pixels[:3]) for texture in textures]

    @pytest.fixture
    def web_server(self, tmp_path):
        """Serve tmp_path. Has the url and the list of requested paths."""

        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                server.requests.append(self.path)

        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(Handler, directory=str(tmp_path))
        )
        server.url = f"http://127.0.0.1:{server.server_port}"
        server.requests = []
        Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        ).start()
        yield server
        server.shutdown()
        server.server_close()

    @staticmethod
    def _wait_until(condition):
        """Run the clock, the Loader needs it, until the condition is met."""
        from kivy.clock import Clock

        end = monotonic() + 20
        while not condition():
            assert monotonic() < end, "timeout"
            Clock.tick()

    def _load_url(self, url, **kwargs):
        from kivy.loader import Loader

        image = Loader.image(url, **kwargs)
        self._wait_until(lambda: image.loaded)
        return image.image.textures

    @pytest.mark.parametrize("ext", ["gif", "GIF", "png", "tiff", "webp"])
    def test_animated_image(self, tmp_path, reload_graphics, ext):
        """All frames come back, whatever the file format is."""
        from kivy.core.image import Image as CoreImage

        path = self._save_frames(tmp_path / f"image.{ext}")
        img = CoreImage(path, image_provider="pil", anim_delay=-1)
        textures = img.image.textures
        assert self._get_colors(textures) == self.COLORS

        reload_graphics()
        assert self._get_colors(textures) == self.COLORS

    def test_later_frame_only(self, tmp_path, reload_graphics):
        """A frame comes back when frame 0 is no longer in use."""
        from kivy.core.image import Image as CoreImage

        path = self._save_frames(tmp_path / "image.gif")
        img = CoreImage(path, nocache=True, anim_delay=-1)
        texture = img.image.textures[2]
        del img

        reload_graphics()
        assert self._get_colors([texture]) == self.COLORS[2:]

    @pytest.mark.parametrize("remote", [False, True])
    def test_requested_provider(
        self, tmp_path, reload_graphics, monkeypatch, web_server, remote
    ):
        """The requested provider is used again, not the first in the order."""
        from kivy.core.image import Image as CoreImage, ImageLoader

        path = self._save_frames(tmp_path / "image.gif")
        pil_loader = ImageLoader.loaders_by_name["pil"]

        class FirstFrameLoader(pil_loader):
            _provider_name = "first_frame"

            def load(self, filename):
                return super().load(filename)[:1]

        monkeypatch.setattr(
            ImageLoader, "loaders", [FirstFrameLoader, *ImageLoader.loaders]
        )
        if remote:
            url = f"{web_server.url}/image.gif"
            textures = self._load_url(url, image_provider="pil")
        else:
            img = CoreImage(path, image_provider="pil", anim_delay=-1)
            textures = img.image.textures

        reload_graphics()
        self._wait_until(lambda: all(texture.id for texture in textures))
        assert self._get_colors(textures) == self.COLORS

    def test_unknown_size(self, tmp_path, reload_graphics):
        """The size is passed on as it was, also if it isn't a number."""
        from kivy.core.image import Image as CoreImage

        path = self._save_frames(tmp_path / "image.gif")
        img = CoreImage(
            f"@image_provider:pil[size=big]({path})", anim_delay=-1
        )
        textures = img.image.textures

        reload_graphics()
        assert self._get_colors(textures) == self.COLORS

    def test_two_images_of_one_zip(
        self, tmp_path, reload_graphics, monkeypatch
    ):
        """Each image gets its own textures, as they are freed separately."""
        from kivy.core.image import Image as CoreImage, ImageLoader

        test_image = Path(__file__).parent / "test_button.png"
        zip_path = str(tmp_path / "sequence.zip")
        with zipfile.ZipFile(zip_path, "w") as zf:
            for i in range(3):
                zf.write(test_image, f"frame_{i}.png")
        images = [
            CoreImage(zip_path, nocache=True, anim_delay=-1) for _ in range(2)
        ]
        # The frames of a zip are created as they play. If both images play
        # at the same time, they are created alternately.
        textures = [img.image.textures[i] for i in range(3) for img in images]

        load = Mock(wraps=ImageLoader.load)
        monkeypatch.setattr(ImageLoader, "load", load)
        reload_graphics()
        assert len({texture.id for texture in textures}) == 6
        # Once for each image, not for each frame.
        assert [c.args[0] for c in load.mock_calls].count(zip_path) == 2

    @pytest.mark.parametrize("name", ["a.gif", "a.zip", "a.gif?b|c"])
    def test_url(self, tmp_path, reload_graphics, web_server, name):
        """All frames come back from a single download."""
        self._save_frames(tmp_path / name.split("?")[0])
        textures = self._load_url(f"{web_server.url}/{name}")
        assert self._get_colors(textures) == self.COLORS
        web_server.requests.clear()

        reload_graphics()
        self._wait_until(lambda: all(texture.id for texture in textures))
        assert self._get_colors(textures) == self.COLORS
        assert len(web_server.requests) == 1

    def test_two_images_of_one_url(
        self, tmp_path, reload_graphics, web_server
    ):
        """Each image gets its own textures, as they are freed separately."""
        from kivy.cache import Cache
        from kivy.clock import Clock

        self._save_frames(tmp_path / "image.gif")
        url = f"{web_server.url}/image.gif"
        first = self._load_url(url, nocache=True)
        second = self._load_url(url, nocache=True)
        web_server.requests.clear()

        reload_graphics()
        self._wait_until(lambda: all(t.id for t in first + second))
        assert len({texture.id for texture in first + second}) == 6
        assert len(web_server.requests) == 1
        assert Cache.get("kv.loader", url) is None

        first.clear()
        gc.collect()
        Clock.tick()
        assert self._get_colors(second) == self.COLORS

    def test_region_of_url(self, tmp_path, reload_graphics, web_server):
        """A region is drawn from the new texture, with its mipmaps."""
        self._save_frames(tmp_path / "image.gif")
        url = f"{web_server.url}/image.gif"
        texture = self._load_url(url, mipmap=True)[0]
        region = texture.get_region(0, 0, 2, 2)
        nested = region.get_region(0, 0, 1, 1)
        assert self._get_colors([region, nested]) == self.COLORS[:1] * 2

        reload_graphics()
        self._wait_until(lambda: texture.id)
        assert self._get_colors([region, nested]) == self.COLORS[:1] * 2
        assert region.id == nested.id == texture.id

    def test_url_fails(self, tmp_path, reload_graphics, web_server):
        """Textures stay empty until a reload finds their frame again."""
        PILImage = pytest.importorskip("PIL.Image")
        from kivy.loader import Loader

        path = Path(self._save_frames(tmp_path / "image.gif"))
        frames = path.read_bytes()
        textures = self._load_url(f"{web_server.url}/image.gif")

        path.unlink()
        reload_graphics()
        self._wait_until(lambda: not Loader._client)
        assert [texture.id for texture in textures] == [0, 0, 0]

        # Now the file has only one frame.
        PILImage.new("RGB", (4, 4), self.COLORS[0]).save(path)
        reload_graphics()
        self._wait_until(lambda: not Loader._client)
        assert [bool(t.id) for t in textures] == [True, False, False]

        path.write_bytes(frames)
        reload_graphics()
        self._wait_until(lambda: all(texture.id for texture in textures))
        assert self._get_colors(textures) == self.COLORS

    def test_url_fails_while_loaded_again(self, kivy_window):
        """An error is only reported if no other request can succeed."""
        from kivy.core.image import ImageLoader
        from kivy.loader import LoaderBase

        path = str(Path(__file__).parent / "test_button.png")
        image = ImageLoader.load(path, nocache=True)
        loader = LoaderBase()
        load = Mock(side_effect=[OSError, image, OSError, OSError])

        for loaded in (True, False):
            clients = [
                loader.image("image", load_callback=load, nocache=True)
                for _ in range(2)
            ]
            on_error = Mock()
            for client in clients:
                client.bind(on_error=on_error)

            loader._load(loader._q_load.pop())
            loader._update()
            on_error.assert_not_called()

            loader._load(loader._q_load.pop())
            loader._update()
            assert [client.loaded for client in clients] == [loaded] * 2
            assert on_error.call_count == (0 if loaded else 2)

    def test_url_after_aborted_reload(
        self, tmp_path, reload_graphics, web_server
    ):
        """An image is downloaded again after a reload that has raised."""
        from kivy.graphics.texture import Texture
        from kivy.loader import Loader

        path = Path(self._save_frames(tmp_path / "image.gif"))
        texture = self._load_url(f"{web_server.url}/image.gif")[0]
        other = Texture.create(size=(1, 1))
        observer = Mock(side_effect=[OSError, None])
        other.add_reload_observer(observer)

        hidden = path.rename(tmp_path / "hidden.gif")
        with pytest.raises(OSError):
            reload_graphics()
        self._wait_until(lambda: not Loader._client)
        assert not texture.id

        hidden.rename(path)
        reload_graphics()
        self._wait_until(lambda: not Loader._client)
        assert self._get_colors([texture]) == self.COLORS[:1]

    def test_region_observer_of_url(
        self, tmp_path, reload_graphics, web_server
    ):
        """It's called once, when there is an image to draw on."""
        from kivy.loader import Loader

        path = Path(self._save_frames(tmp_path / "image.gif"))
        texture = self._load_url(f"{web_server.url}/image.gif")[0]
        region = texture.get_region(0, 0, *texture.size)
        white = b"\xff" * len(region.colorfmt) * 16

        def paint(region):
            region.blit_buffer(white, colorfmt=region.colorfmt)

        observer = Mock(side_effect=paint)
        region.add_reload_observer(observer)

        hidden = path.rename(tmp_path / "hidden.gif")
        reload_graphics()
        self._wait_until(lambda: not Loader._client)
        observer.assert_not_called()

        hidden.rename(path)
        reload_graphics()
        self._wait_until(lambda: not Loader._client)
        observer.assert_called_once_with(region)
        assert self._get_colors([region]) == [(255, 255, 255)]

    @pytest.mark.parametrize("as_region", [False, True])
    def test_fbo_of_url(
        self, tmp_path, reload_graphics, web_server, as_region
    ):
        """It draws on the image, whenever it was created."""
        from kivy.graphics import Color, Fbo, Rectangle
        from kivy.loader import Loader

        self._save_frames(tmp_path / "image.gif")
        texture = self._load_url(f"{web_server.url}/image.gif")[0]
        target = texture
        if as_region:
            target = texture.get_region(0, 0, *texture.size)
        fbos = []

        def draw_pixel(x):
            fbo = Fbo(size=target.size, texture=target)
            with fbo:
                Color(1, 1, 1)
                Rectangle(pos=(x, 0), size=(1, 1))
            fbo.draw()
            fbos.append(fbo)

        draw_pixel(0)
        observer = Mock()
        fbos[0].add_reload_observer(observer)
        reload_graphics()
        draw_pixel(1)
        observer.assert_not_called()

        self._wait_until(lambda: not Loader._client)
        observer.assert_called_once_with(fbos[0])
        for fbo in fbos:
            fbo.draw()
        draw_pixel(2)
        pixels = texture.pixels
        colors = [tuple(pixels[i:i + 3]) for i in range(0, 16, 4)]
        assert colors == [(255, 255, 255)] * 3 + self.COLORS[:1]

    @requires_graphics
    def test_fbo_of_new_region(self, kivy_window):
        """The texture is created when its region is used."""
        from kivy.graphics import Fbo
        from kivy.graphics.texture import Texture

        region = Texture.create(size=(4, 4)).get_region(0, 0, 2, 2)
        assert Fbo(size=region.size, texture=region).pixels == b"\0" * 16

    @requires_graphics
    def test_free_subclass_of_region(self, kivy_window):
        """The texture of its owner stays."""
        from kivy.clock import Clock
        from kivy.graphics.texture import Texture, TextureRegion

        class Region(TextureRegion):
            pass

        texture = Texture.create(size=(4, 4))
        texture.blit_buffer(b"\xff" * 64, colorfmt="rgba")
        region = Region(0, 0, 2, 2, texture)
        del region
        gc.collect()
        Clock.tick()
        assert self._get_colors([texture]) == [(255, 255, 255)]


class TestInlineFallback:
    """Every loader tried on in-memory data must see the whole stream."""

    @staticmethod
    def _loaders():
        from kivy.core.image import ImageData, ImageLoaderBase

        class ReadAndFail(ImageLoaderBase):
            _provider_name = 'read_and_fail'

            @staticmethod
            def extensions():
                return ('kivyfake',)

            @staticmethod
            def can_load_memory():
                return True

            def load(self, rawdata):
                rawdata.read()
                raise ValueError('cannot decode')

        class ReadAll(ReadAndFail):
            _provider_name = 'read_all'

            def load(self, rawdata):
                data = rawdata.read()
                return [ImageData(len(data), 1, 'rgba', data * 4)]

        return [ReadAndFail, ReadAll]

    @pytest.mark.parametrize('prefix', [b'', b'xx'])
    def test_next_loader_reads_from_start(self, monkeypatch, prefix):
        from io import BytesIO

        from kivy.core.image import ImageLoader

        monkeypatch.setattr(
            ImageLoader, 'loaders', self._loaders())
        stream = BytesIO(prefix + b'abcd')
        stream.seek(len(prefix))
        image = ImageLoader._load_single(
            '__inline__', 'kivyfake', rawdata=stream, inline=True,
            require_memory=True)
        assert image is not None
        assert image.width == 4


class TestTextureCacheKey:
    """Texture cache keys must distinguish explicit provider and render_size."""

    @staticmethod
    def _make_fake_loaders():
        from kivy.core.image import ImageData, ImageLoaderBase

        class FakeSizedLoaderA(ImageLoaderBase):
            _provider_name = 'fake_sized_a'

            @staticmethod
            def extensions():
                return ('kivysvg',)

            def __init__(self, filename, **kwargs):
                self._render_size = kwargs.pop('render_size', 512)
                super().__init__(filename, **kwargs)

            def load(self, filename):
                s = int(self._render_size)
                return [ImageData(s, s, 'rgba', b'\xff\x00\x00\xff' * (s * s))]

        class FakeSizedLoaderB(FakeSizedLoaderA):
            _provider_name = 'fake_sized_b'

            def load(self, filename):
                s = int(self._render_size)
                return [ImageData(s, s, 'rgba', b'\x00\xff\x00\xff' * (s * s))]

        return [FakeSizedLoaderA, FakeSizedLoaderB]

    @pytest.fixture
    def fake_svg_file(self, tmp_path, monkeypatch):
        from kivy.cache import Cache
        from kivy.core.image import ImageLoader

        loaders = self._make_fake_loaders()
        monkeypatch.setattr(ImageLoader, 'loaders', loaders)
        monkeypatch.setattr(
            ImageLoader,
            'loaders_by_name',
            {ldr._provider_name: ldr for ldr in loaders},
        )
        p = tmp_path / 'icon.kivysvg'
        p.write_text('dummy')
        yield str(p)
        Cache.remove('kv.image')
        Cache.remove('kv.texture')

    def test_plain_then_sized_uri_returns_distinct_textures(
            self, fake_svg_file, kivy_window):
        from kivy.core.image import Image as CoreImage

        plain = CoreImage(fake_svg_file)
        sized = CoreImage(
            f'@image_provider:fake_sized_a[size=1024]({fake_svg_file})'
        )
        assert plain.texture.size == (512, 512)
        assert sized.texture.size == (1024, 1024)

    def test_sized_uri_then_plain_returns_distinct_textures(
            self, fake_svg_file, kivy_window):
        from kivy.core.image import Image as CoreImage

        sized = CoreImage(
            f'@image_provider:fake_sized_a[size=1024]({fake_svg_file})'
        )
        plain = CoreImage(fake_svg_file)
        assert sized.texture.size == (1024, 1024)
        assert plain.texture.size == (512, 512)

    def test_two_plain_loads_share_cached_texture_and_key(
            self, fake_svg_file, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage

        first = CoreImage(fake_svg_file)
        second = CoreImage(fake_svg_file)
        assert first.texture is second.texture
        assert Cache.get('kv.texture', f'{fake_svg_file}|0|0') is first.texture
        assert first.image._data[0].source == f'False|{fake_svg_file}|0|0'

    def test_explicit_provider_parameter_and_uri_do_not_collide(
            self, fake_svg_file, kivy_window):
        from kivy.core.image import Image as CoreImage

        img_a = CoreImage(fake_svg_file, image_provider='fake_sized_a')
        img_b = CoreImage(fake_svg_file, image_provider='fake_sized_b')
        uri_b = CoreImage(f'@image_provider:fake_sized_b({fake_svg_file})')
        assert img_a.texture is not img_b.texture
        assert img_a.texture is not uri_b.texture

    def test_remove_from_cache_clears_uri_entries_only(
            self, fake_svg_file, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage

        plain = CoreImage(fake_svg_file)
        uri_str = f'@image_provider:fake_sized_a[size=1024]({fake_svg_file})'
        sized = CoreImage(uri_str)
        sized_tex = sized.texture
        plain_tex = plain.texture
        assert sized_tex is not plain_tex

        sized.remove_from_cache()
        assert Cache.get('kv.image', f'{uri_str}|0|0') is None
        assert Cache.get(
            'kv.texture',
            f'{fake_svg_file}|0|0|provider=fake_sized_a|size=1024',
        ) is None
        assert Cache.get('kv.texture', f'{fake_svg_file}|0|0') is plain_tex

        reloaded = CoreImage(uri_str)
        assert reloaded.texture is not sized_tex
        assert reloaded.texture.size == (1024, 1024)

    def test_remove_from_cache_when_texture_already_cached_with_provider(
            self, fake_svg_file, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage, ImageLoader

        loader = ImageLoader.load(
            fake_svg_file, image_provider='fake_sized_a'
        )
        assert loader.texture is not None
        img = CoreImage(fake_svg_file, image_provider='fake_sized_a')
        assert img._image is None

        img.remove_from_cache()
        assert Cache.get(
            'kv.image', f'{fake_svg_file}|0|0|provider=fake_sized_a'
        ) is None
        assert Cache.get(
            'kv.texture', f'{fake_svg_file}|0|0|provider=fake_sized_a'
        ) is None

    def test_remove_from_cache_on_copied_image_with_provider(
            self, fake_svg_file, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage

        a = CoreImage(fake_svg_file, image_provider='fake_sized_a')
        assert a.texture is not None
        b = CoreImage(a)

        b.remove_from_cache()
        assert Cache.get(
            'kv.image', f'{fake_svg_file}|0|0|provider=fake_sized_a'
        ) is None
        assert Cache.get(
            'kv.texture', f'{fake_svg_file}|0|0|provider=fake_sized_a'
        ) is None

    def test_remove_from_cache_after_replacing_image(
            self, fake_svg_file, tmp_path, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage, ImageLoader

        other_file = str(tmp_path / 'other.kivysvg')
        (tmp_path / 'other.kivysvg').write_text('dummy2')

        other = CoreImage(other_file)
        assert other.texture is not None
        img = CoreImage(fake_svg_file)
        assert img.texture is not None

        img.image = ImageLoader.load(other_file)
        img.remove_from_cache()
        assert Cache.get('kv.image', f'{other_file}|0|0') is None
        assert Cache.get('kv.texture', f'{other_file}|0|0') is None
        assert Cache.get('kv.image', f'{fake_svg_file}|0|0') is not None
        assert Cache.get('kv.texture', f'{fake_svg_file}|0|0') is not None

    def test_remove_from_cache_after_filename_change_to_cached_texture(
            self, fake_svg_file, tmp_path, kivy_window):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage, ImageLoader

        other_file = str(tmp_path / 'other.kivysvg')
        (tmp_path / 'other.kivysvg').write_text('dummy2')

        # fills kv.texture only, so CoreImage reuses the texture directly
        other_tex = ImageLoader.load(other_file).texture
        img = CoreImage(fake_svg_file)
        first_tex = img.texture
        img.filename = other_file
        assert img.texture is other_tex

        img.remove_from_cache()
        assert Cache.get('kv.texture', f'{other_file}|0|0') is None
        assert Cache.get('kv.texture', f'{fake_svg_file}|0|0') is first_tex

    def test_size_is_set_when_texture_already_cached(
            self, fake_svg_file, kivy_window):
        from kivy.core.image import Image as CoreImage, ImageLoader

        texture = ImageLoader.load(fake_svg_file).texture
        img = CoreImage(fake_svg_file)
        assert img.texture is texture
        assert tuple(img.size) == (512, 512)
        assert (img.width, img.height) == (512, 512)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
