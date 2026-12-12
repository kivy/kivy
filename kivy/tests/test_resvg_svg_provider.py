import pytest


@pytest.fixture
def provider():
    pytest.importorskip('resvg_py')
    pytest.importorskip('PIL')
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
    ('width="50%" height="25%"', (2, 1)),
    ('width="40" height="25%"', (40, 20)),
    ('width="10em" height="80" style="font-size:24px"', (240, 80)),
])
def test_document_size_from_bounded_probe(provider, attributes, size):
    assert provider.load_data(svg(
        attributes, '<rect width="40" height="20"/>'))
    assert provider.get_document_size() == pytest.approx(size, rel=0.002)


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


def test_current_color(provider):
    assert provider.load_data(svg(
        'width="4" height="4"',
        '<rect width="4" height="4" fill="currentColor"/>'))
    assert provider.render(4, 4, current_color=(0, 1, 0, 1))[:4] == bytes(
        (0, 255, 0, 255))


def test_render_centers_padding(provider):
    from PIL import Image

    assert provider.load_data(svg(
        'width="10em" height="5em"', '<rect width="100%" height="100%"/>'))
    image = Image.frombytes('RGBA', (16, 16), provider.render(16, 16))
    assert image.getbbox() == (0, 4, 16, 12)


def test_render_ignores_pillow_limit_for_generated_png(provider, monkeypatch):
    from PIL import Image

    assert provider.load_data(svg(
        'width="4" height="4"', '<rect width="4" height="4"/>'))
    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 4)
    assert provider.render(4, 4) == bytes((0, 0, 0, 255)) * 16
    assert Image.MAX_IMAGE_PIXELS == 4
