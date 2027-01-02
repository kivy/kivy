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


class TestCoreImageAnimReset:
    """CoreImage.anim_reset and the index of the frame being shown."""

    @staticmethod
    def _make_loader(count):
        from kivy.core.image import ImageData, ImageLoaderBase

        class FakeAnimatedLoader(ImageLoaderBase):
            def load(self, filename):
                return [
                    ImageData(1, 1, 'rgba', bytes([i, 0, 0, 255]))
                    for i in range(count)
                ]

            def populate(self):
                self._textures = [object() for _ in self._data]

        return FakeAnimatedLoader('fake.gif', nocache=True)

    @pytest.fixture
    def make_animated_image(self):
        from kivy.core.image import Image as CoreImage

        images = []

        def make(count=3):
            img = CoreImage(self._make_loader(count))
            images.append(img)
            frames = img.image.textures
            # Access texture once to initialize animation state (frame 0
            # active).
            assert img.texture is frames[0]
            return img, frames

        yield make
        for img in images:
            img.anim_reset(False)

    def test_anim_reset_true_restarts_at_frame_zero(self, make_animated_image):
        img, frames = make_animated_image()
        img._anim()
        assert img.texture is frames[1]

        img.anim_reset(True)
        img.anim_reset(False)

        assert img.texture is frames[0]
        assert img.anim_index == 0

    def test_anim_reset_false_keeps_current_frame(self, make_animated_image):
        img, frames = make_animated_image()
        img._anim()
        assert img.texture is frames[1]

        img.anim_reset(False)

        assert img.texture is frames[1]
        assert img.anim_index == 1
        assert img._anim_ev is None

    def test_anim_reset_true_with_negative_delay_shows_frame_zero(
        self, make_animated_image
    ):
        img, frames = make_animated_image()
        img._anim()
        assert img.texture is frames[1]
        img.anim_delay = -1

        img.anim_reset(True)

        assert img.texture is frames[0]
        assert img.anim_index == 0
        assert img._anim_ev is None

    def test_reading_texture_of_paused_image_does_not_dispatch(self):
        from kivy.core.image import Image as CoreImage

        img = CoreImage(self._make_loader(3), anim_delay=-1)
        dispatched = []
        img.bind(on_texture=dispatched.append)

        assert img.texture is img.image.textures[0]

        assert dispatched == []
        assert img._anim_ev is None

    def test_anim_index_matches_displayed_frame(self, make_animated_image):
        img, frames = make_animated_image(4)
        shown = []
        img.bind(on_texture=lambda *args: shown.append(
            (img.anim_index, frames.index(img.texture))))
        assert img.anim_index == 0

        for index in (1, 2, 3, 0, 1):
            img._anim()
            assert (img.anim_index, img.texture) == (index, frames[index])

        assert shown == [(1, 1), (2, 2), (3, 3), (0, 0), (1, 1)]

    def test_anim_reset_from_on_texture_handler(self, make_animated_image):
        img, frames = make_animated_image(4)
        shown = [0]

        def on_texture(*args):
            index = frames.index(img.texture)
            shown.append(index)
            if index == 2:
                img.anim_reset(True)

        img.bind(on_texture=on_texture)
        for _ in range(6):
            img._anim()

        assert shown == [0, 1, 2] * 3 + [0]

    @pytest.mark.parametrize('old_count', [1, 4])
    def test_replacing_image_restarts_animation(
        self, make_animated_image, old_count
    ):
        img, _ = make_animated_image(old_count)
        if old_count > 1:
            img._anim()
            img._anim()

        img.image = self._make_loader(5)
        frames = img.image.textures

        assert img._anim_ev is None
        assert img.anim_index == 0
        assert img.anim_available
        assert img.texture is frames[0]
        assert img._anim_ev is not None
        for index in (1, 2, 3, 4, 0):
            img._anim()
            assert img.texture is frames[index]

    def test_replacing_image_of_stopped_image_keeps_it_stopped(
        self, make_animated_image
    ):
        img, _ = make_animated_image(4)
        img.anim_reset(False)

        img.image = self._make_loader(5)

        assert img.texture is img.image.textures[0]
        assert img._anim_ev is None

    @pytest.mark.parametrize('count', [1, 4])
    @pytest.mark.parametrize('restore_delay', [True, False])
    def test_restoring_anim_delay_resumes_stopped_animation(
        self, make_animated_image, count, restore_delay
    ):
        img, _ = make_animated_image(count)
        img.anim_delay = -1
        img.anim_reset(False)
        if restore_delay:
            img.anim_delay = .1

        img.image = self._make_loader(5)

        assert img.texture is img.image.textures[0]
        assert (img._anim_ev is not None) == restore_delay

    @pytest.mark.parametrize('new_count', [1, 5])
    def test_changing_filename_dispatches_on_texture(
        self, make_animated_image, monkeypatch, new_count
    ):
        from kivy.core.image import ImageLoader

        img, _ = make_animated_image(4)
        img._nocache = True
        img._anim()
        shown = []
        img.bind(on_texture=lambda *args: shown.append(img.texture))
        new_loader = self._make_loader(new_count)
        monkeypatch.setattr(
            ImageLoader, 'load', lambda *args, **kwargs: new_loader)

        img.filename = 'other.gif'

        frames = new_loader.textures
        # Reading the texture in the handler starts an animation, which
        # dispatches its first frame again.
        assert shown and all(texture is frames[0] for texture in shown)
        assert (img._anim_ev is not None) == (new_count > 1)
        shown.clear()
        if new_count > 1:
            for _ in range(new_count):
                img._anim()
            assert shown == frames[1:] + frames[:1]

    def test_loading_filename_does_not_dispatch_before_texture_is_read(
        self, monkeypatch
    ):
        from kivy.core.image import Image as CoreImage
        from kivy.core.image import ImageLoader

        img = CoreImage(self._make_loader(3))
        dispatched = []
        img.bind(on_texture=dispatched.append)
        monkeypatch.setattr(
            ImageLoader, 'load',
            lambda *args, **kwargs: self._make_loader(5))
        img._nocache = True

        img.filename = 'other.gif'

        assert dispatched == []

    @pytest.mark.parametrize('new_count', [1, 5])
    def test_replacing_image_dispatches_on_texture(
        self, make_animated_image, new_count
    ):
        img, _ = make_animated_image(4)
        img._anim()
        shown = []
        img.bind(on_texture=lambda *args: shown.append(img.texture))

        img.image = self._make_loader(new_count)

        first = img.image.textures[0]
        assert shown and all(texture is first for texture in shown)
        assert (img._anim_ev is not None) == (new_count > 1)

    def test_replacing_image_does_not_dispatch_needlessly(
        self, make_animated_image
    ):
        from kivy.core.image import Image as CoreImage

        dispatched = []
        unread = CoreImage(self._make_loader(3))
        unread.bind(on_texture=dispatched.append)
        unread.image = self._make_loader(4)

        img, _ = make_animated_image(4)
        img.bind(on_texture=dispatched.append)
        img.image = img.image
        img.image = None

        assert dispatched == []

    @pytest.mark.parametrize('new_count', [1, 5])
    def test_filename_after_failed_load_dispatches_on_texture(
        self, make_animated_image, monkeypatch, new_count
    ):
        from kivy.core.image import ImageLoader

        img, _ = make_animated_image(4)
        img._nocache = True
        shown = []
        img.bind(on_texture=lambda *args: shown.append(img.texture))
        loaders = {
            'broken.gif': None, 'good.gif': self._make_loader(new_count)}
        monkeypatch.setattr(
            ImageLoader, 'load', lambda filename, **kwargs: loaders[filename])

        img.filename = 'broken.gif'
        shown.clear()
        img.filename = 'good.gif'

        first = loaders['good.gif'].textures[0]
        assert shown and all(texture is first for texture in shown)
        assert (img._anim_ev is not None) == (new_count > 1)

    @requires_graphics
    @pytest.mark.parametrize('start', ['cached', 'texture', 'broken'])
    def test_filename_after_image_without_loader_dispatches_on_texture(
        self, monkeypatch, start
    ):
        from kivy.cache import Cache
        from kivy.core.image import Image as CoreImage
        from kivy.core.image import ImageLoader
        from kivy.graphics.texture import Texture

        new_loader = self._make_loader(5)
        loaders = {'broken.gif': None, 'good.gif': new_loader}
        monkeypatch.setattr(
            ImageLoader, 'load', lambda filename, **kwargs: loaders[filename])
        texture = Texture.create(size=(1, 1))
        if start == 'cached':
            Cache.append('kv.texture', 'cached.png|0|0', texture)
            img = CoreImage('cached.png', nocache=True)
            Cache.remove('kv.texture', 'cached.png|0|0')
        elif start == 'texture':
            img = CoreImage(texture, nocache=True)
        else:
            img = CoreImage('broken.gif', nocache=True)
        assert img.image is None
        assert img.texture is (None if start == 'broken' else texture)
        shown = []
        img.bind(on_texture=lambda *args: shown.append(img.texture))

        img.filename = 'good.gif'

        first = new_loader.textures[0]
        assert shown and all(texture is first for texture in shown)
        assert img._anim_ev is not None
        img.anim_reset(False)

    @requires_graphics
    def test_changing_to_cached_texture_resets_animation(
        self, make_animated_image
    ):
        from kivy.cache import Cache
        from kivy.graphics.texture import Texture

        img, _ = make_animated_image(4)
        img._anim()
        texture = Texture.create(size=(1, 1))
        Cache.append('kv.texture', 'cached.png|0|0', texture)
        try:
            img.filename = 'cached.png'
        finally:
            Cache.remove('kv.texture', 'cached.png|0|0')

        assert img.texture is texture
        assert not img.anim_available
        assert img.anim_index == 0
        assert img._anim_ev is None

    def test_anim_reset_of_paused_image_before_texture_is_read(self):
        from kivy.core.image import Image as CoreImage

        img = CoreImage(self._make_loader(3), anim_delay=-1)
        shown = []
        img.bind(on_texture=lambda *args: shown.append(img.texture))

        img.anim_reset(True)

        assert shown == [img.image.textures[0]]
        assert img._anim_ev is None

    def test_loader_dispatches_on_texture_once_after_loaded(self):
        from kivy.loader import LoaderBase, ProxyImage

        loader = LoaderBase()
        client = ProxyImage(self._make_loader(1))
        client.texture
        events = []
        client.bind(
            on_texture=lambda *args: events.append(
                ('on_texture', client.loaded)),
            on_load=lambda *args: events.append(('on_load', client.loaded)))
        loader._client.append(('key', client))
        loader._requests.append('key')
        loader._q_done.append(('key', self._make_loader(1)))

        loader._update()

        assert events == [('on_texture', True), ('on_load', True)]

    def test_anim_reset_without_image(self, make_animated_image):
        img, _ = make_animated_image()
        img.image = None

        img.anim_reset(True)

        assert img._anim_ev is None


class TestImageWidgetAnimReset:

    @staticmethod
    def _make_loader():
        from kivy.core.image import ImageData, ImageLoaderBase
        from kivy.graphics.texture import Texture

        class FakeAnimatedLoader(ImageLoaderBase):
            def load(self, filename):
                return [ImageData(1, 1, 'rgba', bytes(4)) for _ in range(3)]

            def populate(self):
                self._textures = [
                    Texture.create(size=(1, 1)) for _ in self._data]

        return FakeAnimatedLoader('fake.gif', nocache=True)

    @staticmethod
    def _play(ci):
        # step the animation by hand until anim_loop stops it
        shown = [ci.anim_index]
        while ci._anim_ev is not None and len(shown) < 20:
            ci._anim()
            shown.append(ci.anim_index)
        return shown

    @requires_graphics
    def test_restart_plays_all_the_loops_again(self):
        from kivy.core.image import Image as CoreImage
        from kivy.uix.image import Image

        ci = CoreImage(self._make_loader())
        widget = Image(anim_loop=2)
        widget._coreimage = ci
        ci.bind(on_texture=widget._on_tex_change)
        widget.texture = ci.texture
        try:
            for _ in range(3):
                ci._anim()
            assert ci.anim_index == 0
            assert widget._loops == 1

            widget.anim_reset(True)
            assert self._play(ci) == [0, 1, 2, 0, 1, 2]

            widget.anim_reset(True)
            assert self._play(ci) == [0, 1, 2, 0, 1, 2]
        finally:
            widget.anim_reset(False)

    @requires_graphics
    def test_new_source_plays_all_the_loops(self, monkeypatch, tmp_path):
        from kivy.core.image import ImageLoader
        from kivy.uix.image import Image

        monkeypatch.setattr(
            ImageLoader, 'load',
            lambda *args, **kwargs: self._make_loader())
        sources = [tmp_path / 'first.gif', tmp_path / 'second.gif']
        for source in sources:
            source.touch()
        widget = Image(anim_loop=2, nocache=True, source=str(sources[0]))
        try:
            for _ in range(3):
                widget._coreimage._anim()
            assert widget._loops == 1

            widget.source = str(sources[1])

            assert self._play(widget._coreimage) == [0, 1, 2, 0, 1, 2]
        finally:
            widget.anim_reset(False)

    @requires_graphics
    def test_anim_loop_with_cached_texture(self):
        from kivy.cache import Cache
        from kivy.graphics.texture import Texture

        widget, ci = self._make_widget(anim_loop=2)
        texture = Texture.create(size=(1, 1))
        Cache.append('kv.texture', 'cached.png|0|0', texture)
        try:
            # a cached texture has no image data
            ci.filename = 'cached.png'
            assert ci.image is None
            assert widget.texture is texture
        finally:
            Cache.remove('kv.texture', 'cached.png|0|0')
            widget.anim_reset(False)

    def _make_widget(self, **kwargs):
        from kivy.core.image import Image as CoreImage
        from kivy.uix.image import Image

        ci = CoreImage(self._make_loader())
        widget = Image(**kwargs)
        widget._coreimage = ci
        ci.bind(on_texture=widget._on_tex_change)
        widget.texture = ci.texture
        return widget, ci

    @requires_graphics
    def test_lowering_anim_loop_below_loops_played_stops(self):
        widget, ci = self._make_widget(anim_loop=5)
        try:
            for _ in range(3 * 3):
                ci._anim()
            assert widget._loops == 3

            widget.anim_loop = 1

            assert self._play(ci) == [0, 1, 2]
        finally:
            widget.anim_reset(False)

    @requires_graphics
    def test_clearing_source_from_texture_handler_with_anim_loop(self):
        widget, ci = self._make_widget(anim_loop=2, source='')

        def clear(*args):
            if widget.texture is not None:
                widget._clear_core_image()

        widget.bind(texture=clear)
        try:
            ci._anim()
            assert widget.texture is None
            assert widget._coreimage is None
        finally:
            ci.anim_reset(False)

    @requires_graphics
    def test_anim_reset_without_source(self):
        from kivy.uix.image import Image

        Image().anim_reset(True)
