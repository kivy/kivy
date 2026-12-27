import unittest
import io
from base64 import b64encode
from urllib.parse import quote_from_bytes
import os
import tempfile

import pytest

from kivy import setupconfig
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

    @unittest.skip("Travis on Xenial don't have SDL_image >= 2.0.5")
    def test_save_into_bytesio(self):
        Image = self.cls

        if setupconfig.PLATFORM == "darwin":
            # XXX on OSX CI Builder, img_sdl3 is not used
            # therefore the test below wont work yet with imageio only.
            return

        # load kivy logo
        img = Image.load("data/logo/kivy-icon-512.png")
        self.assertIsNotNone(img)

        # try to save without any format
        with self.assertRaises(Exception) as context:
            bio = io.BytesIO()
            img.save(bio)

        # save it in png
        bio = io.BytesIO()
        # if False, then there is no provider
        self.assertTrue(img.save(bio, fmt="png"))
        pngdata = bio.read()
        self.assertTrue(len(pngdata) > 0)

        # try to save in a filename
        try:
            _, filename = tempfile.mkstemp(suffix=".png")
            self.assertTrue(img.save(filename, fmt="png"))
        finally:
            os.unlink(filename)

        # XXX Test wrote but temporary commented
        # XXX because of the issue #6123 on OSX
        # XXX https://github.com/kivy/kivy/issues/6123
        # with open(filename, "rb") as fd2:
        #     pngdatafile = fd2.read()
        # # check the png file data is the same as bytesio
        # self.assertTrue(pngdata == pngdatafile)

        # save it in jpeg
        bio = io.BytesIO()
        # if False, then there is no provider
        self.assertTrue(img.save(bio, fmt="jpg"))
        self.assertTrue(len(bio.read()) > 0)

        with tempfile.NamedTemporaryFile(suffix=".jpg") as fd:
            self.assertTrue(img.save(fd.name))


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
