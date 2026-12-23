import os
import tempfile
import unittest
from struct import calcsize, pack

from kivy.lib import ddsfile


def _write_dxt1_dds(filename, width, height, levels):
    """Write a DXT1 compressed DDS file with ``levels`` mipmap images."""
    header = [0] * 31
    header[0] = calcsize('I' * 31)  # size
    header[1] = (ddsfile.DDSD_CAPS | ddsfile.DDSD_PIXELFORMAT |
                 ddsfile.DDSD_WIDTH | ddsfile.DDSD_HEIGHT |
                 ddsfile.DDSD_LINEARSIZE)  # flags
    header[2] = height
    header[3] = width
    header[4] = ddsfile.dxt_size(width, height, ddsfile.DDS_DXT1)
    header[18] = calcsize('I' * 8)  # pf_size
    header[19] = ddsfile.DDPF_FOURCC  # pf_flags
    header[20] = ddsfile.DDS_DXT1  # pf_fourcc
    header[26] = ddsfile.DDSCAPS_TEXTURE  # caps1
    if levels > 1:
        header[1] |= ddsfile.DDSD_MIPMAPCOUNT
        header[6] = levels  # mipmapCount
        header[26] |= ddsfile.DDSCAPS_COMPLEX | ddsfile.DDSCAPS_MIPMAP

    data = b''
    w, h = width, height
    for _ in range(levels):
        data += b'\x00' * ddsfile.dxt_size(w, h, ddsfile.DDS_DXT1)
        w, h = max(1, w // 2), max(1, h // 2)

    with open(filename, 'wb') as fd:
        fd.write(b'DDS ')
        fd.write(pack('I' * 31, *header))
        fd.write(data)


class ImageLoaderDDSTestCase(unittest.TestCase):

    def _load(self, levels):
        from kivy.core.image.img_dds import ImageLoaderDDS

        fd, filename = tempfile.mkstemp(suffix='.dds')
        os.close(fd)
        self.addCleanup(os.remove, filename)
        _write_dxt1_dds(filename, 8, 8, levels)
        return ImageLoaderDDS(filename, keep_data=True, nocache=True)._data[0]

    def test_load_without_mipmaps(self):
        im = self._load(levels=1)
        self.assertEqual(im.fmt, 's3tc_dxt1')
        self.assertEqual(im.size, (8, 8))
        self.assertEqual(list(im.mipmaps), [0])

    def test_load_with_mipmaps(self):
        im = self._load(levels=4)
        self.assertEqual(im.fmt, 's3tc_dxt1')
        self.assertEqual(sorted(im.mipmaps), [0, 1, 2, 3])
        self.assertEqual([tuple(im.get_mipmap(level)[:2])
                          for level in range(4)],
                         [(8, 8), (4, 4), (2, 2), (1, 1)])
