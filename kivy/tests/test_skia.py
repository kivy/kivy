'''
Tests for :mod:`kivy.lib.skia`. They're skipped if Kivy was built without Skia.
'''

import os
import platform
import shutil
import subprocess
import sys
import threading
from os.path import dirname, join

import pytest

skia = pytest.importorskip('kivy.lib.skia')

SIZE = 300, 40


@pytest.fixture(scope='module')
def roboto():
    # Not kivy_data_dir: CI also runs these tests without the rest of Kivy.
    kivy_dir = dirname(dirname(dirname(skia.__file__)))
    path = join(kivy_dir, 'data', 'fonts', 'Roboto-Regular.ttf')
    with open(path, 'rb') as f:
        return f.read()


def draw(target, font, color, size=16):
    target.draw_text(font, size, 'The quick brown fox 0123', 5.3, 28, color)


def test_milestone_has_thread_safe_font_collection():
    # Skia made FontCollection thread-safe in milestone 158. Kivy lays out text
    # on worker threads, so it can't use an older one.
    assert skia.MILESTONE >= 158


def test_icu_data_is_found():
    skia.init_icu()


@pytest.mark.skipif(
    sys.platform != 'win32', reason='ICU data is a separate file on Windows')
def test_missing_icu_data_is_reported(tmp_path):
    from kivy.lib.skia import _skia
    # A copy of the extension without icudtl.dat next to it.
    shutil.copy(_skia.__file__, tmp_path)
    result = subprocess.run(
        [sys.executable, '-c', 'import _skia; _skia.init_icu()'],
        cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert 'RuntimeError: Skia could not load its ICU data' in result.stderr
    assert 'icudtl.dat' in result.stderr


def test_system_fonts():
    count = skia.count_system_families()
    if sys.platform in ('win32', 'darwin', 'android', 'ios'):
        assert count > 0
    elif shutil.which('fc-list'):
        families = subprocess.run(
            ['fc-list', ':', 'family'], capture_output=True, text=True).stdout
        assert (count > 0) == bool(families.strip())


@pytest.mark.parametrize('kind, pixel', [
    ('SkiaSurface', 4), ('SkiaMask', 1)])
def test_new_and_resized_pixels_are_empty(kind, pixel, roboto):
    target = getattr(skia, kind)(*SIZE)
    assert (target.width, target.height) == SIZE
    assert bytes(target) == bytes(300 * 40 * pixel)
    draw(target, roboto, (1, 1, 1, 1))
    assert any(bytes(target))
    target.resize(7, 3)
    assert (target.width, target.height) == (7, 3)
    assert bytes(target) == bytes(7 * 3 * pixel)


@pytest.mark.parametrize('kind', ['SkiaSurface', 'SkiaMask'])
@pytest.mark.parametrize('size', [(0, 5), (5, 0), (-1, 5), (2 ** 30, 1)])
def test_invalid_size(kind, size):
    with pytest.raises(ValueError, match='invalid size'):
        getattr(skia, kind)(*size)
    target = getattr(skia, kind)(4, 2)
    with pytest.raises(ValueError, match='invalid size'):
        target.resize(*size)
    assert (target.width, target.height) == (4, 2)


def test_clear():
    surface = skia.SkiaSurface(3, 2)
    surface.clear((1, 0.5, 0, 0.2))
    assert bytes(surface) == bytes((255, 128, 0, 51)) * 6
    surface.clear((0, 0, 1))
    assert bytes(surface) == bytes((0, 0, 255, 255)) * 6
    surface.clear((-1, 2, 0, 1))
    assert bytes(surface) == bytes((0, 255, 0, 255)) * 6
    surface.clear()
    assert bytes(surface) == bytes(24)


def test_clear_mask(roboto):
    mask = skia.SkiaMask(*SIZE)
    draw(mask, roboto, (1, 1, 1, 1))
    mask.clear()
    assert not any(bytes(mask))


def test_rows_start_at_the_top(roboto):
    surface = skia.SkiaSurface(40, 100)
    surface.draw_text(roboto, 20, 'H', 5, 25, (1, 1, 1, 1))
    half = 40 * 50 * 4
    assert any(bytes(surface)[:half])
    assert not any(bytes(surface)[half:])


@pytest.mark.parametrize('kind', ['SkiaSurface', 'SkiaMask'])
def test_resize_fails_while_the_buffer_is_in_use(kind):
    target = getattr(skia, kind)(4, 4)
    first, second = memoryview(target), memoryview(target)
    first[0] = 7
    for view in first, second:
        with pytest.raises(BufferError):
            target.resize(8, 8)
        view.release()
    assert bytes(target)[0] == 7
    target.resize(8, 8)
    assert target.width == 8


def test_buffer_keeps_the_pixels_alive():
    surface = skia.SkiaSurface(2, 1)
    surface.clear((1, 1, 1, 1))
    view = memoryview(surface)
    del surface
    assert bytes(view) == b'\xff' * 8


def test_calls_fail_while_another_thread_draws(roboto):
    surface = skia.SkiaSurface(2000, 200)
    mask = skia.SkiaMask(2000, 200)
    stop = threading.Event()

    def draw_until_stopped():
        while not stop.is_set():
            try:
                surface.draw_text(
                    roboto, 150, 'busy ' * 200, 0, 150, (1, 1, 1, 1))
            except RuntimeError:
                pass  # a call below was faster

    calls = [
        surface.clear,
        lambda: surface.resize(2000, 200),
        lambda: bytes(surface),
        lambda: draw(surface, roboto, (1, 1, 1, 1)),
        lambda: mask.expand(surface, (1, 1, 1, 1)),
    ]
    thread = threading.Thread(target=draw_until_stopped)
    thread.start()
    try:
        for call in calls:
            with pytest.raises(RuntimeError, match='in use by another thread'):
                while thread.is_alive():
                    call()
    finally:
        stop.set()
        thread.join()
    # All of it works again
    for call in calls:
        call()


def test_unusable_font():
    surface = skia.SkiaSurface(*SIZE)
    for font in b'', b'not a font':
        with pytest.raises(ValueError, match='could not load the font'):
            draw(surface, font, (1, 1, 1, 1))
    surface.clear()  # not busy


@pytest.mark.parametrize('color', [
    (1, 1, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1),
    (1, 1, 1, 0.5), (0.1, 0.5, 0.6, 0.7), (0.1, 0.5, 0.6, 0.1)])
def test_text_from_a_mask_equals_text_drawn_directly(color, roboto):
    # Skia chooses the weight of text by its color, so this fails if the mask
    # is drawn in another one.
    mask = skia.SkiaMask(*SIZE)
    surface, expected = skia.SkiaSurface(*SIZE), skia.SkiaSurface(*SIZE)
    for size in 12, 16, 30:
        mask.clear()
        draw(mask, roboto, color, size)
        mask.expand(surface, color)
        expected.clear()
        draw(expected, roboto, color, size)
        pixels, wanted = bytes(surface), bytes(expected)
        assert any(wanted)
        assert pixels[3::4] == wanted[3::4]
        for i in range(0, len(wanted), 4):
            if wanted[i + 3]:
                assert pixels[i:i + 3] == wanted[i:i + 3]


@pytest.mark.skipif(
    not sys.platform.startswith('linux'),
    reason='only Linux gets the system fonts from fontconfig')
def test_works_without_fontconfig(tmp_path):
    from kivy.lib.skia import _skia
    # The first match in the search path isn't a library, so it can't load.
    (tmp_path / 'libfontconfig.so.1').write_text('not a library')
    shutil.copy(_skia.__file__, tmp_path)
    result = subprocess.run(
        [sys.executable, '-c',
         'import _skia; _skia.init_icu(); '
         'print(_skia.count_system_families())'],
        cwd=tmp_path, env=dict(os.environ, LD_LIBRARY_PATH=str(tmp_path)),
        capture_output=True, text=True)
    assert (result.returncode, result.stdout) == (0, '0\n'), result.stderr


@pytest.mark.skipif(
    not sys.platform.startswith(('linux', 'android')),
    reason='elsewhere the system chooses the weight')
def test_white_text_is_not_much_heavier_than_black_text(roboto):
    ink = []
    for color in (1, 1, 1, 1), (0, 0, 0, 1):
        mask = skia.SkiaMask(*SIZE)
        draw(mask, roboto, color, 12)
        ink.append(sum(bytes(mask)))
    # 1.35 as in Windows, 1.7 with Skia's default contrast and gamma
    assert 1.2 < ink[0] / ink[1] < 1.5


def test_expand_replaces_all_pixels():
    mask, surface = skia.SkiaMask(256, 1), skia.SkiaSurface(256, 1)
    memoryview(mask)[:] = bytes(range(256))
    surface.clear((1, 1, 1, 1))
    mask.expand(surface, (0, 1, 0, 0.4))
    # The color is also there where nothing is visible
    assert bytes(surface) == b''.join(
        bytes((0, 255, 0, round(i * 102 / 255))) for i in range(256))


def test_expand_needs_the_same_size():
    with pytest.raises(ValueError, match='4 x 4 pixels, but the surface 4 x 5'):
        skia.SkiaMask(4, 4).expand(skia.SkiaSurface(4, 5), (1, 1, 1, 1))


@pytest.mark.skipif(
    sys.platform == 'darwin' and platform.machine() == 'x86_64',
    reason='reading a texture back is unreliable on the Intel CI machines')
def test_pixels_survive_the_upload_to_a_texture(roboto):
    pytest.importorskip(
        'kivy.graphics.texture', reason='needs the rest of Kivy',
        exc_type=ImportError)
    from kivy.core.window import Window
    from kivy.graphics.cgl import cgl_get_backend_name
    from kivy.graphics.texture import Texture
    if Window is None:
        pytest.skip('needs a window')
    if cgl_get_backend_name() == 'mock':
        pytest.skip('gl backend is set to mock')
    surface = skia.SkiaSurface(*SIZE)
    surface.clear((0.2, 0.4, 0.6, 0.5))
    draw(surface, roboto, (1, 0.5, 0, 0.7))
    texture = Texture.create(size=SIZE, colorfmt='rgba')
    texture.blit_buffer(surface, colorfmt='rgba', bufferfmt='ubyte')
    assert texture.pixels == bytes(surface)
    surface.resize(1, 1)  # the upload let go of the buffer
