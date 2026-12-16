from io import BytesIO
import os
import subprocess
import sys

import pytest


PanicException = type('PanicException', (BaseException,),
                      {'__module__': 'pyo3_runtime'})


@pytest.fixture
def resvg():
    pytest.importorskip('resvg_py')
    pytest.importorskip('PIL')


@pytest.fixture
def provider(resvg):
    from kivy.core.svg.svg_resvg import SvgProviderResvg
    return SvgProviderResvg()


def svg(attributes, content=''):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}>'
        f'{content}</svg>'
    )


@pytest.mark.parametrize(('attributes', 'size'), [
    ('width="1in" height="72pt"', (96, 96)),
    ('width="1IN" height="72PT"', (96, 96)),
    ('width="10em" height="5em"', (160, 80)),
    ('width="10EX" height="5em" font-size="24"', (120, 120)),
    ('viewBox="0 0 20 10"', (20, 10)),
    ('width="40" viewBox="0 0 20 10"', (40, 20)),
])
def test_document_size(provider, attributes, size):
    assert provider.load_data(svg(attributes))
    assert provider.get_document_size() == size


@pytest.mark.parametrize(('attributes', 'size'), [
    ('width="50%" height="25%"', (1024, 512)),
    ('width="40" height="25%"', (40, 20)),
    ('width="10em" height="80" style="font-size:24px"', (240, 80)),
])
def test_document_size_from_bounded_probe(provider, attributes, size, monkeypatch):
    from kivy.config import Config

    monkeypatch.setitem(Config['svg'], 'default_size', '512')
    assert provider.load_data(svg(
        attributes, '<rect width="40" height="20"/>'))
    assert provider.get_document_size() == pytest.approx(size, rel=0.002)


def test_document_size_with_stylesheet_font_size(provider):
    assert provider.load_data(svg(
        'width="10em" height="80"',
        '<style>svg{font-size:24px}</style><rect width="40" height="20"/>'))
    assert provider.get_document_size() == pytest.approx((240, 80), rel=0.002)


def test_non_utf8_svg(provider):
    markup = '<?xml version="1.0" encoding="iso-8859-1"?>' + svg(
        'width="10" height="10"', '<g id="café"/>')
    assert provider.load_data(markup.encode('iso-8859-1'))
    assert provider.get_element_ids() == ['café']


@pytest.mark.parametrize('style', ['', 'style="fill:red"'])
def test_element_overrides(provider, style):
    assert provider.load_data(svg(
        'width="4" height="4"',
        f'<rect id="layer" width="4" height="4" {style}/>'))
    render = provider.render
    assert render(4, 4)[3] == 255
    assert render(4, 4, element_overrides={'layer': {'visible': False}})[3] == 0
    assert render(4, 4, element_overrides={'layer': {'opacity': 0.5}})[3] == 128
    assert render(4, 4)[3] == 255


@pytest.mark.parametrize(
    'spelling', ['currentColor', 'currentcolor', 'CURRENTCOLOR'])
def test_current_color(provider, spelling):
    assert provider.load_data(svg(
        'width="4" height="4"',
        f'<rect width="4" height="4" fill="{spelling}"/>'))
    assert provider.render(4, 4, current_color=(0, 1, 0, 1))[:4] == bytes(
        (0, 255, 0, 255))


@pytest.mark.parametrize(('language', 'color'), [
    ('en', (255, 0, 0, 255)),
    ('en-GB', (255, 0, 0, 255)),
    ('en-US', (255, 0, 0, 255)),
    ('fr', (0, 0, 255, 255)),
])
def test_system_language(provider, language, color, monkeypatch):
    from kivy.core.svg import svg_resvg

    languages = []
    rasterize = svg_resvg.svg_to_bytes

    def capture_languages(**kwargs):
        languages.append(tuple(kwargs.get('languages', ())))
        return rasterize(**kwargs)

    monkeypatch.setattr(svg_resvg, 'svg_to_bytes', capture_languages)
    assert provider.load_data(svg(
        'width="4" height="4"',
        '<switch>'
        f'<rect width="4" height="4" systemLanguage="{language}" fill="red"/>'
        '<rect width="4" height="4" fill="blue"/>'
        '</switch>'))
    assert provider.render(4, 4) == bytes(color) * 16
    assert languages == [('en',), ('en',)]


def test_current_color_keeps_override_ids_containing_token(provider):
    assert provider.load_data(svg(
        'width="4" height="4"',
        '<rect id="currentColorFill" width="4" height="4" '
        'fill="currentColor"/>'))
    rgba = provider.render(
        4, 4, current_color=(1, 0, 0, 1),
        element_overrides={'currentColorFill': {'visible': False}})
    assert rgba[3] == 0


def test_render_centers_padding(provider):
    from PIL import Image

    assert provider.load_data(svg(
        'width="10em" height="5em"', '<rect width="100%" height="100%"/>'))
    image = Image.frombytes('RGBA', (16, 16), provider.render(16, 16))
    assert image.getbbox() == (0, 4, 16, 12)


@pytest.mark.parametrize('error_type', [
    RuntimeError,
    PanicException,
])
def test_render_returns_none_on_unexpected_error(provider, monkeypatch, error_type):
    import kivy.core.svg.svg_resvg as svg_resvg

    assert provider.load_data(svg('width="4" height="4"'))

    def fail(**kwargs):
        raise error_type('pixmap allocation failed')

    monkeypatch.setattr(svg_resvg, 'svg_to_bytes', fail)
    assert provider.render(4, 4) is None


def test_render_resizes_off_by_one_fit(provider, monkeypatch):
    from PIL import Image
    import kivy.core.svg.svg_resvg as svg_resvg

    assert provider.load_data(svg('width="4" height="4"'))
    png = BytesIO()
    Image.new('RGBA', (4, 3), (255, 0, 0, 255)).save(png, 'PNG')
    monkeypatch.setattr(svg_resvg, 'svg_to_bytes', lambda **kwargs: png.getvalue())
    assert provider.render(4, 4) == bytes((255, 0, 0, 255)) * 16


def test_render_ignores_pillow_limit_for_generated_png(provider, monkeypatch):
    from PIL import Image

    assert provider.load_data(svg(
        'width="4" height="4"', '<rect width="4" height="4"/>'))
    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 4)
    assert provider.render(4, 4) == bytes((0, 0, 0, 255)) * 16
    assert Image.MAX_IMAGE_PIXELS == 4


def test_load_resolves_relative_image(provider, tmp_path):
    from PIL import Image

    Image.new('RGBA', (4, 4), 'red').save(tmp_path / 'tile.png')
    source = tmp_path / 'icon.svg'
    source.write_text(svg(
        'width="4" height="4"',
        '<image xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xlink:href="tile.png" width="4" height="4"/>'), encoding='utf-8')
    assert provider.load(source)
    assert provider.render(4, 4) == bytes((255, 0, 0, 255)) * 16


def test_image_loader_uri_size(resvg, tmp_path):
    from kivy.core.image import ImageLoader

    source = tmp_path / 'icon.svg'
    source.write_text(svg('width="10em" height="5em"'), encoding='utf-8')
    image = ImageLoader.load(
        f'@image_provider:resvg_svg[size=128]({source.as_posix()})',
        _lazy=False)
    assert image.size == (256, 128)


def test_core_image_loads_svg_from_memory(resvg):
    from kivy.core.image import Image as CoreImage

    source = svg('width="50%" height="25%"', '<rect width="40" height="20"/>')
    image = CoreImage(
        BytesIO(source.encode()), ext='svg', image_provider='resvg_svg')
    assert image.width > image.height > 0
    assert image.width / image.height == 2


@pytest.mark.parametrize('failure', ['load', 'render'])
def test_image_loader_raises_value_error(resvg, monkeypatch, failure):
    from kivy.core.image.img_resvg_svg import ImageLoaderResvgSvg
    from kivy.core.svg.svg_resvg import SvgProviderResvg

    source = b'invalid SVG'
    message = 'Unable to load SVG'
    if failure == 'render':
        source = svg('width="4" height="4"').encode()
        monkeypatch.setattr(SvgProviderResvg, 'render', lambda *args: None)
        message = 'Unable to rasterize SVG'
    with pytest.raises(ValueError, match=message):
        ImageLoaderResvgSvg(
            '__inline__', inline=True, rawdata=BytesIO(source))


def test_resvg_image_import_respects_disabled_svg_provider(resvg):
    # A fresh interpreter keeps both categories' registries isolated.
    env = dict(os.environ, KIVY_SVG='thorvg', KIVY_IMAGE='resvg_svg',
               KIVY_NO_ARGS='1')
    env.pop('KIVY_DOC', None)
    script = '''
from kivy.core.image import ImageLoader
from kivy.core.svg import SvgLoader

assert any(loader._provider_name == 'resvg_svg' for loader in ImageLoader.loaders)
assert all(provider._provider_name != 'resvg' for provider in SvgLoader.providers)
'''
    subprocess.run([sys.executable, '-c', script], env=env, check=True)


def test_core_image_falls_back_to_resvg_from_memory(resvg, monkeypatch):
    pytest.importorskip('kivy.lib.thorvg._thorvg')
    from kivy.core.image import Image as CoreImage, ImageLoader
    from kivy.core.image.img_resvg_svg import ImageLoaderResvgSvg
    from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg

    monkeypatch.setattr(
        ImageLoader, 'loaders', [ImageLoaderThorvgSvg, ImageLoaderResvgSvg])
    # ThorVG rejects UTF-16 SVG after reading the stream.
    source = svg('width="8" height="4"', '<rect width="8" height="4"/>')
    image = CoreImage(BytesIO(source.encode('utf-16')), ext='svg')
    assert isinstance(image.image, ImageLoaderResvgSvg)
    assert image.width == 2 * image.height > 0


def test_load_returns_false_on_panic(provider, monkeypatch):
    import kivy.core.svg.svg_resvg as svg_resvg

    def fail(**kwargs):
        raise PanicException('parse panicked')

    monkeypatch.setattr(svg_resvg, 'svg_to_bytes', fail)
    assert not provider.load_data(svg('width="4" height="4"'))


@pytest.mark.parametrize(('attributes', 'size'), [
    ('width="40" height="50%" viewBox="0 0 20 10"', (40, 5)),
    ('width="50%" height="40" viewBox="0 0 20 10"', (10, 40)),
    ('width="40" height="100%" viewBox="0 0 20 10"', (40, 10)),
    ('width="50%" height="50%" viewBox="0 0 20 10"', (10, 5)),
])
def test_document_size_resolves_percentages_against_viewbox(
        provider, attributes, size):
    assert provider.load_data(
        svg(attributes, '<rect width="20" height="10"/>'))
    assert provider.get_document_size() == size


@pytest.mark.parametrize('side', [49, 98])
def test_apply_min_raster_size_reaches_minimum(side):
    from kivy.core.image import _apply_min_raster_size

    assert _apply_min_raster_size(side, side, 128) == (128, 128)


def _render_text(family):
    from kivy.core.svg.svg_resvg import SvgProviderResvg

    attribute = '' if family is None else f' font-family="{family}"'
    provider = SvgProviderResvg()
    assert provider.load_data(svg(
        'width="200" height="60"',
        f'<text x="5" y="40" font-size="32"{attribute}>Hello</text>'))
    return bytes(provider.render(200, 60))


@pytest.mark.parametrize('family', [
    None, 'serif', 'sans-serif', 'monospace', 'cursive', 'fantasy',
    'Font Never Installed'])
def test_generic_and_missing_families_draw_fallback_font(resvg, family):
    # resvg's generic families default to Times New Roman and Arial, which
    # most Linux systems lack, so text drew nothing there.
    pixels = _render_text(family)
    assert any(pixels[3::4]), 'text drew nothing'
    assert pixels == _render_text('DejaVu Sans')


@pytest.mark.parametrize('family', [
    'Arial', 'Times New Roman', 'Courier New', 'Helvetica', 'Liberation Sans',
    'DejaVu Serif'])
def test_system_fonts_are_not_used(resvg, family):
    # As with ThorVG, a font installed on the system but not registered
    # draws in the fallback font, so text looks the same on every device.
    # Each family is installed on some platform: Arial on Windows and
    # macOS, Liberation Sans and DejaVu Serif on many Linux systems.
    assert _render_text(family) == _render_text('DejaVu Sans')


def test_fallback_font_comes_before_registered_fonts(resvg, monkeypatch):
    from kivy.core.svg import svg_resvg

    monkeypatch.setattr(
        svg_resvg, '_registered_font_files', lambda: ('registered.ttf',))
    options = svg_resvg._font_options()
    assert options['font_files'] == [
        svg_resvg._FALLBACK_FONT_FILE, 'registered.ttf']
    assert os.path.exists(svg_resvg._FALLBACK_FONT_FILE)
    assert options['sans_serif_family'] == 'DejaVu Sans'
    assert options['skip_system_fonts'] is True


def test_image_loader_clamps_to_max_size(resvg, monkeypatch, tmp_path):
    from kivy.config import Config
    from kivy.core.image import ImageLoader, img_resvg_svg

    monkeypatch.setitem(Config['svg'], 'max_size', '256')
    messages = []
    monkeypatch.setattr(
        img_resvg_svg.Logger, 'debug',
        lambda msg, *args: messages.append(msg % args if args else msg),
    )

    huge = tmp_path / 'huge.svg'
    huge.write_text(svg('width="100000" height="50000"'), encoding='utf-8')
    image = ImageLoader.load(
        f'@image_provider:resvg_svg({huge.as_posix()})', _lazy=False)
    assert image.size == (256, 128)

    small = tmp_path / 'small.svg'
    small.write_text(svg('width="24" height="24"'), encoding='utf-8')
    image2 = ImageLoader.load(
        f'@image_provider:resvg_svg[size=512]({small.as_posix()})',
        _lazy=False)
    assert image2.size == (256, 256)
    assert any('max_size' in m for m in messages)


def test_image_loader_logs_cap_below_max_size(resvg, monkeypatch, tmp_path):
    # The floor applies to the shorter side, so a [size=N] smaller than the
    # cap can still be capped, and that has to be visible in the log too.
    from kivy.config import Config
    from kivy.core.image import ImageLoader, img_resvg_svg

    monkeypatch.setitem(Config['svg'], 'max_size', '512')
    messages = []
    monkeypatch.setattr(
        img_resvg_svg.Logger, 'debug',
        lambda msg, *args: messages.append(msg % args if args else msg),
    )

    wide = tmp_path / 'wide.svg'
    wide.write_text(svg('width="72" height="24"'), encoding='utf-8')
    image = ImageLoader.load(
        f'@image_provider:resvg_svg[size=2048]({wide.as_posix()})',
        _lazy=False)
    assert image.size == (512, 171)
    assert any('capped' in m for m in messages)
