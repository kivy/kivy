import os
import tempfile
import unittest
from struct import calcsize, pack

from kivy.lib import ddsfile


def _dxt1_size(width, height):
    # 8 bytes for each block of 4x4 pixels, partly filled blocks included
    return -(-width // 4) * -(-height // 4) * 8


def _dxt1_levels(width, height, levels):
    """Data of each mipmap level, filled with the level number plus 1."""
    data = []
    for level in range(levels):
        w, h = max(1, width >> level), max(1, height >> level)
        data.append(bytes([level + 1]) * _dxt1_size(w, h))
    return data


def _write_dxt1_dds(filename, width, height, levels):
    """Write a DXT1 compressed DDS file with ``levels`` mipmap images."""
    header = [0] * 31
    header[0] = calcsize('I' * 31)  # size
    header[1] = (ddsfile.DDSD_CAPS | ddsfile.DDSD_PIXELFORMAT |
                 ddsfile.DDSD_WIDTH | ddsfile.DDSD_HEIGHT |
                 ddsfile.DDSD_LINEARSIZE)  # flags
    header[2] = height
    header[3] = width
    header[4] = _dxt1_size(width, height)
    header[18] = calcsize('I' * 8)  # pf_size
    header[19] = ddsfile.DDPF_FOURCC  # pf_flags
    header[20] = ddsfile.DDS_DXT1  # pf_fourcc
    header[26] = ddsfile.DDSCAPS_TEXTURE  # caps1
    if levels > 1:
        header[1] |= ddsfile.DDSD_MIPMAPCOUNT
        header[6] = levels  # mipmapCount
        header[26] |= ddsfile.DDSCAPS_COMPLEX | ddsfile.DDSCAPS_MIPMAP

    with open(filename, 'wb') as fd:
        fd.write(b'DDS ')
        fd.write(pack('I' * 31, *header))
        fd.write(b''.join(_dxt1_levels(width, height, levels)))


def _write_rgb_dds(filename, width, height, bpp, masks, data, alpha=False,
                   pitch=None):
    """Write an uncompressed DDS file."""
    header = [0] * 31
    header[0] = calcsize('I' * 31)  # size
    header[1] = (ddsfile.DDSD_CAPS | ddsfile.DDSD_PIXELFORMAT |
                 ddsfile.DDSD_WIDTH | ddsfile.DDSD_HEIGHT)  # flags
    header[2] = height
    header[3] = width
    if pitch is not None:
        header[1] |= ddsfile.DDSD_PITCH
        header[4] = pitch
    header[18] = calcsize('I' * 8)  # pf_size
    header[19] = ddsfile.DDPF_RGB  # pf_flags
    if alpha:
        header[19] |= ddsfile.DDPF_ALPHAPIXELS
        header[25] = 0xff000000
    header[21] = bpp
    header[22:25] = masks
    header[26] = ddsfile.DDSCAPS_TEXTURE  # caps1

    with open(filename, 'wb') as fd:
        fd.write(b'DDS ')
        fd.write(pack('I' * 31, *header))
        fd.write(data)


RGB_MASKS = (0x0000ff, 0x00ff00, 0xff0000)
BGR_MASKS = (0xff0000, 0x00ff00, 0x0000ff)


class ImageLoaderDDSTestCase(unittest.TestCase):

    def _filename(self):
        fd, filename = tempfile.mkstemp(suffix='.dds')
        os.close(fd)
        self.addCleanup(os.remove, filename)
        return filename

    def _load_file(self, filename):
        from kivy.core.image.img_dds import ImageLoaderDDS

        return ImageLoaderDDS(filename, keep_data=True, nocache=True)._data[0]

    def _load(self, levels, width=8, height=8):
        filename = self._filename()
        _write_dxt1_dds(filename, width, height, levels)
        return self._load_file(filename)

    def _load_rgb(self, *args, **kwargs):
        filename = self._filename()
        _write_rgb_dds(filename, *args, **kwargs)
        return self._load_file(filename)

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
        self.assertEqual([im.get_mipmap(level)[2] for level in range(4)],
                         _dxt1_levels(8, 8, 4))

    def test_partly_filled_blocks(self):
        # the 6x6 level takes 2x2 blocks
        filename = self._filename()
        _write_dxt1_dds(filename, 12, 12, 4)
        dds = ddsfile.DDSFile(filename)
        self.assertEqual(dds.images_size, [(12, 12), (6, 6), (3, 3), (1, 1)])
        self.assertEqual(dds.images, _dxt1_levels(12, 12, 4))

    def test_incomplete_mipmaps_are_not_used(self):
        im = self._load(levels=2)
        self.assertEqual(list(im.mipmaps), [0])
        self.assertEqual(im.data, _dxt1_levels(8, 8, 1)[0])

    def test_npot_mipmaps_are_not_used(self):
        im = self._load(levels=4, width=12, height=12)
        self.assertEqual(list(im.mipmaps), [0])
        self.assertEqual(im.size, (12, 12))

    def test_load_24_bits(self):
        data = bytes(range(5 * 2 * 3))
        for masks, fmt in ((RGB_MASKS, 'rgb'), (BGR_MASKS, 'bgr')):
            im = self._load_rgb(5, 2, 24, masks, data)
            self.assertEqual(im.fmt, fmt)
            self.assertEqual(im.data, data)

    def test_load_24_bits_with_padded_rows(self):
        rows = bytes(range(15)), bytes(range(15, 30))
        im = self._load_rgb(5, 2, 24, BGR_MASKS,
                            rows[0] + b'\xee' + rows[1] + b'\xee', pitch=16)
        self.assertEqual(im.data, rows[0] + rows[1])

    def test_load_32_bits(self):
        data = bytes(range(2 * 2 * 4))
        for masks, fmt in ((RGB_MASKS, 'rgba'), (BGR_MASKS, 'bgra')):
            im = self._load_rgb(2, 2, 32, masks, data, alpha=True)
            self.assertEqual(im.fmt, fmt)
            self.assertEqual(im.data, data)

    def test_load_32_bits_without_alpha(self):
        im = self._load_rgb(2, 1, 32, BGR_MASKS, bytes((1, 2, 3, 0) * 2))
        self.assertEqual(im.fmt, 'bgra')
        self.assertEqual(im.data, bytes((1, 2, 3, 255) * 2))

    def test_unsupported_rgb_layout(self):
        with self.assertRaises(ddsfile.DDSException):
            self._load_rgb(2, 2, 16, (0xf800, 0x07e0, 0x001f), bytes(8))

    def test_save(self):
        source, target = self._filename(), self._filename()
        _write_dxt1_dds(source, 8, 8, 4)
        ddsfile.DDSFile(source).save(target)
        with open(source, 'rb') as fd, open(target, 'rb') as fd2:
            self.assertEqual(fd.read(), fd2.read())

    def test_top_row_is_first(self):
        self.assertTrue(self._load(levels=1).flip_vertical)
