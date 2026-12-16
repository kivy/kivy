'''Optional SVG provider backed by resvg-py.'''

from copy import deepcopy
from io import BytesIO
from math import isfinite
from os import environ
from os.path import exists, join
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from PIL import Image
from PIL.PngImagePlugin import PngImageFile
from resvg_py import svg_to_bytes

from kivy import kivy_data_dir, kivy_options
from kivy.config import Config
from kivy.core.svg import (
    SvgLoader, SvgProviderBase, _apply_current_color,
    _registered_font_files)
from kivy.logger import Logger


_SVG_NAMESPACE = '{http://www.w3.org/2000/svg}'
_DPI = 96
_DEFAULT_LANGUAGES = ('en',)
_LENGTH_UNITS = {
    '': 1,
    'px': 1,
    'in': _DPI,
    'cm': _DPI / 2.54,
    'mm': _DPI / 25.4,
    'pt': _DPI / 72,
    'pc': _DPI / 6,
}
# SVG lengths accept a decimal or scientific notation with an optional unit.
# Percentages depend on the viewport and are resolved by the raster probe.
_LENGTH = re.compile(
    r'(?P<number>[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)'
    r'(?P<unit>[a-z]*)',
    re.ASCII | re.IGNORECASE,
)

# resvg's generic families default to Windows fonts (Times New Roman, Arial),
# which most other systems lack, and then text draws nothing. Point them, and
# families resvg cannot find, at Kivy's bundled DejaVu Sans, the fallback
# font the ThorVG provider uses for them on every platform. System fonts are
# skipped, as ThorVG does: a font an app does not ship would draw on the
# developer's machine and change on a device without it.
_FALLBACK_FONT_FILE = join(kivy_data_dir, 'fonts', 'DejaVuSans.ttf')
_FALLBACK_FONT_FAMILY = 'DejaVu Sans'
_FAMILY_OPTIONS = {
    name: _FALLBACK_FONT_FAMILY for name in (
        'font_family', 'serif_family', 'sans_serif_family', 'cursive_family',
        'fantasy_family', 'monospace_family')}
if not exists(_FALLBACK_FONT_FILE):
    Logger.warning(
        f'SvgResvg: fallback font {_FALLBACK_FONT_FILE!r} not found; text in '
        f'generic or missing font families may draw nothing')


def _font_options():
    # The fallback font first, then fonts registered with register_font().
    return dict(
        _FAMILY_OPTIONS, skip_system_fonts=True,
        font_files=[_FALLBACK_FONT_FILE, *_registered_font_files()])


def _length(value, font_size=0):
    match = _LENGTH.fullmatch(value.strip())
    if match is None:
        return 0.0
    unit = match['unit'].lower()
    if unit == 'em':
        scale = font_size
    elif unit == 'ex':
        scale = font_size / 2
    else:
        scale = _LENGTH_UNITS.get(unit, 0)
    pixels = float(match['number']) * scale
    return pixels if isfinite(pixels) and pixels > 0 else 0.0


def _percent(value, reference):
    if not value.endswith('%'):
        return 0.0
    try:
        pixels = float(value[:-1]) * reference / 100
    except ValueError:
        return 0.0
    return pixels if isfinite(pixels) and pixels > 0 else 0.0


def _is_resvg_panic(exc):
    # PyO3 exposes unwinding Rust panics as a non-importable type.
    error_type = type(exc)
    return (error_type.__module__, error_type.__name__) == (
        'pyo3_runtime', 'PanicException')


def _document_size(root):
    # resvg-py's public API only exposes dimensions after rasterization.
    # Read SVG metadata without allocating a pixmap at the intrinsic size.
    # A stylesheet or inline style can change the root's font size.
    font_size = _length(root.get('font-size', '16px'), 16)
    if (root.get('style') or
            root.find(f'.//{_SVG_NAMESPACE}style') is not None):
        font_size = 0
    dimensions = [root.get(name, '').strip() for name in ('width', 'height')]
    width, height = (_length(value, font_size) for value in dimensions)
    if not font_size and any(
            value.lower().endswith(('em', 'ex')) for value in dimensions):
        return width, height

    viewbox = root.get('viewBox', '').replace(',', ' ').split()
    if len(viewbox) == 4:
        vw, vh = map(_length, viewbox[2:])
        if vw and vh:
            # resvg resolves a percentage on the root against the viewBox.
            width = width or _percent(dimensions[0], vw)
            height = height or _percent(dimensions[1], vh)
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
            if root.tag != f'{_SVG_NAMESPACE}svg':
                return False
            if isinstance(data, str):
                markup = data
            else:
                markup = bytes(data).decode('utf-8-sig', errors='replace')
                if '\ufffd' in markup or '\0' in markup:
                    markup = ET.tostring(root, encoding='unicode')
            # resvg's length parser expects lowercase unit suffixes.
            normalized = False
            for name in ('width', 'height', 'font-size'):
                value = root.get(name, '').strip()
                match = _LENGTH.fullmatch(value)
                if match and match['unit'] != match['unit'].lower():
                    root.set(name, match['number'] + match['unit'].lower())
                    normalized = True
            if normalized:
                markup = ET.tostring(root, encoding='unicode')

            width, height = _document_size(root)
            probe_size = 1 if width and height else 1024
            # If the dimensions are resolved, only check that resvg can
            # parse the document. Otherwise, text can affect the measured
            # aspect ratio, so use the same fonts as the final render.
            png = svg_to_bytes(
                svg_string=markup, width=probe_size, height=probe_size, dpi=_DPI,
                resources_dir=resources_dir, languages=_DEFAULT_LANGUAGES,
                **_font_options())
            if probe_size != 1:
                with PngImageFile(BytesIO(png)) as image:
                    probe_width, probe_height = image.size
                # The probe measures the ratio. Use a known dimension as the
                # scale, or use the configured size for the shorter side.
                default = Config.getdefaultint('svg', 'default_size', 512)
                scale = (width / probe_width if width else
                         height / probe_height if height else
                         default / min(probe_width, probe_height))
                width, height = probe_width * scale, probe_height * scale
        except (ET.ParseError, LookupError, OSError, SyntaxError, TypeError,
                ValueError) as exc:
            Logger.debug(f'SvgResvg: cannot load SVG: {exc}')
            return False
        except BaseException as exc:
            if not _is_resvg_panic(exc):
                raise
            Logger.debug(f'SvgResvg: cannot load SVG: {exc}')
            return False

        self._document = markup, root, resources_dir
        self._size = width, height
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
            markup = _apply_current_color(markup, current_color)

        try:
            png = svg_to_bytes(
                svg_string=markup, width=width, height=height, dpi=_DPI,
                resources_dir=resources_dir, languages=_DEFAULT_LANGUAGES,
                **_font_options())
            # resvg generated this PNG within the requested raster bounds.
            # The PNG decoder can open it without Image.open's global limit.
            with PngImageFile(BytesIO(png)) as image:
                rgba = image if image.mode == 'RGBA' else image.convert('RGBA')
                rgba.load()
            if rgba.size != (width, height):
                # resvg fits the document inside the requested dimensions.
                if (abs(rgba.width - width) <= 1 and
                        abs(rgba.height - height) <= 1):
                    rgba = rgba.resize((width, height), Image.Resampling.LANCZOS)
                else:
                    canvas = Image.new('RGBA', (width, height))
                    offset = ((width - rgba.width) // 2,
                              (height - rgba.height) // 2)
                    canvas.paste(rgba, offset)
                    rgba = canvas
            return rgba.tobytes()
        except BaseException as exc:
            if not isinstance(exc, Exception) and not _is_resvg_panic(exc):
                raise
            Logger.debug(f'SvgResvg: cannot render SVG: {exc}')
            return None


# The image provider also imports this module when resvg is disabled for SVG
# widgets, so respect the SVG category's provider settings here.
if 'resvg' in kivy_options['svg'] and 'KIVY_DOC' not in environ:
    SvgLoader.register(SvgProviderResvg)
