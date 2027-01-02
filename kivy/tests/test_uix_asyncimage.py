from os import remove
from os.path import join
from shutil import copyfile, rmtree
from tempfile import mkdtemp
from threading import Event
from zipfile import ZipFile
try:
    from urllib import urlretrieve
except ImportError:
    from urllib.request import urlretrieve

from kivy.cache import Cache
from kivy.tests.common import GraphicUnitTest, ensure_web_server


class AsyncImageTestCase(GraphicUnitTest):

    @classmethod
    def setUpClass(cls):
        from kivy import kivy_examples_dir
        ensure_web_server(kivy_examples_dir)

    def setUp(self):
        from kivy.config import Config
        self.maxfps = Config.getint('graphics', 'maxfps')
        assert self.maxfps > 0
        super(AsyncImageTestCase, self).setUp()

    def zip_frames(self, path):
        with ZipFile(path) as zipf:
            return len(zipf.namelist())

    def wait_for_event_or_timeout(self, event):
        timeout = 30 * self.maxfps
        while timeout and not event.is_set():
            self.advance_frames(1)
            timeout -= 1

    def load_zipimage(self, source, frames):
        # load ZIP with images named: 000.png, 001.png, ...
        from kivy.uix.image import AsyncImage
        event = Event()
        image = AsyncImage(anim_delay=0.0333333333333333)
        # bind to 'on_load' because there are various
        # steps where the image is (re)loaded, but
        # the event is triggered only at the end
        image.bind(on_load=lambda *args, **kwargs: event.set())
        image.source = source
        self.wait_for_event_or_timeout(event)
        self.render(image)
        proxyimg = image._coreimage
        self.assertTrue(proxyimg.anim_available)
        self.assertEqual(len(proxyimg.image.textures), frames)
        return image

    def test_remote_zipsequence(self):
        # cube ZIP has 63 PNGs used for animation
        zip_cube = (
            'http://localhost:8000/widgets/'
            'sequenced_images/data/images/cube.zip'
        )
        # ref Loader._load_urllib
        tempf, headers = urlretrieve(zip_cube)
        zip_pngs = self.zip_frames(tempf)
        remove(tempf)
        image = self.load_zipimage(zip_cube, zip_pngs)
        # pure delay * fps isn't enough and
        # just +1 isn't either (index collisions)
        self.assertTrue(self.check_sequence_frames(
            image._coreimage,
            int(image._coreimage.anim_delay * self.maxfps + 3)
        ))

    def test_local_zipsequence(self):
        # cube ZIP has 63 PNGs used for animation
        from kivy import kivy_examples_dir
        zip_cube = join(
            kivy_examples_dir, 'widgets', 'sequenced_images',
            'data', 'images', 'cube.zip'
        )
        zip_pngs = self.zip_frames(zip_cube)
        image = self.load_zipimage(zip_cube, zip_pngs)
        # pure delay * fps isn't enough and
        # just +1 isn't either (index collisions)
        self.assertTrue(self.check_sequence_frames(
            image._coreimage,
            int(image._coreimage.anim_delay * self.maxfps + 3)
        ))

    def check_sequence_frames(self, img, frames, slides=5):
        # check whether it really changes the images
        # in the anim_delay interval
        old = None
        while slides:
            # different frames, sequence is changing
            self.assertNotEqual(img.anim_index, old)
            old = img.anim_index
            self.advance_frames(frames)
            slides -= 1
        return True

    def load_with_static_loading_image(self, source, event_name):
        from kivy.core.image import ImageLoader
        from kivy.loader import Loader
        from kivy.uix.image import AsyncImage

        if 'pil' not in ImageLoader.loaders_by_name:
            self.skipTest('PIL image provider not available')
        old_loading_image = Loader.loading_image
        Loader.loading_image = 'data/logo/kivy-icon-16.png'
        try:
            event = Event()
            image = AsyncImage(
                source=source, image_provider='pil', anim_delay=.05,
                nocache=True)
            image.bind(**{event_name: lambda *args: event.set()})
            self.wait_for_event_or_timeout(event)
            self.assertTrue(event.is_set())
            return image
        finally:
            Loader.loading_image = old_loading_image

    def test_gif_plays_after_static_loading_image(self):
        import pytest
        PILImage = pytest.importorskip('PIL.Image')

        temp_dir = mkdtemp()
        try:
            source = join(temp_dir, 'frames.gif')
            first, *others = [
                PILImage.new('RGB', (4, 4), color)
                for color in ('red', 'green', 'blue', 'white', 'black')
            ]
            first.save(source, save_all=True, append_images=others)

            image = self.load_with_static_loading_image(source, 'on_load')
            core_image = image._coreimage
            textures = core_image.image.textures
            self.assertEqual(len(textures), 5)
            self.assertIs(image.texture, textures[0])

            shown = [0]
            image.bind(texture=lambda _, texture: shown.append(
                textures.index(texture)))
            timeout = 5 * self.maxfps
            while len(shown) < 7 and timeout:
                self.advance_frames(1)
                timeout -= 1
            core_image.anim_reset(False)
            self.assertEqual(shown[:7], [0, 1, 2, 3, 4, 0, 1])
        finally:
            rmtree(temp_dir)

    def check_error_image_after_static_loading_image(self):
        from kivy.loader import Loader

        temp_dir = mkdtemp()
        try:
            source = join(temp_dir, 'broken.png')
            with open(source, 'wb') as f:
                f.write(b'not an image')

            image = self.load_with_static_loading_image(source, 'on_error')
            self.advance_frames(1)
            self.assertIs(image.texture, Loader.error_image.textures[0])
        finally:
            rmtree(temp_dir)

    def test_error_image_after_static_loading_image(self):
        self.check_error_image_after_static_loading_image()

    def test_core_image_as_error_image(self):
        from kivy.core.image import Image as CoreImage
        from kivy.loader import Loader

        old_error_image = Loader.error_image
        error_image = CoreImage('data/logo/kivy-icon-32.png')
        Loader.error_image = error_image
        try:
            self.assertIs(Loader.error_image, error_image.image)
            self.check_error_image_after_static_loading_image()
        finally:
            Loader.error_image = old_error_image

    def test_cached_texture_as_error_image(self):
        from kivy.core.image import Image as CoreImage
        from kivy.graphics.texture import Texture
        from kivy.loader import Loader

        old_error_image = Loader.error_image
        texture = Texture.create(size=(4, 4))
        Cache.append('kv.texture', 'cached.png|0|0', texture)
        try:
            # a cached texture has no image data, as with a loaded atlas
            error_image = CoreImage('cached.png')
            self.assertIsNone(error_image.image)
            Loader.error_image = error_image
            self.assertIs(Loader.error_image.textures[0], texture)
            self.check_error_image_after_static_loading_image()
        finally:
            Cache.remove('kv.texture', 'cached.png|0|0')
            Loader.error_image = old_error_image

    def test_reload_asyncimage(self):
        from kivy.resources import resource_find
        from kivy.uix.image import AsyncImage

        temp_dir = mkdtemp()
        event = Event()
        image = AsyncImage()
        image.bind(on_load=lambda *args, **kwargs: event.set())

        fn = resource_find('data/logo/kivy-icon-16.png')
        source = join(temp_dir, 'source.png')
        copyfile(fn, source)
        event.clear()
        image.source = source
        self.wait_for_event_or_timeout(event)
        self.render(image, framecount=2)
        self.assertEqual(image.texture_size, [16, 16])
        remove(source)

        fn = resource_find('data/logo/kivy-icon-32.png')
        copyfile(fn, source)
        event.clear()
        image.reload()
        self.wait_for_event_or_timeout(event)
        self.render(image, framecount=2)
        self.assertEqual(image.texture_size, [32, 32])
        remove(source)
        rmtree(temp_dir)

    def test_reload_with_changed_image_provider(self):
        from kivy.core.image import ImageLoader
        from kivy.resources import resource_find
        from kivy.uix.image import AsyncImage

        if 'pil' not in ImageLoader.loaders_by_name:
            self.skipTest('PIL image provider not available')

        def wait_for_load(image):
            if not image._coreimage.loaded:
                event = Event()
                image.bind(on_load=lambda *args: event.set())
                self.wait_for_event_or_timeout(event)

        temp_dir = mkdtemp()
        try:
            source = join(temp_dir, 'source.png')
            copyfile(resource_find('data/logo/kivy-icon-16.png'), source)
            first = AsyncImage(image_provider='pil', source=source)
            wait_for_load(first)
            self.assertEqual(first.texture_size, [16, 16])
            image = AsyncImage(source=source, image_provider='pil')
            wait_for_load(image)
            self.assertEqual(image.texture_size, [16, 16])

            copyfile(resource_find('data/logo/kivy-icon-32.png'), source)
            image.reload()
            wait_for_load(image)
            self.assertEqual(image.texture_size, [32, 32])
        finally:
            rmtree(temp_dir)

    def check_removed_from_cache(self, clear, **kwargs):
        from kivy.resources import resource_find
        from kivy.uix.image import AsyncImage

        def load():
            event = Event()
            image = AsyncImage(**kwargs)
            image.bind(on_load=lambda *args: event.set())
            self.wait_for_event_or_timeout(event)
            return image

        source = kwargs['source']
        copyfile(resource_find('data/logo/kivy-icon-16.png'), source)
        image = load()
        self.assertEqual(image.texture_size, [16, 16])

        copyfile(resource_find('data/logo/kivy-icon-32.png'), source)
        clear(image)
        self.assertEqual(load().texture_size, [32, 32])

    def test_remove_from_cache_with_image_provider(self):
        from kivy.core.image import ImageLoader
        from kivy.uix.image import AsyncImage

        if 'pil' not in ImageLoader.loaders_by_name:
            self.skipTest('PIL image provider not available')

        temp_dir = mkdtemp()
        try:
            for name, clear in (
                ('remove', AsyncImage.remove_from_cache),
                ('nocache', lambda image: setattr(image, 'nocache', True)),
            ):
                self.check_removed_from_cache(
                    clear,
                    source=join(temp_dir, name + '1.png'),
                    image_provider='pil'
                )
                self.check_removed_from_cache(
                    clear,
                    image_provider='pil',
                    source=join(temp_dir, name + '2.png')
                )
        finally:
            rmtree(temp_dir)

    def test_image_provider_change_reloads_loaded_image(self):
        from kivy.core.image import ImageLoader
        from kivy.resources import resource_find
        from kivy.uix.image import AsyncImage

        if 'pil' not in ImageLoader.loaders_by_name:
            self.skipTest('PIL image provider not available')

        Cache.remove('kv.loader')
        event = Event()
        image = AsyncImage(source=resource_find('data/logo/kivy-icon-16.png'))
        image.bind(on_load=lambda *args: event.set())
        self.wait_for_event_or_timeout(event)
        self.assertTrue(event.is_set())

        event.clear()
        image.image_provider = 'pil'
        self.wait_for_event_or_timeout(event)
        self.assertTrue(event.is_set())
        self.assertEqual(image._coreimage.image._provider_name, 'pil')

    def test_replaced_source_dispatches_no_events(self):
        from kivy.resources import resource_find
        from kivy.uix.image import AsyncImage

        Cache.remove('kv.loader')
        events = []
        event = Event()
        temp_dir = mkdtemp()
        try:
            corrupt = join(temp_dir, 'corrupt.png')
            with open(corrupt, 'wb') as f:
                f.write(b'not an image')

            image = AsyncImage(source=corrupt)
            image.bind(on_error=lambda *args: events.append('error'))
            image.bind(on_load=lambda *args: events.append('load'))
            image.bind(on_load=lambda *args: event.set())
            image.source = resource_find('data/logo/kivy-icon-16.png')
            self.wait_for_event_or_timeout(event)
            self.advance_frames(10)
            self.assertEqual(events, ['load'])
        finally:
            rmtree(temp_dir)

    def test_reload_during_failing_load_dispatches_one_error(self):
        from kivy.uix.image import AsyncImage

        errors = []
        event = Event()
        temp_dir = mkdtemp()
        try:
            corrupt = join(temp_dir, 'corrupt.png')
            with open(corrupt, 'wb') as f:
                f.write(b'not an image')

            image = AsyncImage(source=corrupt)
            image.bind(on_error=lambda *args: errors.append(args))
            image.bind(on_error=lambda *args: event.set())
            image.reload()
            self.wait_for_event_or_timeout(event)
            self.advance_frames(10)
            self.assertEqual(len(errors), 1)
        finally:
            rmtree(temp_dir)

    def test_local_corrupt_image_dispatches_on_error(self):
        from kivy.uix.image import AsyncImage

        temp_dir = mkdtemp()
        try:
            bad_path = join(temp_dir, 'bad.gif')
            with open(bad_path, 'wb') as f:
                f.write(b'not a valid gif')

            event = Event()
            errors = []
            loads = []
            image = AsyncImage()
            image.bind(
                on_error=lambda inst, err: (errors.append(err), event.set()),
                on_load=lambda *args: loads.append(True),
            )
            image.source = bad_path
            self.wait_for_event_or_timeout(event)
            self.assertTrue(event.is_set(), 'on_error was not dispatched')
            self.assertEqual(len(errors), 1)
            self.assertEqual(loads, [])
        finally:
            rmtree(temp_dir)

    def test_loader_callback_exception_dispatches_on_error(self):
        from kivy.loader import Loader

        event = Event()
        errors = []

        def failing_callback(filename):
            raise ValueError('bad transparency mask')

        proxy = Loader.image(
            '__test_bad_callback__.gif',
            load_callback=failing_callback,
        )
        proxy.bind(
            on_error=lambda inst, error=None: (
                errors.append(error),
                event.set(),
            ),
        )
        self.wait_for_event_or_timeout(event)
        self.assertTrue(event.is_set(), 'on_error was not dispatched')
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ValueError)
        self.assertIn('bad transparency mask', str(errors[0]))

    def test_remote_missing_image_dispatches_on_error(self):
        from kivy.uix.image import AsyncImage

        event = Event()
        errors = []
        image = AsyncImage()
        image.bind(
            on_error=lambda inst, err: (errors.append(err), event.set()),
        )
        image.source = 'http://localhost:8000/does_not_exist_99999.png'
        self.wait_for_event_or_timeout(event)
        self.assertTrue(event.is_set(), 'on_error was not dispatched')
        self.assertEqual(len(errors), 1)

    def test_remote_corrupt_image_dispatches_on_error(self):
        from kivy.uix.image import AsyncImage

        event = Event()
        errors = []
        image = AsyncImage()
        image.bind(
            on_error=lambda inst, err: (errors.append(err), event.set()),
        )
        # load a Python file as png
        image.source = (
            'http://localhost:8000/widgets/sequenced_images/main.py#.png'
        )
        self.wait_for_event_or_timeout(event)
        self.assertTrue(event.is_set(), 'on_error was not dispatched')
        self.assertEqual(len(errors), 1)
        self.assertIn('Unable to load image', str(errors[0]))

    def test_failed_source_can_be_requested_again(self):
        from kivy.uix.image import AsyncImage

        temp_dir = mkdtemp()
        try:
            bad_path = join(temp_dir, 'bad_retry.gif')
            with open(bad_path, 'wb') as f:
                f.write(b'not a valid gif')

            for attempt in range(2):
                event = Event()
                errors = []
                image = AsyncImage()
                image.bind(
                    on_error=lambda inst, err, ev=event, errs=errors: (
                        errs.append(err),
                        ev.set(),
                    ),
                )
                image.source = bad_path
                self.wait_for_event_or_timeout(event)
                self.assertTrue(
                    event.is_set(),
                    f'on_error was not dispatched on attempt {attempt + 1}',
                )
                self.assertEqual(len(errors), 1)
        finally:
            rmtree(temp_dir)


if __name__ == '__main__':
    import unittest
    unittest.main()
