'''
SVG
===

Core classes for loading and rendering SVG documents to rasterized textures.

The SVG provider system is **separate** from :mod:`kivy.core.image`. It uses a
stateful interface that separates document loading from rasterization, which
enables adaptive re-rasterization at different sizes without reloading the
document.

Providers register themselves at import time via :meth:`SvgLoader.register`.
The :class:`SvgLoader` registry tries each registered provider in priority
order when :meth:`SvgLoader.load` or :meth:`SvgLoader.load_data` is called.

This module is the backend used by :class:`~kivy.uix.svg.SvgWidget` and
:class:`~kivy.uix.svg.AsyncSvgWidget`.  Application code should use those
widgets rather than calling :class:`SvgLoader` directly.

Install ``kivy[resvg]`` to enable the optional resvg provider. Set
``KIVY_SVG=resvg,thorvg`` before importing Kivy to give resvg priority for
``SvgWidget`` and ``AsyncSvgWidget``.

:class:`~kivy.uix.image.Image` and ``CoreImage`` use the separate
``KIVY_IMAGE`` provider order. Place ``resvg_svg`` before ``thorvg_svg`` in
that list to give resvg priority, or use
``@image_provider:resvg_svg(icons/house.svg)`` for an individual image.

Fonts
-----

To draw text in a particular typeface, ship the font with the app and
register it with :func:`register_font`. Both SVG providers and the ThorVG
Lottie provider then use it wherever a document names its family::

    from kivy.core.svg import register_font

    register_font('fonts/Roboto-Regular.ttf')  # returns 'Roboto'

Both providers draw text only in registered fonts and Kivy's bundled
DejaVu Sans, the fallback font. Generic families (``serif``,
``sans-serif``, ``monospace``, ...), text with no family, and families that
have not been registered draw in DejaVu Sans, on every platform. Fonts
installed on the system are not used, so text looks the same on every
device: register the font, by path, to use one.

.. versionadded:: 3.0.0
'''

import re
from abc import ABC, abstractmethod
from os.path import abspath

from kivy.logger import Logger
from kivy.core import core_register_libs, get_provider_modules, make_provider_tuple
from kivy.core.svg._font_names import read_font_names
from kivy.resources import resource_find
from kivy.utils import path_to_str


# Match a whole ``currentColor`` keyword in any letter case.  The lookbehind
# and lookahead keep longer names (``currentColorFill``, ``currentColorÄ``)
# and ``#currentColor`` id references from matching.  The bytes pattern
# treats every non-ASCII byte as part of a name, because ``\w`` only matches
# ASCII word characters in bytes patterns.
_CURRENT_COLOR_RE_BYTES = re.compile(
    rb'(?<![\w#\x80-\xff-])currentcolor(?![\w\x80-\xff-])', re.IGNORECASE
)
_CURRENT_COLOR_RE_STR = re.compile(
    r'(?<![\w#-])currentcolor(?![\w-])', re.IGNORECASE
)


def _apply_current_color(svg, color_tuple):
    '''Replace each ``currentColor`` keyword in *svg* with a hex colour.

    Shared by every SVG provider so that ``current_color`` behaves the same
    whichever provider loaded the document.  See
    :meth:`SvgProviderBase.render` for the replacement rules.

    Ids and classes that merely contain the word (``currentColorFill``) are
    left untouched.  An id or class that is exactly ``currentColor`` cannot
    be told apart from the keyword and is replaced too.

    :param svg: SVG source.
    :type svg: bytes or str
    :param tuple color_tuple: ``(r, g, b[, a])`` floats 0.0-1.0.  The alpha
        component, if present, is ignored.
    :returns: The SVG source with each keyword replaced, of the same type as
        *svg*.
    '''
    r, g, b = (max(0, min(255, round(c * 255))) for c in color_tuple[:3])
    hex_color = f'#{r:02x}{g:02x}{b:02x}'
    if isinstance(svg, str):
        return _CURRENT_COLOR_RE_STR.sub(hex_color, svg)
    return _CURRENT_COLOR_RE_BYTES.sub(hex_color.encode('ascii'), svg)


class SvgProviderBase(ABC):
    '''Abstract base class for SVG providers.

    Subclasses must set :attr:`_provider_name` and implement all methods.
    The interface separates **loading** (parse the SVG document once) from
    **rendering** (rasterize to RGBA pixels at a requested size), so that a
    single loaded document can be re-rendered at different sizes or with
    different runtime overrides without re-parsing from disk.
    '''

    _provider_name = None
    '''Provider name used as a registry key.  Must be set by every subclass.'''

    @abstractmethod
    def load(self, source):
        '''Parse an SVG document from a file path.

        :param str source: Absolute path to the SVG file.
        :returns: ``True`` on success, ``False`` on failure.
        :rtype: bool
        '''

    @abstractmethod
    def load_data(self, data, mimetype='svg'):
        '''Parse an SVG document from raw bytes.

        :param bytes data: Raw SVG content.
        :param str mimetype: MIME type or extension hint (e.g. ``'svg'``).
        :returns: ``True`` on success, ``False`` on failure.
        :rtype: bool
        '''

    @abstractmethod
    def get_document_size(self):
        '''Return the intrinsic ``(width, height)`` of the SVG document.

        Derived from the SVG ``viewBox`` or ``width``/``height`` attributes.
        Returns ``(0.0, 0.0)`` if the document has not been loaded yet.

        :rtype: tuple[float, float]
        '''

    @abstractmethod
    def get_element_ids(self):
        '''Return all element ``id`` attribute values found in the document.

        The list is built once at load time by scanning the SVG XML.
        Returns an empty list if the document has not been loaded yet.

        :rtype: list[str]
        '''

    @abstractmethod
    def render(self, width, height, current_color=None, element_overrides=None):
        '''Rasterize the SVG to RGBA pixels at the given dimensions.

        :param int width: Render width in pixels.
        :param int height: Render height in pixels.
        :param current_color: Optional ``(r, g, b[, a])`` float tuple
            (values 0.0-1.0) providing the RGB colour for CSS
            ``currentColor``.  Each whole ``currentColor`` keyword in the
            SVG source is replaced, in any letter case (``currentcolor``,
            ``CURRENTCOLOR``).  Ids, classes and references that only
            contain the word (``currentColorFill``, ``#currentColor``) are
            left untouched; an id or class that is exactly
            ``currentColor`` is replaced too.  Per the SVG spec,
            ``currentColor`` is RGB only; the alpha component, if
            supplied, is ignored.  Components are rounded and clamped to
            0-255.
        :type current_color: tuple or None
        :param element_overrides: Optional ``dict`` mapping element ``id``
            strings to override dicts with optional keys:

            - ``'visible'`` (bool) - ``False`` forces opacity to 0.
            - ``'opacity'`` (float 0.0-1.0) - overrides SVG native opacity
              when the element is visible.

            Absent keys use SVG defaults.
        :type element_overrides: dict or None
        :returns: A buffer-protocol object exposing ``width * height * 4``
            bytes of raw RGBA pixels, or ``None`` on failure.

            Providers are allowed to return either a plain :class:`bytes`
            object or any other object that implements the Python buffer
            protocol (for example, a backend-native render target that
            avoids a pixel-buffer copy). Consumers that need an owned
            :class:`bytes` instance should wrap the return value in
            :func:`bytes` explicitly; consumers that call
            :meth:`kivy.graphics.texture.Texture.blit_buffer` can pass the
            return value through directly because ``blit_buffer`` accepts
            buffer-protocol objects and will not copy the pixels a second
            time.
        :rtype: buffer-protocol object (``bytes``, ``memoryview``,
            backend render target, ...) or ``None``
        '''


class SvgLoader:
    '''Registry and factory for SVG providers.

    Providers self-register at import time via :meth:`register`. Call
    :meth:`load` or :meth:`load_data` to obtain a loaded
    :class:`SvgProviderBase` instance.
    '''

    providers = []  # List of provider classes in priority order
    providers_by_name = {}  # O(1) lookup by lowercase name

    @staticmethod
    def register(provider_class):
        '''Register an SVG provider class.

        Called automatically at the bottom of each provider module.

        :param provider_class: A subclass of :class:`SvgProviderBase` with a
            non-``None`` ``_provider_name`` attribute.
        :raises ValueError: If ``_provider_name`` is not set.
        '''
        name = getattr(provider_class, '_provider_name', None)
        if name is None:
            raise ValueError(
                f'{provider_class.__name__} must define a _provider_name'
                ' class attribute'
            )
        SvgLoader.providers.append(provider_class)
        SvgLoader.providers_by_name[name.lower()] = provider_class
        Logger.debug(f'SvgLoader: registered provider {name!r}')

    @classmethod
    def load(cls, source):
        '''Try each registered provider in order and return the first that
        successfully loads *source*.

        :param source: File path (``str`` or :class:`os.PathLike`) to the SVG
            document.
        :returns: A loaded :class:`SvgProviderBase` instance, or ``None`` if
            no provider could load the document.

        .. versionchanged:: 3.0.0
            `source` may be a :class:`os.PathLike` (e.g. :class:`pathlib.Path`).
        '''
        source = path_to_str(source)
        for provider_class in cls.providers:
            try:
                provider = provider_class()
                if provider.load(source):
                    return provider
            except Exception as exc:
                Logger.debug(
                    f'SvgLoader: provider {provider_class._provider_name!r}'
                    f' failed on {source!r}: {exc}'
                )
        Logger.error(f'SvgLoader: no provider could load {source!r}')
        return None

    @classmethod
    def load_data(cls, data, mimetype='svg'):
        '''Try each registered provider in order and return the first that
        successfully loads *data*.

        :param bytes data: Raw SVG content.
        :param str mimetype: MIME type or extension hint.
        :returns: A loaded :class:`SvgProviderBase` instance, or ``None``.
        '''
        for provider_class in cls.providers:
            try:
                provider = provider_class()
                if provider.load_data(data, mimetype):
                    return provider
            except Exception as exc:
                Logger.debug(
                    f'SvgLoader: provider {provider_class._provider_name!r}'
                    f' failed on in-memory data: {exc}'
                )
        Logger.error('SvgLoader: no provider could load in-memory SVG data')
        return None


# Registered font files, in registration order. Replaced, never mutated, so
# a render on another thread always sees a complete tuple.
_font_files = ()
_font_families = {}


def register_font(filename):
    '''Register a font file for SVG and Lottie text.

    Text whose ``font-family`` (SVG) or font name (Lottie) names the font
    draws in it, with every SVG provider and the ThorVG Lottie provider. The
    font is known by the family name stored in the font file, which is not
    necessarily its file name.

    :param filename: Path to a TrueType (``.ttf``) or OpenType (``.otf``)
        font, resolved with :func:`kivy.resources.resource_find`.
    :returns: The font's family name, the name a document uses for it.
    :raises IOError: If the file is not found.
    :raises ValueError: If the file is not a single TrueType or OpenType
        font. Font collections (``.ttc``) are not supported.

    Registering the same file again does nothing. A font cannot be
    unregistered.

    ThorVG keeps one font per family name, the first registered, and
    simulates bold and italic text from it. Register the regular face of a
    family first. resvg chooses among a family's registered faces by weight
    and style. Lottie text names a font by its PostScript name (for example
    ``Roboto-Bold``), which selects that face with ThorVG.

    ThorVG cannot use OpenType fonts with CFF outlines (most ``.otf``
    files). Such a font is still registered for resvg, and a warning is
    logged.
    '''
    global _font_files
    filename = path_to_str(filename)
    path = resource_find(filename)
    if path is None:
        raise IOError(f'File {filename} not found')
    path = abspath(path)
    if path in _font_families:
        return _font_families[path]
    with open(path, 'rb') as f:
        data = f.read()
    family, postscript = read_font_names(data)
    _register_thorvg_font(path, data, family, postscript)
    _font_families[path] = family
    _font_files = _font_files + (path,)
    return family


def _register_thorvg_font(path, data, family, postscript):
    # ThorVG matches an SVG font-family against the family name and a Lottie
    # font against its PostScript name, so register the data under both.
    try:
        from kivy.lib import thorvg
    except ImportError:
        return
    names = [family]
    if postscript and postscript != family:
        names.append(postscript)
    for name in names:
        result = thorvg.font_load_data(name, data)
        if result != thorvg.Result.SUCCESS:
            Logger.warning(
                f'Svg: ThorVG cannot use the font {path!r} ({result!r}); '
                f'only resvg draws text in {family!r}')
            return


def _registered_font_files():
    '''Return the paths of the fonts registered with
    :func:`register_font`, in registration order.'''
    return _font_files


_svg_providers = get_provider_modules('svg')
svg_libs = [make_provider_tuple(name, _svg_providers) for name in _svg_providers]
libs_loaded = core_register_libs('svg', svg_libs)
