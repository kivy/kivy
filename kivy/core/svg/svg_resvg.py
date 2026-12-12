'''Optional SVG provider backed by resvg-py.'''

from copy import deepcopy
from io import BytesIO
from math import isfinite
from os import environ
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from PIL import Image
from PIL.PngImagePlugin import PngImageFile
from resvg_py import svg_to_bytes

from kivy import kivy_options
from kivy.core.svg import SvgLoader, SvgProviderBase
from kivy.logger import Logger


_SVG = '{http://www.w3.org/2000/svg}svg'
_LENGTH_UNITS = {
    '': 1, 'px': 1, 'in': 96, 'cm': 96 / 2.54, 'mm': 96 / 25.4,
    'pt': 96 / 72, 'pc': 16,
}
_LENGTH = re.compile(r'([+-]?(?:\d*\.\d+|\d+\.?)(?:[eE][+-]?\d+)?)([a-z]*)')


def _length(value):
    match = _LENGTH.fullmatch(value.strip())
    if match is None or match[2] not in _LENGTH_UNITS:
        return 0.0
    pixels = float(match[1]) * _LENGTH_UNITS[match[2]]
    return pixels if isfinite(pixels) and pixels > 0 else 0.0


def _document_size(root):
    # resvg-py's public API only exposes dimensions after rasterization.
    # Read SVG metadata without allocating a pixmap at the intrinsic size.
    width = _length(root.get('width', ''))
    height = _length(root.get('height', ''))
    viewbox = root.get('viewBox', '').replace(',', ' ').split()
    if len(viewbox) == 4:
        vw, vh = map(_length, viewbox[2:])
        if vw and vh:
            if width:
                return width, height or width * vh / vw
            if height:
                return height * vw / vh, height
            return vw, vh
    return width, height


class SvgProviderResvg(SvgProviderBase):
    '''Load SVG data and decode resvg-py's PNG renders to straight-alpha RGBA.'''

    _provider_name = 'resvg'

    def __init__(self):
        self._document = None

    def load(self, source):
        try:
            path = Path(source)
            return self._load(path.read_bytes(), str(path.absolute().parent))
        except OSError as exc:
            Logger.debug(f'SvgResvg: cannot read {source!r}: {exc}')
            return False

    def load_data(self, data, mimetype='svg'):
        return self._load(data, None)

    def _load(self, data, resources_dir):
        try:
            root = ET.fromstring(data)
            if root.tag != _SVG:
                return False
            if isinstance(data, str):
                markup = data
            else:
                markup = bytes(data).decode('utf-8-sig', errors='replace')
                if '\ufffd' in markup or '\0' in markup:
                    markup = ET.tostring(root, encoding='unicode')
            # Reject documents resvg cannot parse before SvgLoader selects
            # this provider. The discarded render does not need system fonts.
            svg_to_bytes(
                svg_string=markup, width=1, height=1, dpi=96,
                resources_dir=resources_dir, skip_system_fonts=True)
        except (ET.ParseError, LookupError, TypeError, ValueError) as exc:
            Logger.debug(f'SvgResvg: cannot load SVG: {exc}')
            return False

        self._document = markup, root, resources_dir
        self._size = _document_size(root)
        self._element_ids = [element_id for element in root.iter()
                             if (element_id := element.get('id'))]
        return True

    def get_document_size(self):
        return self._size if self._document else (0.0, 0.0)

    def get_element_ids(self):
        if self._document is None:
            return []
        return list(self._element_ids)

    def render(self, width, height, current_color=None, element_overrides=None):
        if self._document is None or width <= 0 or height <= 0:
            return None

        markup, root, resources_dir = self._document
        if element_overrides:
            root = deepcopy(root)
            for element in root.iter():
                override = element_overrides.get(element.get('id'))
                if override is None:
                    continue
                opacity = override.get('opacity', 1.0)
                if not override.get('visible', True):
                    opacity = 0
                opacity = max(0, min(1, opacity))
                style = element.get('style', '')
                declaration = f'opacity:{opacity} !important'
                element.set(
                    'style', f'{style};{declaration}' if style.strip()
                    else declaration)
            markup = ET.tostring(root, encoding='unicode')

        if current_color is not None:
            r, g, b = (int(c * 255) for c in current_color[:3])
            markup = markup.replace('currentColor', f'#{r:02x}{g:02x}{b:02x}')

        try:
            png = svg_to_bytes(
                svg_string=markup, width=width, height=height, dpi=96,
                resources_dir=resources_dir)
            # resvg generated this PNG within the requested raster bounds.
            # The PNG decoder can open it without Image.open's global limit.
            with PngImageFile(BytesIO(png)) as image:
                rgba = image if image.mode == 'RGBA' else image.convert('RGBA')
                rgba.load()
            if rgba.size != (width, height):
                # resvg fits the document inside the requested dimensions.
                # Center the result in a canvas matching the texture size.
                canvas = Image.new('RGBA', (width, height))
                offset = ((width - rgba.width) // 2,
                          (height - rgba.height) // 2)
                canvas.paste(rgba, offset)
                rgba = canvas
            return rgba.tobytes()
        except (OSError, OverflowError, SyntaxError, ValueError) as exc:
            Logger.debug(f'SvgResvg: cannot render SVG: {exc}')
            return None


# The image provider also imports this module when resvg is disabled for SVG
# widgets, so respect the SVG category's provider settings here.
if 'resvg' in kivy_options['svg'] and 'KIVY_DOC' not in environ:
    SvgLoader.register(SvgProviderResvg)
