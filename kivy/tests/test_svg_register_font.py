'''
Tests for :func:`kivy.core.svg.register_font` and the font name reader it
uses.

Registered fonts last for the whole process, so these tests only register
Kivy's bundled fonts, and only check text in families that no other test
uses.
'''

import json
import os

import pytest

from kivy import kivy_data_dir


def _font_path(name):
    return os.path.join(kivy_data_dir, 'fonts', name)


def _read(name):
    with open(_font_path(name), 'rb') as f:
        return f.read()


# ---- font name reader ----------------------------------------------------


@pytest.mark.parametrize('filename, names', [
    ('DejaVuSans.ttf', ('DejaVu Sans', 'DejaVuSans')),
    ('Roboto-Regular.ttf', ('Roboto', 'Roboto-Regular')),
    ('Roboto-BoldItalic.ttf', ('Roboto', 'Roboto-BoldItalic')),
    ('RobotoMono-Regular.ttf', ('Roboto Mono', 'RobotoMono-Regular')),
])
def test_read_font_names(filename, names):
    from kivy.core.svg._font_names import read_font_names
    assert read_font_names(_read(filename)) == names


@pytest.mark.parametrize('data, message', [
    (b'ttcf' + bytes(32), 'collections'),
    (b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'not a TrueType'),
    (b'', 'not a TrueType'),
])
def test_read_font_names_rejects_other_data(data, message):
    from kivy.core.svg._font_names import read_font_names
    with pytest.raises(ValueError, match=message):
        read_font_names(data)


def test_read_font_names_rejects_truncated_font():
    from kivy.core.svg._font_names import read_font_names
    with pytest.raises(ValueError, match='truncated'):
        read_font_names(_read('DejaVuSans.ttf')[:100])


# ---- register_font -------------------------------------------------------


def test_register_font_returns_family_name():
    from kivy.core.svg import register_font, _registered_font_files
    path = _font_path('RobotoMono-Regular.ttf')
    assert register_font(path) == 'Roboto Mono'
    # Registering it again changes nothing.
    count = len(_registered_font_files())
    assert register_font(path) == 'Roboto Mono'
    assert len(_registered_font_files()) == count
    assert os.path.abspath(path) in _registered_font_files()


def test_register_font_resolves_kivy_resources():
    from kivy.core.svg import register_font, _registered_font_files
    assert register_font('data/fonts/RobotoMono-Regular.ttf') == 'Roboto Mono'
    path = os.path.abspath(_font_path('RobotoMono-Regular.ttf'))
    assert _registered_font_files().count(path) == 1


def test_register_font_missing_file():
    from kivy.core.svg import register_font
    with pytest.raises(IOError):
        register_font('definitely/does/not/exist.ttf')


def test_register_font_rejects_non_font(tmp_path):
    from kivy.core.svg import register_font, _registered_font_files
    path = tmp_path / 'not-a-font.ttf'
    path.write_bytes(b'not a font')
    with pytest.raises(ValueError):
        register_font(path)
    assert str(path) not in _registered_font_files()


# ---- providers -----------------------------------------------------------


def _svg_text(family):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60">'
            '<text x="5" y="40" font-size="32" font-family="{}">Hello</text>'
            '</svg>').format(family).encode()


def test_thorvg_svg_draws_registered_font():
    # svg_thorvg imports without the binding, then loads nothing.
    pytest.importorskip('kivy.lib.thorvg')
    svg_thorvg = pytest.importorskip('kivy.core.svg.svg_thorvg')
    from kivy.core.svg import register_font

    def render(family):
        provider = svg_thorvg.SvgProviderThorvg()
        assert provider.load_data(_svg_text(family))
        return bytes(provider.render(200, 60))

    family = register_font(_font_path('RobotoMono-Regular.ttf'))
    pixels = render(family)
    assert any(pixels[3::4])
    # An unregistered family draws in the fallback font instead.
    assert pixels != render('Font Never Registered')


def _lottie_text(font_name):
    return json.dumps({
        'v': '5.7.1', 'fr': 30, 'ip': 0, 'op': 60, 'w': 200, 'h': 60,
        'nm': 't', 'ddd': 0, 'assets': [],
        'fonts': {'list': [{'fName': font_name, 'fFamily': 'Unused',
                            'fStyle': 'Regular', 'ascent': 75}]},
        'layers': [{
            'ddd': 0, 'ind': 1, 'ty': 5, 'nm': 'text', 'sr': 1,
            'ks': {'o': {'a': 0, 'k': 100}, 'r': {'a': 0, 'k': 0},
                   'p': {'a': 0, 'k': [5, 40, 0]},
                   'a': {'a': 0, 'k': [0, 0, 0]},
                   's': {'a': 0, 'k': [100, 100, 100]}},
            'ao': 0, 'ip': 0, 'op': 60, 'st': 0, 'bm': 0,
            't': {'d': {'k': [{'s': {'s': 32, 'f': font_name, 't': 'Hello',
                                     'j': 0, 'tr': 0, 'lh': 38, 'ls': 0,
                                     'fc': [0, 0, 0]},
                               't': 0}]},
                  'p': {}, 'm': {'g': 1, 'a': {'a': 0, 'k': [0, 0]}},
                  'a': []}}]}).encode()


def test_thorvg_lottie_draws_registered_font_by_postscript_name():
    tvg = pytest.importorskip('kivy.lib.thorvg')
    from kivy.core.svg import register_font

    def render(font_name):
        anim = tvg.LottieAnimation()
        picture = anim.get_picture()
        assert picture.load_data(_lottie_text(font_name), 'lottie') \
            == tvg.Result.SUCCESS
        canvas = tvg.SwCanvas()
        canvas.set_target(200, 60)
        assert canvas.add(picture) == tvg.Result.SUCCESS
        assert canvas.draw(True) == tvg.Result.SUCCESS
        assert canvas.sync() == tvg.Result.SUCCESS
        return bytes(canvas)

    register_font(_font_path('RobotoMono-Regular.ttf'))
    pixels = render('RobotoMono-Regular')
    assert any(pixels[3::4])
    assert pixels != render('Font Never Registered')


def test_resvg_receives_registered_fonts(monkeypatch):
    svg_resvg = pytest.importorskip('kivy.core.svg.svg_resvg')
    from kivy.core.svg import register_font

    calls = []
    real_svg_to_bytes = svg_resvg.svg_to_bytes

    def recording_svg_to_bytes(**kwargs):
        calls.append(kwargs)
        return real_svg_to_bytes(**kwargs)

    monkeypatch.setattr(svg_resvg, 'svg_to_bytes', recording_svg_to_bytes)
    register_font(_font_path('RobotoMono-Regular.ttf'))
    provider = svg_resvg.SvgProviderResvg()
    assert provider.load_data(_svg_text('Roboto Mono'))
    pixels = bytes(provider.render(200, 60))
    assert any(pixels[3::4])
    path = os.path.abspath(_font_path('RobotoMono-Regular.ttf'))
    # Both the load-time probe and the render use the registered fonts.
    assert len(calls) == 2
    assert all(path in call['font_files'] for call in calls)
