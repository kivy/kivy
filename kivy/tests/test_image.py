import unittest
import io
from base64 import b64encode
from urllib.parse import quote_from_bytes
import os
import random
import tempfile

import pytest

from kivy.tests.common import requires_graphics


class DataURITestCase(unittest.TestCase):

    @staticmethod
    def _png_bytes():
        import kivy
        png_path = os.path.join(kivy.kivy_data_dir, 'logo', 'kivy-icon-16.png')
        with open(png_path, 'rb') as f:
            return f.read()

    def test_data_uri_base64(self):
        from kivy.core.image import Image as CoreImage
        png = self._png_bytes()
        img = CoreImage("data:image/png;base64," + b64encode(png).decode("ascii"))
        self.assertEqual(tuple(img.size), (16, 16))

    def test_data_uri_percent_encoded(self):
        from kivy.core.image import Image as CoreImage
        png = self._png_bytes()
        img = CoreImage("data:image/png," + quote_from_bytes(png))
        self.assertEqual(tuple(img.size), (16, 16))


class ImageTestCase(unittest.TestCase):

    def setUp(self):
        from kivy.core.window import Window
        from kivy.core.image import Image
        import os
        self.cls = Image
        self.image = os.path.join(os.path.dirname(__file__), 'test_button.png')
        print(self.image)
        self.root = Image(self.image)

    def test_keep_data(self):
        root = self.root
        texture = root.texture
        self.assertEqual(root._image._data[0].data, None)
        i1 = self.cls(self.image, keep_data=True)
        if not i1._image._data[0].data:
            self.fail('Image has no data even with keep_data = True')

    def test_save_into_bytesio(self):
        img = self.cls(self.image, keep_data=True)

        # try to save without any format
        with self.assertRaises(Exception):
            img.save(io.BytesIO())

        for fmt, start in (("png", b"\x89PNG"), ("jpg", b"\xff\xd8\xff")):
            bio = io.BytesIO()
            # if False, then there is no provider
            self.assertTrue(img.save(bio, fmt=fmt))
            # the BytesIO is ready to be read from its start
            self.assertTrue(bio.read().startswith(start))


class PILAnimatedGifTestCase(unittest.TestCase):

    RED = (255, 0, 0, 255)
    GREEN = (0, 255, 0, 255)
    BLUE = (0, 0, 255, 255)
    CLEAR = (0, 0, 0, 0)

    def setUp(self):
        pytest.importorskip('PIL')

    def _load_gif(self, frames, **save_kwargs):
        from kivy.core.image.img_pil import ImageLoaderPIL

        bio = io.BytesIO()
        frames[0].save(
            bio, format='gif', save_all=True, append_images=frames[1:],
            duration=100, loop=0, **save_kwargs)
        bio.seek(0)
        return ImageLoaderPIL('frames.gif', inline=True, rawdata=bio)._data

    @staticmethod
    def _pixel(frame, x, y):
        bpp = len(frame.fmt)
        offset = (y * frame.width + x) * bpp
        pixel = tuple(frame.data[offset:offset + bpp])
        return pixel if bpp == 4 else pixel + (255, )

    def _frame(self, color, clear_at=None):
        from PIL import Image as PILImage

        frame = PILImage.new('RGBA', (4, 4), color)
        if clear_at is not None:
            frame.putpixel(clear_at, self.CLEAR)
        return frame

    def test_gif_frames_without_transparency(self):
        from PIL import Image as PILImage

        colors = [self.RED, self.GREEN, self.BLUE]
        frames = [PILImage.new('RGB', (4, 4), c[:3]) for c in colors]
        data = self._load_gif(frames)

        self.assertEqual(len(data), len(colors))
        for frame, color in zip(data, colors):
            self.assertEqual(self._pixel(frame, 0, 0), color)

    def test_gif_partial_frames(self):
        from PIL import Image as PILImage

        base = PILImage.new('RGB', (4, 4), self.RED[:3])
        changed = base.copy()
        changed.putpixel((0, 0), self.GREEN[:3])
        data = self._load_gif([base, changed, base])

        self.assertEqual(len(data), 3)
        self.assertEqual(self._pixel(data[1], 0, 0), self.GREEN)
        self.assertEqual(self._pixel(data[1], 1, 0), self.RED)
        self.assertEqual(self._pixel(data[2], 0, 0), self.RED)

    def test_gif_transparency_keeps_previous_frame(self):
        frames = [self._frame(self.RED, clear_at=(1, 0)),
                  self._frame(self.BLUE, clear_at=(0, 0))]
        data = self._load_gif(frames, disposal=1)

        self.assertEqual(self._pixel(data[0], 0, 0), self.RED)
        self.assertEqual(self._pixel(data[0], 1, 0), self.CLEAR)
        self.assertEqual(self._pixel(data[1], 0, 0), self.RED)
        self.assertEqual(self._pixel(data[1], 1, 0), self.BLUE)

    def test_gif_transparency_restores_background(self):
        frames = [self._frame(self.RED, clear_at=(1, 0)),
                  self._frame(self.BLUE, clear_at=(0, 0))]
        data = self._load_gif(frames, disposal=2)

        self.assertEqual(self._pixel(data[1], 0, 0), self.CLEAR)
        self.assertEqual(self._pixel(data[1], 1, 0), self.BLUE)


class AnimatedWebpTestCase(unittest.TestCase):

    COLORS = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]

    def setUp(self):
        pytest.importorskip('PIL')
        from unittest.mock import patch
        from kivy.core.image import ImageLoader
        from kivy.core.image.img_pil import ImageLoaderPIL

        if ImageLoaderPIL not in ImageLoader.loaders:
            self.skipTest('the pil image provider is not enabled')

        # Stands in for SDL3, which returns one frame for any webp, but only
        # when libwebp is installed.
        class FirstFrameLoader(ImageLoaderPIL):
            _provider_name = 'firstframe'

            def load(self, filename):
                return super().load(filename)[:1]

        self.first_frame_loader = FirstFrameLoader
        patcher = patch.object(
            ImageLoader, 'loaders', [FirstFrameLoader, ImageLoaderPIL])
        patcher.start()
        self.addCleanup(patcher.stop)

    def _load(self, colors, **kwargs):
        """Load a webp with one frame per color from a file and from memory."""
        from PIL import Image as PILImage
        from kivy.core.image import ImageLoader

        frames = [PILImage.new('RGB', (4, 4), c) for c in colors]
        bio = io.BytesIO()
        frames[0].save(
            bio, format='webp', lossless=True, save_all=True,
            append_images=frames[1:], duration=100)
        with tempfile.TemporaryDirectory() as path:
            filename = os.path.join(path, 'image.webp')
            with open(filename, 'wb') as f:
                f.write(bio.getvalue())
            from_file = ImageLoader.load(filename, keep_data=True, **kwargs)
        bio.seek(0)
        from_memory = ImageLoader._load_single(
            'image.webp', 'webp', rawdata=bio, inline=True,
            require_memory=True, keep_data=True, **kwargs)
        return from_file, from_memory

    def test_warning_when_only_first_frame_loads(self):
        with self.assertLogs('kivy', 'WARNING') as logs:
            images = self._load(self.COLORS)
        for image in images:
            self.assertIsInstance(image, self.first_frame_loader)
        self.assertEqual(len(logs.output), 2)
        for message in logs.output:
            self.assertIn("image_provider='pil'", message)

    def test_no_warning_with_pil(self):
        with self.assertNoLogs('kivy', 'WARNING'):
            images = self._load(self.COLORS, image_provider='pil')
        for image in images:
            self.assertEqual(
                [tuple(x.data[:3]) for x in image._data], self.COLORS)

    def test_no_warning_for_static_webp(self):
        with self.assertNoLogs('kivy', 'WARNING'):
            images = self._load(self.COLORS[:1])
        for image in images:
            self.assertIsInstance(image, self.first_frame_loader)

    def test_no_warning_with_imageio(self):
        # ImageIO loads all frames, so it's not its fault if there is only one.
        self.first_frame_loader._provider_name = 'imageio'
        with self.assertNoLogs('kivy', 'WARNING'):
            images = self._load(self.COLORS)
        for image in images:
            self.assertIsInstance(image, self.first_frame_loader)


class TestImageIOFrames:
    """ImageIO must load every frame of an animated image, but only the first
    image of a file with several pages or sizes."""

    @pytest.fixture(params=['file', 'memory'])
    def load(self, request, tmp_path):
        """Load an image with ImageIO, from a file or from memory."""
        from kivy.core.image import ImageLoader

        loader = ImageLoader.loaders_by_name.get('imageio')
        if loader is None:
            pytest.skip('The imageio image provider is not available')

        def load(data, ext):
            assert ext in loader.extensions()
            if request.param == 'memory':
                stream = io.BytesIO(data)
                return loader('image', ext=ext, rawdata=stream, inline=True)
            filename = tmp_path / f'image.{ext}'
            filename.write_bytes(data)
            return loader(str(filename))

        return load

    @pytest.fixture
    def images(self):
        """The last image differs in one pixel only, and an animated file only
        has to store this pixel."""
        PILImage = pytest.importorskip('PIL.Image')
        images = [
            PILImage.new('RGB', (4, 4), color)
            for color in ((255, 0, 0), (0, 255, 0))]
        images.append(images[-1].copy())
        images[-1].putpixel((1, 2), (0, 0, 255))
        return images

    @staticmethod
    def _to_bytes(images, ext, **options):
        stream = io.BytesIO()
        images[0].save(
            stream, ext, save_all=True, append_images=images[1:],
            lossless=True, **options)
        return stream.getvalue()

    @staticmethod
    def _assert_frames(image, expected):
        assert len(image._data) == len(expected)
        for frame, expected_frame in zip(image._data, expected):
            assert frame.fmt == 'rgba'
            assert frame.size == expected_frame.size
            assert frame.data == expected_frame.convert('RGBA').tobytes()

    @pytest.mark.parametrize('ext', ['gif', 'webp'])
    def test_animated_image(self, load, images, ext):
        data = self._to_bytes(images, ext)
        self._assert_frames(load(data, ext), images)

    @pytest.mark.parametrize('ext', ['gif', 'webp'])
    def test_transparent_frame(self, load, images, ext):
        """A frame without a visible pixel isn't a damaged one."""
        images = [image.convert('RGBA') for image in images]
        images[0].paste((0, 0, 0, 0), (0, 0, 4, 4))
        data = self._to_bytes(images, ext)
        self._assert_frames(load(data, ext), images)

    def test_webp_drawing_modes(self, load):
        """A square moves over a transparent image and over a green one, then
        it gets a hole. Pillow stores this with frames that clear their area
        afterwards, that are drawn over the previous image, and that replace
        its pixels."""
        PILImage = pytest.importorskip('PIL.Image')
        images = []
        for color in ((0, 0, 0, 0), (0, 255, 0, 255)):
            for x in (0, 6, 12):
                images.append(PILImage.new('RGBA', (16, 16), color))
                images[-1].paste((255, 0, 0, 255), (x, x, x + 4, x + 4))
        images.append(images[-1].copy())
        images[-1].paste((0, 0, 0, 0), (12, 12, 14, 14))
        data = self._to_bytes(images, 'webp')
        self._assert_frames(load(data, 'webp'), images)

    def test_webp_color_profile(self, load, images):
        ImageCms = pytest.importorskip('PIL.ImageCms')
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
        # Swap red and green, so that it makes a difference.
        first, last = b'rXYZ', b'gXYZ'
        profile = last.join(
            part.replace(last, first)
            for part in profile.tobytes().split(first))
        still, = load(
            self._to_bytes(images[:1], 'webp', icc_profile=profile),
            'webp')._data
        assert still.data != images[0].convert('RGBA').tobytes()
        frames = load(
            self._to_bytes(images, 'webp', icc_profile=profile), 'webp')._data
        assert len(frames) == 3
        assert frames[0].data == still.data

    def test_webp_unknown_chunk(self, load, images):
        data = self._to_bytes(images, 'webp')
        position = data.rindex(b'ANMF')
        # There is one more byte after a chunk with an odd size.
        chunk = b'TEST\x01\0\0\0a\0'
        size = (len(data) + len(chunk) - 8).to_bytes(4, 'little')
        data = data[:4] + size + data[8:position] + chunk + data[position:]
        self._assert_frames(load(data, 'webp'), images)

    def test_webp_frame_outside_of_the_image(self, load, images):
        data = bytearray(self._to_bytes(images, 'webp'))
        position = data.rindex(b'ANMF') + 8
        data[position:position + 3] = b'\xff' * 3
        self._assert_frames(load(bytes(data), 'webp'), images[:2])

    @pytest.mark.parametrize('ext', ['gif', 'webp'])
    def test_memory_limit(self, load, images, ext, monkeypatch):
        """If the frames need too much memory, only the first one is loaded."""
        from kivy.config import Config
        from kivy.core.image import img_imageio

        warnings = []
        monkeypatch.setattr(img_imageio.Logger, 'warning', warnings.append)

        def set_limit(value):
            monkeypatch.setitem(Config['image'], 'max_animation_size', value)

        # Four of these frames need exactly 1 MB.
        images = [image.resize((256, 256), 0) for image in images * 2][:5]
        four_frames = self._to_bytes(images[:4], ext)
        five_frames = self._to_bytes(images, ext)

        set_limit('1')
        self._assert_frames(load(four_frames, ext), images[:4])
        assert not warnings

        image = load(five_frames, ext)
        self._assert_frames(image, images[:1])
        warning, = warnings
        assert f'<{image.filename}>' in warning
        assert '5 frames need 2 MB' in warning
        assert 'limit is 1 MB' in warning
        assert '[image] max_animation_size' in warning

        for value in ('2', '0'):  # 0 is no limit
            set_limit(value)
            self._assert_frames(load(five_frames, ext), images)

        # The limit isn't for an image with one frame.
        set_limit('1')
        images = [images[0].resize((520, 520))]
        data = self._to_bytes(images, ext)
        self._assert_frames(load(data, ext), images)
        assert len(warnings) == 1

    def test_pages_are_not_frames(self, load, images):
        data = self._to_bytes(images, 'tiff')
        self._assert_frames(load(data, 'tiff'), images[:1])

    def test_sizes_are_not_frames(self, load, images):
        image = images[0].resize((32, 32))
        stream = io.BytesIO()
        image.save(stream, 'ico', sizes=[(16, 16), (32, 32)])
        frame, = load(stream.getvalue(), 'ico')._data
        assert frame.size in ((16, 16), (32, 32))
        assert frame.data == image.resize(frame.size).convert('RGBA').tobytes()

    @pytest.mark.parametrize('ext', ['gif', 'webp'])
    def test_incomplete_last_frame(self, load, images, ext):
        """The frames before an incomplete one are kept."""
        data = self._to_bytes(images, ext)[:-4]
        self._assert_frames(load(data, ext), images[:2])

    def test_damaged_last_frame(self, load, images):
        data = self._to_bytes(images, 'webp')[:-8] + b'\xff' * 8
        self._assert_frames(load(data, 'webp'), images[:2])

    @pytest.mark.parametrize('ext', ['gif', 'webp'])
    def test_no_frame_left(self, load, images, ext):
        with pytest.raises(ValueError):
            load(self._to_bytes(images, ext)[:30], ext)

    @pytest.mark.parametrize('ext', ['gif', 'webp', 'png'])
    def test_empty_file(self, load, ext):
        with pytest.raises(ValueError):
            load(b'', ext)


class TestSaveAlpha:
    """Saving must keep the alpha channel, with every provider that can
    save."""

    # 2x3, every pixel different, as (r, g, b, a) rows. The colors are not
    # premultiplied, so a provider that premultiplies them is caught too.
    ROWS = (
        ((255, 0, 0, 255), (0, 255, 0, 128)),
        ((0, 0, 255, 64), (200, 100, 50, 192)),
        ((255, 255, 255, 1), (0, 0, 0, 0)),
    )
    SIZE = (2, 3)

    @staticmethod
    def _to_bytes(rows, channels=4):
        return b''.join(
            bytes(pixel[:channels]) for row in rows for pixel in row)

    @staticmethod
    def _get_loader(name, fmt):
        from kivy.core.image import ImageLoader

        loader = ImageLoader.loaders_by_name.get(name)
        if loader is None:
            pytest.skip(f'The {name} image provider is not available')
        assert loader.can_save(fmt, is_bytesio_like=False)
        return loader

    @staticmethod
    def _load(loader, filename):
        """Return the pixels of the file as a list of (r, g, b, a)."""
        data = loader(str(filename), keep_data=True)._data[0]
        channels = len(data.fmt)
        assert data.fmt in ('rgb', 'rgba', 'bgr', 'bgra')
        rowlength = data.rowlength or data.width * channels
        pixels = []
        for y in range(data.height):
            for x in range(data.width):
                start = y * rowlength + x * channels
                pixel = tuple(data.data[start:start + channels])
                if data.fmt.startswith('bgr'):
                    pixel = pixel[2::-1] + pixel[3:]
                pixels.append(pixel if channels == 4 else pixel + (255, ))
        return pixels

    @requires_graphics
    @pytest.mark.parametrize('flipped', [False, True])
    @pytest.mark.parametrize('name', ['imageio', 'sdl3', 'pil'])
    def test_save_rgba_texture(self, name, flipped, tmp_path, monkeypatch):
        from kivy.core.image import ImageLoader
        from kivy.core.window import Window  # noqa: F401
        from kivy.graphics.texture import Texture

        loader = self._get_loader(name, 'png')
        monkeypatch.setattr(ImageLoader, 'loaders', [loader])

        texture = Texture.create(size=self.SIZE, colorfmt='rgba')
        texture.blit_buffer(
            self._to_bytes(self.ROWS), colorfmt='rgba', bufferfmt='ubyte')
        filename = tmp_path / 'alpha.png'
        assert texture.save(str(filename), flipped=flipped)

        rows = self.ROWS[::-1] if flipped else self.ROWS
        expected = [pixel for row in rows for pixel in row]
        loaded = self._load(loader, filename)
        assert [p[3] for p in loaded] == [p[3] for p in expected]

        # Check what is really in the file, independently of the provider.
        PILImage = pytest.importorskip('PIL.Image')
        with PILImage.open(filename) as image:
            assert image.mode == 'RGBA'
            assert image.tobytes() == self._to_bytes(rows)

    @pytest.mark.parametrize('flipped', [False, True])
    @pytest.mark.parametrize('name', ['imageio', 'sdl3', 'pil'])
    def test_save_rgb_pixels(self, name, flipped, tmp_path):
        loader = self._get_loader(name, 'png')
        filename = tmp_path / 'opaque.png'
        width, height = self.SIZE
        assert loader.save(
            str(filename), width, height, 'rgb',
            self._to_bytes(self.ROWS, channels=3), flipped, 'png')

        rows = self.ROWS[::-1] if flipped else self.ROWS
        assert self._load(loader, filename) == [
            pixel[:3] + (255, ) for row in rows for pixel in row]

    # Pillow refuses to write RGBA pixels as JPEG.
    @pytest.mark.parametrize('name', ['imageio', 'sdl3'])
    def test_save_rgba_as_jpeg_ignores_alpha(self, name, tmp_path):
        loader = self._get_loader(name, 'jpg')
        filename = tmp_path / 'transparent.jpg'
        color = (200, 100, 50)
        assert loader.save(
            str(filename), 16, 16, 'rgba', bytes(color + (0, )) * 256,
            False, 'jpg')

        for pixel in self._load(loader, filename):
            assert pixel[3] == 255
            assert pixel[:3] == pytest.approx(color, abs=8)

    @requires_graphics
    def test_export_to_png_background_is_transparent(self, tmp_path):
        PILImage = pytest.importorskip('PIL.Image')
        from kivy.core.window import Window  # noqa: F401
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget

        widget = Widget(size=(20, 10))
        with widget.canvas:
            Color(1, 0, 0, 1)
            Rectangle(pos=widget.pos, size=(10, 10))
        filename = tmp_path / 'widget.png'
        widget.export_to_png(str(filename))

        with PILImage.open(filename) as image:
            assert image.mode == 'RGBA'
            assert image.size == (20, 10)
            assert image.getpixel((5, 5)) == (255, 0, 0, 255)
            assert image.getpixel((15, 5)) == (0, 0, 0, 0)


class TestSaveErrors:
    """Saving must raise an exception if the image can't be written, with
    every provider that can save."""

    @staticmethod
    def _save(loader, filename, size, fmt):
        pixels = random.Random(0).randbytes(size * size * 3)
        loader.save(filename, size, size, 'rgb', pixels, False, fmt)

    @pytest.mark.parametrize('fmt', ['png', 'jpg'])
    @pytest.mark.parametrize('name', ['imageio', 'sdl3', 'pil'])
    def test_missing_folder(self, name, fmt, tmp_path):
        loader = TestSaveAlpha._get_loader(name, fmt)
        filename = tmp_path / 'missing' / f'image.{fmt}'
        with pytest.raises(OSError, match=f'image.{fmt}'):
            self._save(loader, str(filename), 4, fmt)

    # The file of the smaller image fits into a buffer, so it's only written
    # when it's closed. Pillow doesn't notice an incomplete jpg file.
    @pytest.mark.parametrize('size', [4, 64])
    @pytest.mark.parametrize('fmt', ['png', 'jpg'])
    @pytest.mark.parametrize('name', ['imageio', 'sdl3'])
    def test_full_disk(self, name, fmt, size, tmp_path):
        resource = pytest.importorskip('resource')
        loader = TestSaveAlpha._get_loader(name, fmt)
        limits = resource.getrlimit(resource.RLIMIT_FSIZE)
        # As if the disk were full after the first 10 bytes of the file.
        resource.setrlimit(resource.RLIMIT_FSIZE, (10, limits[1]))
        try:
            with pytest.raises(OSError):
                self._save(loader, str(tmp_path / f'image.{fmt}'), size, fmt)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, limits)

    @pytest.mark.parametrize('fmt', ['png', 'jpg'])
    def test_failing_stream(self, fmt):
        class StreamError(Exception):
            pass

        class FailingStream(io.BytesIO):
            writes = 0

            def write(self, data):
                self.writes += 1
                raise StreamError

        loader = TestSaveAlpha._get_loader('sdl3', fmt)
        stream = FailingStream()
        with pytest.raises(StreamError):
            self._save(loader, stream, 64, fmt)
        # Nothing more is written after the first error.
        assert stream.writes == 1
