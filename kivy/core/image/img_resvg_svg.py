'''Load SVG images with the optional resvg-py provider.'''

from kivy.config import Config
from kivy.core.image import (
    ImageData, ImageLoader, ImageLoaderBase, _apply_min_raster_size,
)
from kivy.core.svg.svg_resvg import SvgProviderResvg
from kivy.resources import resource_find


class ImageLoaderResvgSvg(ImageLoaderBase):
    '''Rasterize SVG files and in-memory data using resvg-py.'''

    _provider_name = 'resvg_svg'

    @staticmethod
    def extensions():
        return ('svg',)

    @staticmethod
    def can_load_memory():
        return True

    def __init__(self, filename, **kwargs):
        self._render_size = kwargs.pop('render_size', None)
        super().__init__(filename, **kwargs)

    def load(self, filename):
        provider = SvgProviderResvg()
        source = None
        if self._inline:
            data = filename.read() if hasattr(filename, 'read') else filename
            loaded = provider.load_data(data)
        else:
            source = resource_find(filename) or filename
            loaded = provider.load(source)
        if not loaded:
            raise ValueError('Unable to load SVG with resvg')

        minimum = self._render_size
        if minimum is None:
            minimum = Config.getdefaultint('svg', 'default_size', 512)
        width, height = _apply_min_raster_size(
            *provider.get_document_size(), minimum)

        rgba = provider.render(width, height)
        if rgba is None:
            raise ValueError('Unable to rasterize SVG with resvg')
        return [ImageData(width, height, 'rgba', rgba, source=source)]


ImageLoader.register(ImageLoaderResvgSvg)
