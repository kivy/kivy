"""
Tests for the ThorVG SVG image provider.

Coverage:
- _apply_min_raster_size() logic (no OpenGL, no thorvg required)
- _parse_uri_params() helper (no OpenGL, no thorvg required)
- Updated _provider_uri_re regex with optional [params] block
- Config [svg] default_size default value
- Integration: load an SVG file (skipped if the internal ``kivy.lib.thorvg``
  Cython extension was not compiled with this build of Kivy)
- Integration: render_size kwarg is honoured
"""

import os
import pytest

# SVGs bundled with Kivy's examples (examples/svg/).
# tiger.svg is used for most integration tests because it has large native
# dimensions (900×900), which makes the size-floor logic easy to assert.
# house.svg / mail.svg / settings.svg are 24×24 Lucide icons used for
# small-SVG upscaling tests.
_SVG_PATH = os.path.join(
    os.path.dirname(__file__),
    '..', '..', 'examples', 'svg', 'tiger.svg',
)


# ---------------------------------------------------------------------------
# _apply_min_raster_size
# ---------------------------------------------------------------------------

class TestApplyMinRasterSize:
    """Pure unit tests - no OpenGL, no ThorVG extension required."""

    @pytest.fixture(autouse=True)
    def import_helper(self):
        from kivy.core.image.img_thorvg_svg import _apply_min_raster_size
        self.fn = _apply_min_raster_size

    def test_both_above_min_unchanged(self):
        assert self.fn(600, 800, min_size=512) == (600, 800)

    def test_both_equal_min_unchanged(self):
        assert self.fn(512, 512, min_size=512) == (512, 512)

    def test_landscape_short_dimension_scaled(self):
        w, h = self.fn(1024, 256, min_size=512)
        assert h == 512
        assert w == 2048

    def test_portrait_short_dimension_scaled(self):
        w, h = self.fn(256, 1024, min_size=512)
        assert w == 512
        assert h == 2048

    def test_square_below_min_scaled(self):
        w, h = self.fn(128, 128, min_size=512)
        assert w == 512
        assert h == 512

    def test_zero_width_returns_min_square(self):
        assert self.fn(0, 400, min_size=512) == (512, 512)

    def test_zero_height_returns_min_square(self):
        assert self.fn(400, 0, min_size=512) == (512, 512)

    def test_negative_dims_return_min_square(self):
        assert self.fn(-10, -10, min_size=512) == (512, 512)

    def test_custom_min_size(self):
        w, h = self.fn(64, 64, min_size=256)
        assert w == 256
        assert h == 256

    def test_result_is_always_int(self):
        w, h = self.fn(100.5, 200.5, min_size=512)
        assert isinstance(w, int)
        assert isinstance(h, int)

    def test_above_max_size_scaled_down_preserving_aspect_ratio(self):
        assert self.fn(100000, 50000, min_size=512, max_size=4096) == (
            4096, 2048)
        assert self.fn(50000, 100000, min_size=512, max_size=4096) == (
            2048, 4096)

    def test_small_svg_floor_unchanged_with_max_size(self):
        assert self.fn(24, 24, min_size=512, max_size=4096) == (512, 512)

    def test_min_size_above_max_size_clamped(self):
        assert self.fn(24, 24, min_size=8192, max_size=4096) == (4096, 4096)

    def test_extreme_aspect_ratio_clamped_to_at_least_one(self):
        assert self.fn(100000, 1, min_size=512, max_size=4096) == (4096, 1)
        assert self.fn(1, 100000, min_size=512, max_size=4096) == (1, 4096)

    def test_upscale_past_max_size_clamped(self):
        assert self.fn(1024, 10, min_size=512, max_size=4096) == (4096, 40)

    def test_zero_dims_clamped_to_max_size(self):
        assert self.fn(0, 0, min_size=8192, max_size=4096) == (4096, 4096)

    def test_max_size_zero_disables_the_cap(self):
        assert self.fn(100000, 50000, min_size=512, max_size=0) == (
            100000, 50000)
        assert self.fn(24, 24, min_size=512, max_size=0) == (512, 512)


# ---------------------------------------------------------------------------
# Config default
# ---------------------------------------------------------------------------

class TestConfigDefaultSize:
    """Verify the [svg] section default is registered correctly."""

    def test_svg_default_size_is_512(self):
        from kivy.config import Config
        assert Config.getint('svg', 'default_size') == 512

    def test_svg_max_size_is_4096(self):
        from kivy.config import Config
        assert Config.getint('svg', 'max_size') == 4096

    def test_svg_section_exists(self):
        from kivy.config import Config
        assert Config.has_section('svg')


# ---------------------------------------------------------------------------
# Integration tests (require the compiled kivy.lib.thorvg extension and an
# OpenGL context)
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def kivy_window():
    """Initialize a Kivy Window so textures can be created."""
    from kivy.core.window import Window
    yield Window


@pytest.fixture(scope='module')
def thorvg():
    """Skip the whole module if this build of Kivy has no ThorVG extension.

    ``kivy.lib.thorvg`` is compiled into Kivy by ``setup.py`` when the
    ThorVG C headers are available at build time. If it's missing the
    SVG provider falls back to a silent no-op, so integration tests that
    assume SVGs can be rasterized have to be skipped.
    """
    return pytest.importorskip('kivy.lib.thorvg._thorvg')


@pytest.fixture
def svg_path():
    path = os.path.abspath(_SVG_PATH)
    if not os.path.exists(path):
        pytest.skip('Example SVG not found: %s' % path)
    return path


class TestThorvgSvgLoad:
    """Integration tests - require kivy.lib.thorvg and kivy_window."""

    def test_loader_is_registered(self, thorvg):
        from kivy.core.image import ImageLoader
        names = [
            getattr(ldr, '_provider_name', None)
            for ldr in ImageLoader.loaders
        ]
        assert 'thorvg_svg' in names

    def test_load_returns_image_data(self, thorvg, kivy_window, svg_path):
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        loader = ImageLoaderThorvgSvg(svg_path, ext='svg')
        frames = loader.load(svg_path)
        assert frames is not None
        assert len(frames) == 1
        frame = frames[0]
        assert frame.width > 0
        assert frame.height > 0
        assert frame.fmt == 'rgba'

    @pytest.mark.parametrize('svg', [
        b'<svg xmlns="http://www.w3.org/2000/svg"/>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><g/></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" width="30"/>',
    ])
    def test_resolve_size_without_size_or_content_uses_floor(
            self, thorvg, svg):
        """No viewBox, no full width/height and nothing drawable: ThorVG
        reports a zero dimension, so the floor size is used as a square
        instead of a random size."""
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        from kivy.lib.thorvg import Picture, Result
        picture = Picture()
        assert picture.load_data(svg, 'svg') == Result.SUCCESS
        assert ImageLoaderThorvgSvg._resolve_size(picture, 100) == (100, 100)

    def test_resolve_size_clamps_huge_svg_to_max_size(
            self, thorvg, monkeypatch):
        from kivy.config import Config
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        from kivy.lib.thorvg import Picture, Result

        monkeypatch.setitem(Config['svg'], 'max_size', '4096')
        svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" '
            b'width="100000" height="50000"/>'
        )
        picture = Picture()
        assert picture.load_data(svg, 'svg') == Result.SUCCESS
        assert ImageLoaderThorvgSvg._resolve_size(picture, None) == (
            4096, 2048)

    def test_resolve_size_clamps_render_size_above_max_with_debug_log(
            self, thorvg, monkeypatch):
        from kivy.config import Config
        from kivy.core.image import img_thorvg_svg
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        from kivy.lib.thorvg import Picture, Result

        monkeypatch.setitem(Config['svg'], 'max_size', '4096')
        messages = []
        monkeypatch.setattr(
            img_thorvg_svg.Logger, 'debug',
            lambda msg, *args: messages.append(msg % args if args else msg),
        )
        svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" '
            b'width="24" height="24"/>'
        )
        picture = Picture()
        assert picture.load_data(svg, 'svg') == Result.SUCCESS
        assert ImageLoaderThorvgSvg._resolve_size(picture, 8192) == (
            4096, 4096)
        assert any('max_size' in m for m in messages)

    def test_resolve_size_logs_when_the_floor_pushes_past_max_size(
            self, thorvg, monkeypatch):
        """The floor applies to the shorter side, so a request below
        max_size can still be capped: 72x24 asked for [size=2048] resolves to
        6144x2048 and comes back capped."""
        from kivy.config import Config
        from kivy.core.image import img_thorvg_svg
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        from kivy.lib.thorvg import Picture, Result

        monkeypatch.setitem(Config['svg'], 'max_size', '4096')
        messages = []
        monkeypatch.setattr(
            img_thorvg_svg.Logger, 'debug',
            lambda msg, *args: messages.append(msg % args if args else msg),
        )
        svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" '
            b'width="72" height="24"/>'
        )
        picture = Picture()
        assert picture.load_data(svg, 'svg') == Result.SUCCESS
        assert ImageLoaderThorvgSvg._resolve_size(picture, 2048) == (
            4096, 1365)
        assert any('capped' in m and 'max_size' in m for m in messages)

    def test_default_size_applied_when_svg_is_small(
            self, thorvg, kivy_window):
        """An SVG with tiny native dimensions must be upscaled to default_size."""
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        from kivy.config import Config
        min_size = Config.getint('svg', 'default_size')

        # house.svg is a 24×24 Lucide icon — well below the 512 default.
        small_path = os.path.abspath(os.path.join(
            os.path.dirname(__file__),
            '..', '..', 'examples', 'svg', 'house.svg',
        ))
        if not os.path.exists(small_path):
            pytest.skip('examples/svg/house.svg not found')

        loader = ImageLoaderThorvgSvg(small_path, ext='svg')
        frames = loader.load(small_path)
        frame = frames[0]
        assert min(frame.width, frame.height) >= min_size

    def test_render_size_kwarg_overrides_default(
            self, thorvg, kivy_window, svg_path):
        """render_size acts as a per-image floor passed via __init__."""
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        # tiger.svg is 900x900 — floor of 128 is smaller, so native size wins.
        loader_small_floor = ImageLoaderThorvgSvg(
            svg_path, ext='svg', render_size=128)
        frame = loader_small_floor._data[0]
        assert max(frame.width, frame.height) >= 128

        # floor of 1024 exceeds native 900 — image should be scaled up.
        loader_large_floor = ImageLoaderThorvgSvg(
            svg_path, ext='svg', render_size=1024)
        frame = loader_large_floor._data[0]
        assert max(frame.width, frame.height) == 1024

    def test_coreimage_loads_svg(self, thorvg, kivy_window, svg_path):
        from kivy.core.image import Image as CoreImage
        img = CoreImage(svg_path, nocache=True)
        assert img.texture is not None
        assert img.texture.width > 0
        assert img.texture.height > 0

    def test_uri_with_size_param_loads(self, thorvg, kivy_window, svg_path):
        """size= acts as a minimum floor: native size wins when it is larger."""
        from kivy.core.image import Image as CoreImage
        # tiger.svg has a native size of 900x900 which exceeds the floor of 64;
        # the image should load at its native size, not be shrunk.
        uri_small_floor = '@image_provider:thorvg_svg[size=64](%s)' % svg_path
        img = CoreImage(uri_small_floor, nocache=True)
        assert img.texture is not None
        assert max(img.texture.width, img.texture.height) >= 64

        # When the floor exceeds the native size the image is scaled up.
        uri_large_floor = '@image_provider:thorvg_svg[size=1024](%s)' % svg_path
        img2 = CoreImage(uri_large_floor, nocache=True)
        assert img2.texture is not None
        assert max(img2.texture.width, img2.texture.height) == 1024

    def test_rectangle_source_uri_with_size_param(
            self, thorvg, kivy_window, svg_path):
        """Rectangle resolves its source with resource_find() first."""
        from kivy.graphics import Canvas, Rectangle
        # house.svg is 24x24, so the floor decides the size. Do not use 64
        # here: the texture shown for a missing file is 64x64.
        house_svg = os.path.join(os.path.dirname(svg_path), 'house.svg')
        with Canvas():
            rect = Rectangle(
                source='@image_provider:thorvg_svg[size=128](%s)' % house_svg)
        assert rect.texture.size == (128, 128)


# ThorVG rejects this markup cleanly.  Do not use truncated SVG markup here:
# ThorVG can crash the process on unterminated documents.
_NOT_SVG = b'<html/>'


@pytest.fixture
def bad_svg_path(tmp_path):
    path = tmp_path / 'not_really.svg'
    path.write_bytes(_NOT_SVG)
    return str(path)


class TestThorvgSvgLoadFailure:
    """A document ThorVG cannot parse must raise, so that ImageLoader moves
    on to the next SVG-capable loader instead of accepting empty data."""

    def test_unparseable_file_raises(self, thorvg, bad_svg_path):
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        with pytest.raises(ValueError):
            ImageLoaderThorvgSvg(bad_svg_path, ext='svg')

    def test_unparseable_data_raises(self, thorvg):
        from io import BytesIO
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg
        with pytest.raises(ValueError):
            ImageLoaderThorvgSvg(
                '__inline__', ext='svg', inline=True,
                rawdata=BytesIO(_NOT_SVG))

    def test_imageloader_falls_back_to_next_svg_loader(
            self, thorvg, bad_svg_path, monkeypatch):
        from kivy.core.image import ImageLoader, ImageLoaderBase
        from kivy.core.image.img_thorvg_svg import ImageLoaderThorvgSvg

        class FallbackSvgLoader(ImageLoaderBase):
            _provider_name = 'fallback_svg'

            @staticmethod
            def extensions():
                return ('svg', )

            def load(self, filename):
                return ['fallback']

        monkeypatch.setattr(
            ImageLoader, 'loaders', [ImageLoaderThorvgSvg, FallbackSvgLoader])
        result = ImageLoader.load(bad_svg_path, nocache=True)
        assert isinstance(result, FallbackSvgLoader)


class TestThorvgSvgCacheKey:
    """Acceptance tests for SVG texture cache key isolation (#9616)."""

    @pytest.fixture
    def house_svg(self):
        from kivy.cache import Cache

        Cache.remove('kv.image')
        Cache.remove('kv.texture')
        path = os.path.abspath(os.path.join(
            os.path.dirname(__file__),
            '..', '..', 'examples', 'svg', 'house.svg',
        ))
        if not os.path.exists(path):
            pytest.skip(f'Example SVG not found: {path}')
        yield path
        Cache.remove('kv.image')
        Cache.remove('kv.texture')

    def test_plain_then_sized_uri_svg(self, thorvg, kivy_window, house_svg):
        from kivy.core.image import Image as CoreImage

        a = CoreImage(house_svg)
        b = CoreImage(f'@image_provider:thorvg_svg[size=1024]({house_svg})')
        assert a.texture.size == (512, 512)
        assert b.texture.size == (1024, 1024)

    def test_sized_uri_then_plain_svg(self, thorvg, kivy_window, house_svg):
        from kivy.core.image import Image as CoreImage

        b = CoreImage(f'@image_provider:thorvg_svg[size=1024]({house_svg})')
        a = CoreImage(house_svg)
        assert b.texture.size == (1024, 1024)
        assert a.texture.size == (512, 512)

    def test_two_plain_loads_return_same_cached_texture(
            self, thorvg, kivy_window, house_svg):
        from kivy.core.image import Image as CoreImage

        a = CoreImage(house_svg)
        b = CoreImage(house_svg)
        assert a.texture is b.texture

    def test_sized_uri_after_context_reload(
            self, thorvg, kivy_window, house_svg):
        from kivy.core.image import Image as CoreImage
        from kivy.graphics.context import get_context
        from kivy.utils import platform

        if platform == 'macosx':
            pytest.skip('get_context().reload() fails on macOS CI')

        a = CoreImage(f'@image_provider:thorvg_svg[size=64]({house_svg})')
        pixels = a.texture.pixels
        get_context().reload()
        assert a.texture.pixels == pixels


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
