"""
Tests for the text provider selection API.

Tests the new provider selection capabilities added in Kivy 3.0.0:
- `available_providers()` method on LabelBase
- `get_provider_class(provider)` method on LabelBase
- `text_provider` property on kivy.uix.label.Label widget
- `get_markup_label_class(provider)` function for markup labels
- KIVY_PROVIDER_STRICT mode behavior
- Provider validation and error handling
"""

import os

import pytest


# Fixture to ensure Window is initialized for tests that need textures
@pytest.fixture(scope="module")
def kivy_window():
    """Initialize Kivy Window for tests that need OpenGL context."""
    from kivy.core.window import Window

    yield Window


class TestVerticalCentering:
    """Constrained-height layout should split at the nearest newline."""

    @pytest.fixture
    def fixed_metrics_label(self):
        from kivy.core.text import LabelBase

        class FixedMetricsLabel(LabelBase):
            def get_extents(self, text):
                return len(text), 10

            def get_cached_extents(self):
                return self.get_extents

        return FixedMetricsLabel

    @pytest.mark.parametrize("valign", ["middle", "center"])
    @pytest.mark.parametrize(
        "height, expected_lines", [(30, 3), (40, 3), (20, 2)],
        ids=["exact-fit", "fits", "overflows"])
    def test_constrained_height_wrapped(
            self, fixed_metrics_label, valign, height, expected_lines):
        label = fixed_metrics_label(
            text="Title\n" + "word " * 40,
            text_size=(100, height), valign=valign)
        assert label.render() == (100, height)
        lines = ["".join(word.text for word in line.words)
                 for line in label._cached_lines]
        assert len(lines) == expected_lines
        expected = ["Title", ("word " * 20).rstrip(), "word " * 20]
        assert lines == expected[:expected_lines]
        assert label._internal_size[1] <= height

    @pytest.mark.parametrize("valign", ["middle", "center"])
    def test_constrained_height_max_lines(self, fixed_metrics_label, valign):
        label = fixed_metrics_label(
            text="a\nb\nc\nd\ne", text_size=(100, 100),
            valign=valign)
        label.options['max_lines'] = 2
        assert label.render() == (100, 100)
        lines = ["".join(word.text for word in line.words)
                 for line in label._cached_lines]
        assert lines == ["c", "d"]

    @pytest.mark.parametrize("valign", ["middle", "center"])
    @pytest.mark.parametrize(
        "text, height, expected",
        [
            ("a\nb\ncccccccccc\nd\ne\nf", 60,
             ["a", "b", "cccccccccc", "d", "e", "f"]),
            ("a\nb\ncccccccccc\nd\ne\nf", 40,
             ["b", "cccccccccc", "d", "e"]),
            ("aaa\nbbb\nc", 20, ["aaa", "bbb"]),
            ("aa\nbbb\nc", 20, ["aa", "bbb"]),
            ("a\nbbbbbbb", 20, ["a", "bbbbbbb"]),
            ("aaaaaaa\nb", 20, ["aaaaaaa", "b"]),
            ("single", 10, ["single"]),
        ],
        ids=["fits", "overflows", "left-closer", "tie",
             "left-only", "right-only", "no-newline"],
    )
    def test_constrained_height(
            self, fixed_metrics_label, valign, text, height, expected):
        # Use the real layout routine with fixed metrics, without a texture or
        # provider-specific font sizes. Every line fits the available width.
        label = fixed_metrics_label(
            text=text, text_size=(100, height), valign=valign)
        assert label.render() == (100, height)
        lines = ["".join(word.text for word in line.words)
                 for line in label._cached_lines]
        assert lines == expected
        assert label._internal_size[1] <= height


class TestAvailableProviders:
    """Tests for LabelBase.available_providers() method."""

    def test_available_providers_returns_list(self):
        """available_providers() should return a list."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        assert isinstance(providers, list)

    def test_available_providers_not_empty(self):
        """available_providers() should return at least one provider."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        assert len(providers) > 0, "At least one text provider should be available"

    def test_available_providers_contains_strings(self):
        """available_providers() should return list of strings."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        for provider in providers:
            assert isinstance(provider, str)

    def test_available_providers_lowercase(self):
        """Provider names should be lowercase."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        for provider in providers:
            assert provider == provider.lower(), (
                f"Provider {provider!r} should be lowercase"
            )

    def test_available_providers_matches_registered(self):
        """available_providers() should match registered providers."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()

        # All available providers should be in _providers_by_name
        for provider in providers:
            assert provider in LabelBase._providers_by_name


class TestGetProviderClass:
    """Tests for LabelBase.get_provider_class() method."""

    def test_get_provider_class_with_valid_provider(self):
        """get_provider_class() should return a class for valid provider."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls = LabelBase.get_provider_class(provider)
            assert cls is not None
            assert issubclass(cls, LabelBase)

    def test_get_provider_class_case_insensitive(self):
        """get_provider_class() should be case insensitive."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls_lower = LabelBase.get_provider_class(provider.lower())
            cls_upper = LabelBase.get_provider_class(provider.upper())
            assert cls_lower is cls_upper

    def test_get_provider_class_invalid_returns_none(self):
        """get_provider_class() should return None for invalid provider."""
        from kivy.core.text import LabelBase

        cls = LabelBase.get_provider_class("nonexistent_provider_xyz")
        assert cls is None

    def test_get_provider_class_none_raises_valueerror(self):
        """get_provider_class(None) should raise ValueError."""
        from kivy.core.text import LabelBase

        with pytest.raises(ValueError, match="provider argument is required"):
            LabelBase.get_provider_class(None)

    def test_get_provider_class_empty_string_raises_valueerror(self):
        """get_provider_class('') should raise ValueError."""
        from kivy.core.text import LabelBase

        with pytest.raises(ValueError, match="provider argument is required"):
            LabelBase.get_provider_class("")


class TestStrictMode:
    """Tests for KIVY_PROVIDER_STRICT mode."""

    def test_strict_mode_raises_on_invalid_provider(self, monkeypatch):
        """In strict mode, invalid provider should raise ValueError."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "1")

        from kivy.core.text import LabelBase

        with pytest.raises(ValueError, match="Unknown text provider"):
            LabelBase.get_provider_class("nonexistent_provider_xyz")

    def test_non_strict_mode_returns_none(self, monkeypatch):
        """In non-strict mode, invalid provider should return None."""
        monkeypatch.setenv("KIVY_PROVIDER_STRICT", "0")

        from kivy.core.text import LabelBase

        cls = LabelBase.get_provider_class("nonexistent_provider_xyz")
        assert cls is None


class TestCoreLabelProviderSelection:
    """Tests for provider selection with core Label classes."""

    def test_create_label_with_specific_provider(self, kivy_window):
        """Should be able to create a label with a specific provider."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls = LabelBase.get_provider_class(provider)
            label = cls(text="Hello World")
            label.refresh()
            assert label.texture is not None

    def test_different_providers_produce_labels(self, kivy_window):
        """Each available provider should be able to create labels."""
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        for provider in providers:
            cls = LabelBase.get_provider_class(provider)
            label = cls(text=f"Test with {provider}")
            label.refresh()
            assert label.texture is not None, (
                f"Provider {provider} failed to create texture"
            )


class TestSmallFontSize:
    """A font_size below 1 must not make a label fail to render.

    ``font_size: self.height`` is a common pattern, and a widget that is
    detached from its parent has a height of 0. The SDL3 provider used to
    raise ``ValueError: Couldn't set font size`` for such labels, because
    SDL3_ttf rejects a point size of 0 or less.
    """

    @pytest.fixture
    def sdl3_label_class(self, kivy_window):
        from kivy.core.text import LabelBase

        cls = LabelBase.get_provider_class("sdl3")
        if cls is None:
            pytest.skip("sdl3 text provider is not available")
        return cls

    @pytest.mark.parametrize("font_size", [0, 0.5, 0.9, -1])
    def test_sdl3_label_renders_with_font_size_below_one(
            self, sdl3_label_class, font_size):
        label = sdl3_label_class(text="x", font_size=font_size)
        label.refresh()
        assert label.get_extents(" ")[0] >= 0

    @pytest.mark.parametrize("font_size", [0, 0.5])
    def test_label_widget_renders_with_font_size_below_one(
            self, kivy_window, font_size):
        from kivy.uix.label import Label

        label = Label(text="x", font_size=font_size, text_provider="sdl3")
        label.texture_update()

    def test_sdl3_fractional_font_size_is_truncated(self, sdl3_label_class):
        # Sizes of 1 or more are truncated to a whole number, as in 2.3.1.
        text = "WWWWWWWW"
        whole = sdl3_label_class(font_size=22)
        fractional = sdl3_label_class(font_size=22.9)
        assert fractional.get_extents(text) == whole.get_extents(text)

    def test_sdl3_error_names_the_font_size(self, sdl3_label_class):
        label = sdl3_label_class(font_size=1000000)
        with pytest.raises(ValueError, match="font_size 1000000"):
            label.get_extents("x")


class TestPILLineBreaks:
    """The PIL provider must not pass line or paragraph separators to Pillow.

    libraqm 0.11, bundled with Pillow 13, rejects them, so measuring the
    ``'\\n'`` tokens that ``TextInput`` produces raised
    ``RuntimeError: raqm_layout() failed.``
    """

    LINE_BREAKS = ["\n", "\r", "\x1c", "\x1d", "\x1e", "\x85", "\u2029"]

    @pytest.fixture
    def pil_label_class(self, kivy_window):
        from kivy.core.text import LabelBase

        cls = LabelBase.get_provider_class("pil")
        if cls is None:
            pytest.skip("pil text provider is not available")
        return cls

    @pytest.mark.parametrize("char", LINE_BREAKS, ids=repr)
    def test_line_break_is_not_measured(self, pil_label_class, char):
        label = pil_label_class(font_size=20)
        assert label.get_extents("a" + char + "b") == label.get_extents("ab")
        assert label.get_extents(char)[0] == 0

    @pytest.mark.parametrize("char", LINE_BREAKS, ids=repr)
    def test_text_with_line_break_renders(self, pil_label_class, char):
        label = pil_label_class(text="a" + char + "b", font_size=20)
        label.refresh()
        assert label.texture is not None


class TestLabelWidgetProvider:
    """Tests for text_provider property on kivy.uix.label.Label widget."""

    def test_text_provider_property_exists(self):
        """Label widget should have text_provider property."""
        from kivy.uix.label import Label

        label = Label(text="Test")
        assert hasattr(label, "text_provider")

    def test_text_provider_default_is_none(self):
        """text_provider should default to None."""
        from kivy.uix.label import Label

        label = Label(text="Test")
        assert label.text_provider is None

    def test_text_provider_can_be_set(self, kivy_window):
        """text_provider can be set to a valid provider."""
        from kivy.uix.label import Label
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            label = Label(text="Test", text_provider=provider)
            assert label.text_provider == provider

    def test_text_provider_creates_correct_internal_label(self, kivy_window):
        """Setting text_provider should use the correct core label class."""
        from kivy.uix.label import Label
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            expected_cls = LabelBase.get_provider_class(provider)
            label = Label(text="Test", text_provider=provider)
            # Force label creation
            label.texture_update()
            assert label._label.__class__ is expected_cls

    def test_text_provider_change_recreates_label(self, kivy_window):
        """Changing text_provider should recreate the internal label."""
        from kivy.uix.label import Label
        from kivy.core.text import LabelBase

        providers = LabelBase.available_providers()
        if len(providers) >= 2:
            label = Label(text="Test", text_provider=providers[0])
            label.texture_update()
            first_cls = label._label.__class__

            label.text_provider = providers[1]
            label.texture_update()
            second_cls = label._label.__class__

            # Classes should be different
            assert first_cls is not second_cls

    def test_invalid_provider_logs_warning(self, kivy_window, caplog):
        """Invalid text_provider should log a warning."""
        from kivy.uix.label import Label

        label = Label(text="Test", text_provider="nonexistent_provider_xyz")
        label.texture_update()

        # Should have logged a warning
        assert "not found" in caplog.text.lower() or label._label is not None


class TestMarkupLabelProvider:
    """Tests for text_provider with markup labels."""

    def test_get_markup_label_class_default(self):
        """get_markup_label_class(None) should return MarkupLabel."""
        from kivy.core.text.markup import get_markup_label_class, MarkupLabel

        cls = get_markup_label_class(None)
        assert cls is MarkupLabel

    def test_get_markup_label_class_with_provider(self):
        """get_markup_label_class(provider) should return a class."""
        from kivy.core.text import LabelBase
        from kivy.core.text.markup import get_markup_label_class

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls = get_markup_label_class(provider)
            assert cls is not None

    def test_get_markup_label_class_inherits_from_provider(self):
        """Markup class should inherit from the specified provider."""
        from kivy.core.text import LabelBase
        from kivy.core.text.markup import get_markup_label_class

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            provider_cls = LabelBase.get_provider_class(provider)
            markup_cls = get_markup_label_class(provider)
            # The markup class should be a subclass of the provider
            assert issubclass(markup_cls, provider_cls)

    def test_get_markup_label_class_caches_classes(self):
        """get_markup_label_class should cache created classes."""
        from kivy.core.text import LabelBase
        from kivy.core.text.markup import get_markup_label_class

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls1 = get_markup_label_class(provider)
            cls2 = get_markup_label_class(provider)
            assert cls1 is cls2

    def test_get_markup_label_class_invalid_returns_none(self):
        """get_markup_label_class should return None for invalid provider."""
        from kivy.core.text.markup import get_markup_label_class

        cls = get_markup_label_class("nonexistent_provider_xyz")
        assert cls is None

    def test_markup_label_with_provider_renders(self, kivy_window):
        """Markup label with provider should render correctly."""
        from kivy.core.text import LabelBase
        from kivy.core.text.markup import get_markup_label_class

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            cls = get_markup_label_class(provider)
            label = cls(text="[b]Hello[/b] World")
            label.refresh()
            assert label.texture is not None

    def test_widget_refs_and_anchors_with_text_provider(self, kivy_window):
        """Label should expose refs and anchors for every text provider."""
        from kivy.core.text import LabelBase
        from kivy.tests.common import UnitTestTouch
        from kivy.uix.label import Label

        providers = LabelBase.available_providers()
        assert providers
        for provider in providers:
            label = Label(
                text="[ref=link]Link[/ref] [anchor=end]end",
                markup=True,
                text_provider=provider,
            )
            label.texture_update()
            label.size = label.texture_size

            assert list(label.refs) == ["link"], provider
            assert list(label.anchors) == ["end"], provider
            (x1, y1, x2, y2), = label.refs["link"]
            assert label.anchors["end"][0] >= x2 > x1, provider

            pressed = []
            label.bind(on_ref_press=lambda _, ref: pressed.append(ref))
            touch = UnitTestTouch(
                label.x + (x1 + x2) / 2, label.top - (y1 + y2) / 2)
            assert label.on_touch_down(touch), provider
            assert pressed == ["link"], provider

            # removing the text should also remove the refs and anchors
            label.text = ""
            label.texture_update()
            assert label.refs == {}, provider
            assert label.anchors == {}, provider

    def test_superscript_with_text_provider(self, kivy_window):
        """Superscript should render with every text provider."""
        from kivy.core.text import LabelBase
        from kivy.uix.label import Label

        providers = LabelBase.available_providers()
        assert providers
        for provider in providers:
            label = Label(
                text="x[sup]2[/sup]", markup=True, text_provider=provider)
            label.texture_update()
            assert label.texture is not None, provider

    def test_pil_superscript_is_not_cut_off(self, kivy_window, monkeypatch):
        """A line with only superscript is as tall as the superscript, so the
        text must start at the top of the line."""
        from kivy.core.text.markup import get_markup_label_class

        cls = get_markup_label_class("pil")
        if cls is None:
            pytest.skip("pil text provider is not available")
        label = cls(text="[sup]note[/sup]", font_size=40)
        positions = []
        monkeypatch.setattr(
            label, "_render_text",
            lambda text, x, y: positions.append((text, y)))
        label.refresh()
        label.texture.bind()  # the text is rendered on the first bind
        assert positions == [("note", 0)]

    def test_widget_markup_with_text_provider(self, kivy_window):
        """Label widget with markup=True and text_provider should work."""
        from kivy.uix.label import Label
        from kivy.core.text import LabelBase
        from kivy.core.text.markup import get_markup_label_class

        providers = LabelBase.available_providers()
        if providers:
            provider = providers[0]
            label = Label(
                text="[b]Bold[/b] and [i]italic[/i]",
                markup=True,
                text_provider=provider,
            )
            label.texture_update()

            # Should use the markup class for this provider
            expected_cls = get_markup_label_class(provider)
            assert label._label.__class__ is expected_cls

    def test_widget_refs_and_anchors_follow_mixed_font_sizes(
            self, kivy_window, monkeypatch):
        from kivy.uix.label import Label

        label = Label(
            markup=True,
            text=("[ref=large][size=40]Large[/size][/ref] "
                  "[ref=small][anchor=small]Small[/ref]"),
            font_size=16,
        )
        positions = {}
        render_text = label._label._render_text

        def record_position(text, x, y):
            positions[text] = (x, y)
            render_text(text, x, y)

        monkeypatch.setattr(label._label, "_render_text", record_position)
        label.texture_update()

        large_box, = label.refs["large"]
        small_box, = label.refs["small"]
        assert small_box[:2] == positions["Small"]
        assert large_box[:2] == positions["Large"]
        assert small_box[1] > large_box[1]
        width, height = label._label.get_extents("Small")
        assert small_box[2:] == (small_box[0] + width, small_box[1] + height)
        # An anchor marks the top of its line, not the rendered position of the
        # word, so it sits above a word whose font is smaller than the line's.
        assert label.anchors["small"][0] == positions["Small"][0]
        assert label.anchors["small"][1] < positions["Small"][1]

    def test_widget_refs_and_anchors_are_not_negative_with_fractional_line_height(
            self, kivy_window):
        from kivy.uix.label import Label

        label = Label(
            markup=True,
            text="[ref=link]A link[/ref] and [anchor=mark]text",
            font_size=16,
            line_height=1.1,
        )
        label.texture_update()

        link_box, = label.refs["link"]
        # The word is not taller than its line, so the box starts at the top of
        # the line, where the anchor is, instead of a fraction above it.
        assert link_box[1] == label.anchors["mark"][1]
        assert link_box[1] >= 0


class TestRegisterProvider:
    """Tests for LabelBase.register_provider() method."""

    def test_register_provider_adds_to_list(self):
        """register_provider should add class to _providers list."""
        from kivy.core.text import LabelBase

        initial_count = len(LabelBase._providers)

        # Create a mock provider class
        class MockLabelProvider(LabelBase):
            _provider_name = 'mockprovider'

        LabelBase.register_provider(MockLabelProvider)

        assert len(LabelBase._providers) == initial_count + 1
        assert MockLabelProvider in LabelBase._providers

        # Clean up
        LabelBase._providers.remove(MockLabelProvider)
        del LabelBase._providers_by_name["mockprovider"]

    def test_register_provider_uses_explicit_name(self):
        """register_provider should use explicit _provider_name attribute."""
        from kivy.core.text import LabelBase

        class LabelTestProvider(LabelBase):
            _provider_name = 'testprovider'

        LabelBase.register_provider(LabelTestProvider)

        # Should use the explicit _provider_name (lowercased)
        assert "testprovider" in LabelBase._providers_by_name
        assert LabelBase._providers_by_name["testprovider"] is LabelTestProvider

        # Clean up
        LabelBase._providers.remove(LabelTestProvider)
        del LabelBase._providers_by_name["testprovider"]

    def test_register_provider_requires_name(self):
        """register_provider should raise ValueError if _provider_name not defined."""
        from kivy.core.text import LabelBase

        class LabelNoName(LabelBase):
            pass  # Missing _provider_name

        with pytest.raises(ValueError, match="must define a _provider_name"):
            LabelBase.register_provider(LabelNoName)


class TestResolveFontNameCache:
    """resolve_font_name() should cache under the name the caller used."""

    def test_font_name_without_extension_hits_cache(self):
        from types import SimpleNamespace
        from kivy.core.text import LabelBase

        cache = {}
        fake = SimpleNamespace(
            options={"font_name": "fonts/Roboto-Regular", "font_family": None},
            _fonts={},
            _fonts_cache=cache,
            _font_family_support=False,
        )
        LabelBase.resolve_font_name(fake)
        assert fake.options["font_name_r"].endswith("Roboto-Regular.ttf")
        assert "fonts/Roboto-Regular" in cache


class TestMarkupSize:
    """Invalid [size] values should not break the rest of the text."""

    @pytest.mark.parametrize("size", ["abc", "", "14.5", "abcpx", "px"])
    def test_invalid_size_keeps_current_size(self, size):
        from kivy.core.text.markup import MarkupLabel

        label = MarkupLabel(
            text=f"a[size=30]b[size={size}]c[/size]d[/size]e", font_size=20)
        label.render()
        words = [(word.text, word.options["font_size"])
                 for line in label._cached_lines for word in line.words]
        assert words == [
            ("a", 20), ("b", 30), ("c", 30), ("d", 30), ("e", 20)]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
