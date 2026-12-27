"""
Unit tests for :mod:`kivy.lib.thorvg`.

These tests cover the minimal surface required by Kivy's SVG, SVG-image and
Lottie providers:

* Engine init-at-import semantics and version reporting.
* :class:`Result` enum values.
* :class:`SwCanvas` allocation, buffer protocol, add/remove/update/draw/sync.
* :class:`Picture` load (from bytes), accessible-mode, sizing, child paint
  lookup via :class:`Accessor`.
* :class:`Accessor` ID generation and SVG element-name round-tripping.
* Font registration, and text drawn with the fallback font.
* :class:`LottieAnimation` picture, metadata, frame/segment/marker/slot ops.

The tests deliberately avoid any Kivy graphics context - they exercise the
software renderer end-to-end and inspect the resulting RGBA buffer directly.

The module is skipped if the Cython extension failed to build (e.g. when
tests are run from a source tree without ThorVG), which keeps the test
suite usable on environments where ThorVG is not available.
"""

import pytest

tvg = pytest.importorskip('kivy.lib.thorvg')


# ---- test data -----------------------------------------------------------

_SVG_TWO_RECTS = (
    b'<?xml version="1.0"?>'
    b'<svg xmlns="http://www.w3.org/2000/svg" '
    b'width="64" height="32" viewBox="0 0 64 32">'
    b'<rect id="r1" x="0" y="0" width="32" height="32" fill="red"/>'
    b'<rect id="r2" x="32" y="0" width="32" height="32" fill="blue"/>'
    b'</svg>')


_LOTTIE_SINGLE_LAYER = (
    b'{"v":"5.7.1","fr":30,"ip":0,"op":60,"w":64,"h":32,"nm":"x",'
    b'"ddd":0,"assets":[],"layers":[{"ddd":0,"ind":1,"ty":4,"nm":"r",'
    b'"sr":1,"ks":{"o":{"a":0,"k":100},"r":{"a":0,"k":0},'
    b'"p":{"a":0,"k":[32,16,0]},"a":{"a":0,"k":[0,0,0]},'
    b'"s":{"a":0,"k":[100,100,100]}},"ao":0,"shapes":[{"ty":"rc",'
    b'"d":1,"s":{"a":0,"k":[32,32]},"p":{"a":0,"k":[0,0]},"r":{"a":0,"k":0}},'
    b'{"ty":"fl","c":{"a":0,"k":[1,0,0,1]},"o":{"a":0,"k":100}}],'
    b'"ip":0,"op":60,"st":0,"bm":0}]}')


# ---- engine --------------------------------------------------------------


def test_engine_version_is_1_1_4():
    res, major, minor, micro, ver = tvg.engine_version()
    assert res == tvg.Result.SUCCESS
    assert (major, minor, micro) == (1, 1, 4)
    assert ver == '1.1.4'


def test_result_enum_values():
    # Mirrors the documented Tvg_Result enum exactly so consumer providers
    # can compare against ``tvg.Result.SUCCESS`` reliably.
    assert int(tvg.Result.SUCCESS) == 0
    assert tvg.Result.UNKNOWN > tvg.Result.SUCCESS


# ---- SwCanvas ------------------------------------------------------------


def test_swcanvas_set_target_allocates_buffer():
    c = tvg.SwCanvas()
    assert c.w == 0 and c.h == 0 and c.stride == 0
    assert c.set_target(48, 24) == tvg.Result.SUCCESS
    assert (c.w, c.h, c.stride) == (48, 24, 48)
    mv = memoryview(c)
    assert mv.nbytes == 48 * 24 * 4
    # Buffer is zero-initialised before any draw.
    assert bytes(c)[:16] == b'\x00' * 16


def test_swcanvas_rejects_invalid_target():
    c = tvg.SwCanvas()
    assert c.set_target(0, 10) == tvg.Result.INVALID_ARGUMENT
    assert c.set_target(10, 0) == tvg.Result.INVALID_ARGUMENT


def test_swcanvas_set_target_resizes_buffer():
    c = tvg.SwCanvas()
    c.set_target(16, 16)
    assert memoryview(c).nbytes == 16 * 16 * 4
    c.set_target(32, 32)
    assert memoryview(c).nbytes == 32 * 32 * 4


def test_swcanvas_buffer_arr_compat_alias():
    # Existing providers call `bytes(canvas.buffer_arr)`; keep that working.
    c = tvg.SwCanvas()
    c.set_target(8, 8)
    assert bytes(c.buffer_arr) == bytes(c)


def test_swcanvas_destroy_idempotent():
    c = tvg.SwCanvas()
    c.set_target(4, 4)
    assert c.destroy() == tvg.Result.SUCCESS
    # After destroy, further operations report INVALID_ARGUMENT rather
    # than crashing.
    assert c.draw() == tvg.Result.INVALID_ARGUMENT
    assert c.sync() == tvg.Result.INVALID_ARGUMENT


# ---- Picture -------------------------------------------------------------


def test_picture_load_data_svg_and_size():
    p = tvg.Picture()
    assert p.load_data(_SVG_TWO_RECTS, 'svg') == tvg.Result.SUCCESS
    r, w, h = p.get_size()
    assert r == tvg.Result.SUCCESS
    assert (w, h) == (64.0, 32.0)


_SVG_NS = b'xmlns="http://www.w3.org/2000/svg"'


@pytest.mark.parametrize('svg, expected', [
    # Neither viewBox nor width/height, and no drawable content: ThorVG
    # sizes the picture from the content bounds, which do not exist.
    (b'<svg ' + _SVG_NS + b'/>', (0.0, 0.0)),
    (b'<svg ' + _SVG_NS + b'><g/></svg>', (0.0, 0.0)),
    # Only one explicit dimension: the other one comes from the bounds.
    (b'<svg ' + _SVG_NS + b' width="30"/>', (30.0, 0.0)),
    (b'<svg ' + _SVG_NS + b' height="40"/>', (0.0, 40.0)),
    # Control: with content, the size is the content bounds.
    (b'<svg ' + _SVG_NS + b'><rect width="10" height="20"/></svg>',
     (10.0, 20.0)),
])
def test_picture_get_size_without_viewbox_or_content(svg, expected):
    # Unpatched ThorVG returned uninitialized floats here (e.g. 2.3e25 or
    # -1.6e26) because it ignores a failed bounds computation; see
    # tools/thorvg-patches/svg-empty-content-bounds.patch.
    p = tvg.Picture()
    assert p.load_data(svg, 'svg') == tvg.Result.SUCCESS
    r, w, h = p.get_size()
    assert r == tvg.Result.SUCCESS
    assert (w, h) == expected


def test_picture_set_size_overrides_intrinsic_size():
    p = tvg.Picture()
    p.load_data(_SVG_TWO_RECTS, 'svg')
    assert p.set_size(128.0, 64.0) == tvg.Result.SUCCESS
    r, w, h = p.get_size()
    assert (w, h) == (128.0, 64.0)


def test_picture_rejects_unknown_mimetype():
    p = tvg.Picture()
    assert p.load_data(b'not-a-picture', 'garbage') != tvg.Result.SUCCESS


def test_picture_load_nonexistent_file():
    p = tvg.Picture()
    assert p.load('definitely/does/not/exist.svg') != tvg.Result.SUCCESS


# Load a document with the compiled extension in a fresh interpreter. The
# module is loaded straight from its file so this also works in the CI
# wrapper gate, where ``kivy`` is a stub package.
_LOAD_SVG_FROM_STDIN = (
    'import importlib.util, os, sys\n'
    'if sys.argv[2]:\n'
    '    os.add_dll_directory(sys.argv[2])\n'
    'spec = importlib.util.spec_from_file_location("_thorvg", sys.argv[1])\n'
    'mod = importlib.util.module_from_spec(spec)\n'
    'spec.loader.exec_module(mod)\n'
    'mod.Picture().load_data(sys.stdin.buffer.read(), "svg", None, True)\n')


@pytest.mark.parametrize('svg', [
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect',
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect',
], ids=['size', 'viewbox'])
def test_picture_load_truncated_svg_does_not_crash(svg):
    # ThorVG < 1.0.5 dereferenced a null scene when the SVG parser hit an
    # unterminated element tag, killing the process (GHSA-f863-8ghq-7h64).
    # Run it in a subprocess so a regression fails this test instead of
    # taking down the whole test run.
    import subprocess
    import sys
    from pathlib import Path
    ext_path = sys.modules['kivy.lib.thorvg._thorvg'].__file__
    # Kivy's Windows wheels keep the C++ runtime the extension needs in
    # kivy.libs. Importing kivy registers that folder; the subprocess
    # doesn't import it.
    libs = Path(ext_path).parents[3] / 'kivy.libs'
    libs_arg = str(libs) if sys.platform == 'win32' and libs.is_dir() else ''
    proc = subprocess.run(
        [sys.executable, '-c', _LOAD_SVG_FROM_STDIN, ext_path, libs_arg],
        input=svg, capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr.decode(errors='replace')


# ---- Accessor ------------------------------------------------------------


def test_accessor_generate_id_is_deterministic():
    a = tvg.Accessor()
    assert a.accessor_generate_id('foo') == a.accessor_generate_id('foo')
    assert a.accessor_generate_id('foo') != a.accessor_generate_id('bar')


def test_accessor_generate_id_is_unsigned_uint32():
    # ThorVG hashes the name to a uint32_t; about half of the output values
    # have the high bit set. The wrapper must expose the raw unsigned value
    # so that round-tripping through Picture.get_paint / Accessor.get_name
    # works for every possible hash - not just the ones that happen to fit
    # in a signed 32-bit int.
    a = tvg.Accessor()
    # Try a handful of candidate names so we almost certainly hit at least
    # one hash with the sign bit set.  Each result must be a non-negative
    # Python int within the uint32_t range.
    names = ['r1', 'r2', 'background', 'foreground', 'layer-1', 'ICON_MAIN',
             'clip_0', 'group_42', 'id_aaaaaa', 'id_zzzzzz']
    ids = [a.accessor_generate_id(n) for n in names]
    for n, hid in zip(names, ids):
        assert isinstance(hid, int), (n, type(hid))
        assert 0 <= hid <= 0xFFFFFFFF, (n, hid)
    # Sanity: at least one of those names should hash to a value above
    # INT_MAX, otherwise the test is not actually exercising the high-bit
    # path.  If this ever fires, add more names.
    assert any(hid > 0x7FFFFFFF for hid in ids), (
        'Test expected at least one high-bit hash to exercise the '
        'uint32 round-trip; got {!r}'.format(ids))


def test_accessor_walks_svg_element_ids():
    pic = tvg.Picture()
    assert pic.set_accessible(True) == tvg.Result.SUCCESS
    assert pic.load_data(_SVG_TWO_RECTS, 'svg') == tvg.Result.SUCCESS

    acc = tvg.Accessor()
    collected = []

    def visit(paint, data):
        pid = paint.get_id()
        if pid:
            collected.append(acc.get_name(pid))
        return True

    assert acc.set(pic, visit) == tvg.Result.SUCCESS
    assert 'r1' in collected and 'r2' in collected


def test_accessor_get_paint_roundtrips_by_id():
    pic = tvg.Picture()
    pic.set_accessible(True)
    pic.load_data(_SVG_TWO_RECTS, 'svg')

    acc = tvg.Accessor()
    hid = acc.accessor_generate_id('r1')
    paint = pic.get_paint(hid)
    assert paint is not None
    # The paint we fetched is the exact same child by ID.
    assert paint.get_id() == hid


def test_accessor_callback_exceptions_do_not_crash():
    pic = tvg.Picture()
    pic.load_data(_SVG_TWO_RECTS, 'svg')
    acc = tvg.Accessor()

    def boom(paint, data):
        raise RuntimeError('boom')

    # Exception is logged + traversal ends gracefully; return value != SUCCESS
    # is acceptable - the contract is just "don't crash".
    acc.set(pic, boom)


# ---- SwCanvas + Picture render end-to-end -------------------------------


def test_render_svg_produces_nonzero_pixels():
    p = tvg.Picture()
    p.load_data(_SVG_TWO_RECTS, 'svg')
    p.set_size(64.0, 32.0)

    c = tvg.SwCanvas()
    c.set_target(64, 32)
    assert c.add(p) == tvg.Result.SUCCESS
    assert c.draw(True) == tvg.Result.SUCCESS
    assert c.sync() == tvg.Result.SUCCESS

    pixels = bytes(c)
    assert any(b != 0 for b in pixels), 'buffer is all zero after draw/sync'


def test_canvas_add_transfers_ownership():
    """After Canvas.add, the Python Picture must not free its handle when
    garbage-collected while the canvas is alive.
    """
    c = tvg.SwCanvas()
    c.set_target(16, 16)
    p = tvg.Picture()
    p.load_data(_SVG_TWO_RECTS, 'svg')
    assert c.add(p) == tvg.Result.SUCCESS
    del p
    # If ownership were not correctly transferred, this draw+sync would
    # access a freed paint and typically crash the process.
    assert c.draw(True) == tvg.Result.SUCCESS
    assert c.sync() == tvg.Result.SUCCESS


# ---- Fonts ---------------------------------------------------------------


def _font_path(name):
    # kivy/data/fonts, found from the package so it also works in the CI
    # wrapper gate, where ``kivy`` is a stub without ``kivy_data_dir``.
    import os
    kivy_dir = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(tvg.__file__))))
    return os.path.join(kivy_dir, 'data', 'fonts', name)


def _render_text(family=None):
    if family is None:
        attr = ''
    elif '"' in family:
        attr = " font-family='{}'".format(family)
    else:
        attr = ' font-family="{}"'.format(family)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60">'
           '<text x="5" y="40" font-size="32"{}>Hello</text>'
           '</svg>').format(attr).encode()
    p = tvg.Picture()
    assert p.load_data(svg, 'svg') == tvg.Result.SUCCESS
    c = tvg.SwCanvas()
    c.set_target(200, 60)
    assert c.add(p) == tvg.Result.SUCCESS
    assert c.draw(True) == tvg.Result.SUCCESS
    assert c.sync() == tvg.Result.SUCCESS
    return bytes(c)


@pytest.mark.parametrize('family', [
    None, 'sans-serif', 'serif', tvg.DEFAULT_FONT_NAME,
    'Font Never Registered', "'Font Never Registered', monospace"])
def test_text_draws_with_default_font(family):
    # ThorVG draws text only with registered fonts. The fallback font
    # (DejaVu Sans) is registered at import and stands in for any
    # unregistered family.
    pixels = _render_text(family)
    assert any(pixels[3::4]), 'text drew nothing'
    assert pixels == _render_text(tvg.DEFAULT_FONT_NAME)


def test_font_load_registers_font_by_file_stem():
    assert tvg.font_load(_font_path('Roboto-Regular.ttf')) \
        == tvg.Result.SUCCESS
    pixels = _render_text('Roboto-Regular')
    assert any(pixels[3::4])
    assert pixels != _render_text(tvg.DEFAULT_FONT_NAME)


def test_font_load_data_registers_font_by_name():
    with open(_font_path('RobotoMono-Regular.ttf'), 'rb') as f:
        data = f.read()
    assert tvg.font_load_data('Kivy Test Mono', data) == tvg.Result.SUCCESS
    del data  # The binding keeps the font data alive.
    pixels = _render_text('Kivy Test Mono')
    assert any(pixels[3::4])
    assert pixels != _render_text(tvg.DEFAULT_FONT_NAME)


@pytest.fixture(scope='module')
def list_mono_font():
    with open(_font_path('RobotoMono-Regular.ttf'), 'rb') as f:
        assert tvg.font_load_data('Kivy List Mono', f.read()) \
            == tvg.Result.SUCCESS
    return 'Kivy List Mono'


@pytest.mark.parametrize('family', [
    "'Kivy List Mono', monospace",
    'Kivy List Mono, sans-serif',
    '"Kivy List Mono"',
    "Nope, 'Kivy List Mono'"])
def test_text_matches_font_family_list(list_mono_font, family):
    # SVG font-family is a list of optionally quoted names; the first
    # registered one is used. Needs Kivy's ThorVG patch
    # tools/thorvg-patches/svg-font-family-list.patch.
    pixels = _render_text(family)
    assert any(pixels[3::4])
    assert pixels == _render_text(list_mono_font)
    assert pixels != _render_text(tvg.DEFAULT_FONT_NAME)


def test_font_load_rejects_bad_input():
    assert tvg.font_load('definitely/does/not/exist.ttf') \
        != tvg.Result.SUCCESS
    # An empty buffer would ask ThorVG to unload the name instead.
    assert tvg.font_load_data('Kivy Empty', b'') \
        == tvg.Result.INVALID_ARGUMENT
    assert tvg.font_load_data('Kivy Garbage', b'not a font') \
        != tvg.Result.SUCCESS


def _render_lottie_text(font_name):
    import json
    doc = {
        'v': '5.7.1', 'fr': 30, 'ip': 0, 'op': 60, 'w': 200, 'h': 60,
        'nm': 't', 'ddd': 0, 'assets': [],
        'fonts': {'list': [{'fName': font_name, 'fFamily': font_name,
                            'fStyle': 'Regular', 'ascent': 75}]},
        'layers': [{
            'ddd': 0, 'ind': 1, 'ty': 5, 'nm': 'text', 'sr': 1,
            'ks': {'o': {'a': 0, 'k': 100}, 'r': {'a': 0, 'k': 0},
                   'p': {'a': 0, 'k': [5, 40, 0]},
                   'a': {'a': 0, 'k': [0, 0, 0]},
                   's': {'a': 0, 'k': [100, 100, 100]}},
            'ao': 0, 'ip': 0, 'op': 60, 'st': 0, 'bm': 0,
            't': {'d': {'k': [{'s': {'s': 32, 'f': font_name, 't': 'Hello',
                                     'j': 0, 'tr': 0, 'lh': 38, 'ls': 0,
                                     'fc': [0, 0, 0]},
                               't': 0}]},
                  'p': {}, 'm': {'g': 1, 'a': {'a': 0, 'k': [0, 0]}},
                  'a': []}}]}
    a = tvg.LottieAnimation()
    pic = a.get_picture()
    assert pic.load_data(json.dumps(doc).encode(), 'lottie') \
        == tvg.Result.SUCCESS
    c = tvg.SwCanvas()
    c.set_target(200, 60)
    assert c.add(pic) == tvg.Result.SUCCESS
    assert c.draw(True) == tvg.Result.SUCCESS
    assert c.sync() == tvg.Result.SUCCESS
    return bytes(c)


@pytest.mark.parametrize('font_name', [
    tvg.DEFAULT_FONT_NAME, 'Font Never Registered'])
def test_lottie_text_draws_with_default_font(font_name):
    # Lottie text layers use the same registered fonts as SVG <text>.
    pixels = _render_lottie_text(font_name)
    assert any(pixels[3::4]), 'text drew nothing'
    assert pixels == _render_lottie_text(tvg.DEFAULT_FONT_NAME)


# ---- LottieAnimation -----------------------------------------------------


def test_lottie_load_metadata():
    a = tvg.LottieAnimation()
    pic = a.get_picture()
    assert pic is not None
    assert pic.load_data(_LOTTIE_SINGLE_LAYER, 'lottie') == tvg.Result.SUCCESS

    r, dur = a.get_duration()
    assert r == tvg.Result.SUCCESS and dur > 0
    r, total = a.get_total_frame()
    assert r == tvg.Result.SUCCESS and total > 0


def test_lottie_set_frame_and_segment():
    a = tvg.LottieAnimation()
    a.get_picture().load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    _, total = a.get_total_frame()

    # ThorVG skips a no-op frame change and returns INSUFFICIENT_CONDITION.
    # That is fine from the provider's perspective - the contract is simply
    # "either accepted or explicitly rejected as a no-op".
    ok = (tvg.Result.SUCCESS, tvg.Result.INSUFFICIENT_CONDITION)
    assert a.set_frame(0.0) in ok
    assert a.set_frame(total / 2) in ok
    assert a.set_frame(total - 1) in ok
    assert a.set_segment(0.0, total) == tvg.Result.SUCCESS


def test_lottie_markers_count_zero_for_unmarked_file():
    a = tvg.LottieAnimation()
    a.get_picture().load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    r, cnt = a.get_markers_cnt()
    assert r == tvg.Result.SUCCESS
    assert cnt == 0


def test_lottie_slot_apply_and_del():
    # Test file has no slots; gen_slot with empty-ish data returns 0.
    a = tvg.LottieAnimation()
    a.get_picture().load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    # Passing empty or malformed slot data should not crash.
    slot_id = a.gen_slot(b'')
    assert isinstance(slot_id, int)
    # ThorVG returns a ``uint32_t``; the wrapper must expose it as an
    # unsigned Python int so that apply_slot / del_slot can round-trip
    # every possible hash (including those with the high bit set).
    assert 0 <= slot_id <= 0xFFFFFFFF
    if slot_id:
        # If ThorVG somehow accepted an empty slot (unlikely), the round-trip
        # should still succeed.
        assert a.del_slot(slot_id) == tvg.Result.SUCCESS


def test_lottie_slot_accepts_high_bit_handle_without_overflow():
    # Direct regression check: apply_slot / del_slot must accept Python ints
    # in the full uint32_t range (0..2^32 - 1) without raising OverflowError,
    # even when the animation has no such slot (the C API will return an
    # error code, which is fine - we only care that the Python -> C
    # conversion does not blow up on values > INT_MAX).
    a = tvg.LottieAnimation()
    a.get_picture().load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    high_bit_handle = 0xDEADBEEF  # 3_735_928_559 > INT_MAX
    # These must not raise; return value is allowed to be any Result.
    a.apply_slot(high_bit_handle)
    a.del_slot(high_bit_handle)


def test_lottie_set_quality_clamps_range():
    a = tvg.LottieAnimation()
    a.get_picture().load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    assert a.set_quality(-10) == tvg.Result.SUCCESS
    assert a.set_quality(200) == tvg.Result.SUCCESS
    assert a.set_quality(50) == tvg.Result.SUCCESS


def test_lottie_render_produces_nonzero_pixels():
    a = tvg.LottieAnimation()
    pic = a.get_picture()
    pic.load_data(_LOTTIE_SINGLE_LAYER, 'lottie')
    pic.set_size(64.0, 32.0)

    c = tvg.SwCanvas()
    c.set_target(64, 32)
    c.add(pic)
    a.set_frame(0.0)
    assert c.draw(True) == tvg.Result.SUCCESS
    assert c.sync() == tvg.Result.SUCCESS
    assert any(b != 0 for b in bytes(c))
