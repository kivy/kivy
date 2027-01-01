"""
Tests for the font settings of the SDL3 text provider.

SDL3_ttf stores hinting, kerning, direction and script in the font, and Kivy
keeps fonts open to use them again. A text has to be measured with the same
settings that it is rendered with, and the settings of one label must not
change another label.
"""

from itertools import count

import pytest

from kivy.tests.text_common import font_path

_text_sdl3 = pytest.importorskip(
    "kivy.core.text._text_sdl3",
    reason="the sdl3 text provider is not available",
)

ARABIC = (
    "\u0645\u0631\u062d\u0628\u0627 "
    "\u0628\u0627\u0644\u0639\u0627\u0644\u0645")
KERNED = "AVAVAV To Ty"

_sizes = count(1)


@pytest.fixture
def font_size():
    """A size that no font was opened with yet."""
    return 37 + next(_sizes) / 1000


def make(font_size, **options):
    from kivy.core.text import LabelBase

    label_class = LabelBase.get_provider_class("sdl3")
    if label_class is None:
        pytest.skip("sdl3 text provider is not available")
    # the font has no kerning for other scripts
    options.setdefault("font_script_name", "Latn")
    return label_class(
        text="x", font_name=font_path("DejaVuSans.ttf"), font_size=font_size,
        **options)


def render(label, text):
    _text_sdl3._SurfaceContainer(10, 10).render(label, text, 0, 0)


@pytest.mark.parametrize("text", [ARABIC, KERNED], ids=["arabic", "kerned"])
@pytest.mark.parametrize("options", [
    {},
    {"font_script_name": "Arab", "font_direction": "rtl"},
    {"font_direction": "ttb"},
    {"font_kerning": False},
    {"font_hinting": None},
    {"font_hinting": "light"},
    {"font_hinting": "mono"},
], ids=str)
def test_rendering_does_not_change_the_measured_size(
        font_size, text, options):
    label = make(font_size, **options)
    measured = label.get_extents(text)
    # Another text, as SDL3_ttf remembers the layout of the last few texts.
    render(label, "x")
    assert label.get_extents(text) == measured
    render(label, text)
    assert label.get_extents(text) == measured
    assert make(font_size, **options).get_extents(text) == measured


@pytest.mark.parametrize("text, options", [
    (ARABIC, {"font_script_name": "Arab", "font_direction": "rtl"}),
    (KERNED, {"font_direction": "ttb"}),
    (KERNED, {"font_kerning": False}),
], ids=["script", "direction", "kerning"])
def test_labels_do_not_change_each_others_settings(font_size, text, options):
    default = make(font_size)
    other = make(font_size, **options)
    default_size = default.get_extents(text)
    render(default, text)
    other_size = other.get_extents(text)
    render(other, text)

    assert other_size != default_size
    assert default.get_extents(text) == default_size
    assert other.get_extents(text) == other_size
