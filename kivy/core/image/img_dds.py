'''
DDS: DDS image loader
'''

__all__ = ('ImageLoaderDDS', )

from kivy.lib.ddsfile import DDSFile
from kivy.logger import Logger
from kivy.core.image import ImageLoaderBase, ImageData, ImageLoader


def _is_pow2(value):
    return value & (value - 1) == 0


def _opaque(data):
    # the 4th byte is unused in these files, and often 0
    data = bytearray(data)
    data[3::4] = b'\xff' * (len(data) // 4)
    return bytes(data)


class ImageLoaderDDS(ImageLoaderBase):
    _provider_name = 'dds'

    @staticmethod
    def extensions():
        return ('dds', )

    def load(self, filename):
        try:
            dds = DDSFile(filename=filename)
        except Exception:
            Logger.warning('Image: Unable to load image <%s>' % filename)
            raise

        self.filename = filename
        width, height = dds.size
        fmt = dds.colorfmt
        images = dds.images
        images_size = dds.images_size
        if fmt in ('rgba', 'bgra') and not dds.has_alpha:
            images = [_opaque(data) for data in images]
        # DDS files store the top row first
        im = ImageData(width, height, fmt, images[0], source=filename,
                       flip_vertical=True)

        # OpenGL needs every level down to 1x1, or the texture draws as black.
        # A mipmapped texture also gets a power of 2 size, which a compressed
        # image can't be placed in. Use only the full size image otherwise.
        if (images_size[-1] == (1, 1) and
                _is_pow2(width) and _is_pow2(height)):
            for index in range(1, len(images)):
                w, h = images_size[index]
                data = images[index]
                im.add_mipmap(index, w, h, data)
        return [im]


# register
ImageLoader.register(ImageLoaderDDS)
