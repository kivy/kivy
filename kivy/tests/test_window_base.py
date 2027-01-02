import math
import os
import struct
import sys
import tempfile
import threading
import types
import zlib
from itertools import product
from unittest import mock

import pytest

from kivy import setupconfig
from kivy.tests import GraphicUnitTest
from kivy.tests.common import requires_graphics, UTMotionEvent
from kivy.logger import LoggerHistory


class WindowBaseTest(GraphicUnitTest):

    def test_move_notifies_position_without_recreating_window(self):
        win = self.Window
        left, top = mock.Mock(), mock.Mock()
        win.bind(left=left, top=top)
        try:
            with mock.patch.object(win, '_get_window_pos',
                                   return_value=(120, 80)):
                win.dispatch('on_move')
            left.assert_called_once_with(win, 120)
            top.assert_called_once_with(win, 80)
            assert not win.trigger_create_window.is_triggered
        finally:
            win.unbind(left=left, top=top)

    def test_custom_titlebar_updates_window_border(self):
        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            pytest.skip('custom_titlebar is only implemented for SDL3')
        assert not win.custom_titlebar and not win.borderless
        real_win = win._win
        win._win = mock.Mock(wraps=real_win)
        set_border_state = win._win.set_border_state
        try:
            win.custom_titlebar = True
            self.advance_frames(1)
            set_border_state.assert_called_with(True)
            win.custom_titlebar = False
            self.advance_frames(1)
            set_border_state.assert_called_with(False)
        finally:
            win._win = real_win
            win.custom_titlebar = False
            real_win.set_border_state(win.borderless)

    def test_custom_titlebar_toggle_updates_drag_area(self):
        from kivy.uix.widget import Widget

        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            pytest.skip('custom_titlebar is only implemented for SDL3')
        real_win = win._win
        win._win = mock.Mock(wraps=real_win)
        set_titlebar = win._win.set_custom_titlebar
        titlebar = Widget()
        try:
            win.custom_titlebar = True
            set_titlebar.assert_not_called()
            win.set_custom_titlebar(titlebar)
            set_titlebar.assert_called_once_with(titlebar)
            win.custom_titlebar = False
            set_titlebar.assert_called_with(None)
            win.custom_titlebar = True
            set_titlebar.assert_called_with(titlebar)
        finally:
            win.custom_titlebar = False
            win._win = real_win
            win.titlebar_widget = None
            real_win.set_border_state(win.borderless)

    def test_set_custom_titlebar_returns_whether_it_worked(self):
        from kivy.uix.widget import Widget

        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            pytest.skip('custom_titlebar is only implemented for SDL3')
        real_win = win._win
        titlebar = Widget()
        try:
            assert win.set_custom_titlebar(titlebar) is False
            win.custom_titlebar = True
            assert win.set_custom_titlebar(titlebar) is True
            # SDL returns false where the video driver has no hit test.
            win._win = mock.Mock(wraps=real_win)
            win._win.set_custom_titlebar.side_effect = lambda widget: 0
            assert win.set_custom_titlebar(titlebar) is False
        finally:
            win._win = real_win
            win.custom_titlebar = False
            win.titlebar_widget = None
            real_win.set_border_state(win.borderless)

    def test_custom_titlebar_drag_area_uses_pixels(self):
        from kivy.uix.widget import Widget

        if type(self.Window).__name__ != 'WindowSDL':
            pytest.skip('custom_titlebar is only implemented for SDL3')
        from kivy.core.window._window_sdl3 import is_titlebar_drag_point

        # SDL reports points, while widgets are placed in pixels.
        for density in (1., 1.5, 2.):
            def scaled(*values):
                return [value * density for value in values]

            titlebar = Widget(pos=scaled(0, 500), size=scaled(400, 40))
            button = Widget(pos=scaled(300, 500), size=scaled(100, 40))
            button.draggable = False
            titlebar.add_widget(button)

            assert is_titlebar_drag_point(titlebar, 200, 520, density)
            assert not is_titlebar_drag_point(titlebar, 350, 520, density)
            assert not is_titlebar_drag_point(titlebar, 200, 400, density)

            # The app decides, with a point in the widget's coordinates.
            for drag in (True, False):
                titlebar.in_drag_area = mock.Mock(return_value=drag)
                assert is_titlebar_drag_point(
                    titlebar, 350, 520, density) is drag
                titlebar.in_drag_area.assert_called_once_with(
                    *scaled(350, 520))

    def test_window_is_created_without_border_for_custom_titlebar(self):
        class SetupCalled(Exception):
            pass

        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            pytest.skip('custom_titlebar is only implemented for SDL3')
        real_win = win._win
        win._win = mock.Mock()
        # Stop before a second window and canvas are created.
        win._win.setup_window.side_effect = SetupCalled
        win.initialized = False
        try:
            for custom_titlebar in (True, False):
                win.custom_titlebar = custom_titlebar
                with pytest.raises(SetupCalled):
                    win.create_window()
                borderless = win._win.setup_window.call_args.args[4]
                assert borderless is custom_titlebar
        finally:
            win.custom_titlebar = False
            win.trigger_create_window.cancel()
            win.initialized = True
            win._win = real_win

    def test_to_normalized_pos(self):
        win = self.Window
        old_system_size = win.system_size[:]
        win.system_size = w, h = type(old_system_size)((320, 240))
        try:
            for x, y in product([0, 319, 50, 51], [0, 239, 50, 51]):
                expected_sx = x / (w - 1.0)
                expected_sy = y / (h - 1.0)
                result_sx, result_sy = win.to_normalized_pos(x, y)
                assert result_sx == expected_sx
                assert result_sy == expected_sy
        finally:
            win.system_size = old_system_size

    def test_children_observer_readding_widget_adds_canvas_once(self):
        # The Inspector keeps itself on top by removing and re-adding itself
        # from a `children` observer, while add_widget() is still running.
        from kivy.uix.widget import Widget

        win = self.Window
        widget = Widget()
        state = {'busy': False}

        def bring_to_top(instance, children):
            if state['busy'] or widget not in children:
                return
            state['busy'] = True
            win.remove_widget(widget)
            win.add_widget(widget)
            state['busy'] = False

        win.bind(children=bring_to_top)
        try:
            win.add_widget(widget)
            assert win.children.count(widget) == 1
            assert win.canvas.children.count(widget.canvas) == 1
            win.remove_widget(widget)
            assert widget not in win.children
            assert widget.canvas not in win.canvas.children
        finally:
            win.unbind(children=bring_to_top)
            win.remove_widget(widget)


class WindowSoftinputTest(GraphicUnitTest):
    """softinput_mode with a mobile system keyboard (kivy/kivy#9363)."""

    def setUp(self):
        super().setUp()
        from kivy.uix.widget import Widget

        win = self.Window
        self._kb = {'height': 0.0}
        mobile = types.ModuleType('kivy.mobile')
        mobile.get_keyboard_height = lambda: self._kb['height']
        self._patches = [
            mock.patch.dict(sys.modules, {'kivy.mobile': mobile}),
            mock.patch('kivy.core.window.platform', 'android'),
        ]
        for p in self._patches:
            p.start()
        self.target = Widget(size_hint=(None, None), size=(100, 40))
        win.add_widget(self.target)
        win.softinput_mode = 'below_target'

    def tearDown(self):
        win = self.Window
        self.show_keyboard(0, target=None)
        win.softinput_mode = ''
        win.remove_widget(self.target)
        for p in reversed(self._patches):
            p.stop()
        win._keyboard_changed = not win._keyboard_changed
        super().tearDown()

    def show_keyboard(self, height, target):
        """Settle the IME at *height* without waiting for the animation."""
        win = self.Window
        win._system_keyboard.target = target
        self._kb['height'] = height
        win._kheight = height
        win._keyboard_changed = not win._keyboard_changed
        win.update_viewport()

    def drawn_offset(self):
        return self.Window.render_context['modelview_mat'].get()[13]

    def touch_y(self, y):
        win = self.Window
        w, h = win.unrotated_size
        me = UTMotionEvent('unittest', 1, {'x': 0.5, 'y': y / (h - 1.0)})
        win.transform_motion_event_2d(me)
        return me.y

    def test_target_above_keyboard_is_not_offset(self):
        self.target.y = 150
        self.show_keyboard(100, target=self.target)
        assert self.Window.keyboard_height == 100
        assert self.drawn_offset() == 0
        assert self.touch_y(170) == pytest.approx(170)

    def test_target_behind_keyboard_touch_follows_content(self):
        self.target.y = 20
        self.show_keyboard(100, target=self.target)
        assert self.drawn_offset() == 80
        # a tap on the drawn target lands on the widget
        assert self.target.collide_point(0, self.touch_y(20 + 80 + 10))

    def test_no_target_is_not_offset(self):
        # focus was lost but keyboard_height has not caught up yet
        self.target.y = 150
        self.show_keyboard(100, target=None)
        assert self.drawn_offset() == 0
        assert self.touch_y(170) == pytest.approx(170)

    def test_android_keyboard_height_cached_when_idle(self):
        win = self.Window
        calls = []
        sys.modules['kivy.mobile'].get_keyboard_height = (
            lambda: (calls.append(1) or 42.0)
        )
        try:
            win._system_keyboard.target = None
            win._mobile_kheight = None
            assert win.keyboard_height == 0.0
            assert calls == []

            win._on_mobile_keyboard_height(320.0)
            assert win.keyboard_height == 320.0
            assert calls == []
        finally:
            win._mobile_kheight = None

    def test_request_and_release_toggle_mobile_polling(self):
        win = self.Window
        events = []
        with mock.patch.object(
            win, '_set_mobile_keyboard_polling', side_effect=events.append
        ):
            # an earlier test may have left a keyboard requested
            win.release_keyboard()
            events.clear()

            # System keyboard with and without callback
            kb = win.request_keyboard(None, self.target)
            kb.release()
            assert events == [True, False]

            events.clear()
            kb = win.request_keyboard(lambda: None, self.target)
            kb.release()
            assert events == [True, False]

            # VKeyboard / dock mode
            events.clear()
            with mock.patch.object(win, 'allow_vkeyboard', True):
                kb = win.request_keyboard(lambda: None, self.target)
                kb.release()
                assert events == [True, False]

    def test_vkeyboard_height_is_already_target_relative(self):
        win = self.Window
        with mock.patch.object(win, 'allow_vkeyboard', True):
            self.show_keyboard(60, target=None)
            assert self.drawn_offset() == 60
            assert self.touch_y(170) == pytest.approx(110)

    def test_system_pan_leaves_content_in_place(self):
        win = self.Window
        self.target.y = 20
        with mock.patch.object(win, '_system_pans_softinput', True):
            for mode in ('pan', 'below_target'):
                win.softinput_mode = mode
                self.show_keyboard(100, target=self.target)
                assert self.drawn_offset() == 0, mode
                assert self.touch_y(30) == pytest.approx(30), mode

    def test_system_pan_viewport_before_keyboards_configured(self):
        # create_window() calls update_viewport() before
        # configure_keyboards() sets allow_vkeyboard
        win = self.Window
        win.softinput_mode = ''
        allow_vkeyboard = win.allow_vkeyboard
        del win.allow_vkeyboard
        try:
            with mock.patch.object(win, '_system_pans_softinput', True):
                win.update_viewport()
        finally:
            win.allow_vkeyboard = allow_vkeyboard

    def test_system_pan_keeps_vkeyboard_offset(self):
        win = self.Window
        with mock.patch.object(win, '_system_pans_softinput', True), \
                mock.patch.object(win, 'allow_vkeyboard', True):
            self.show_keyboard(60, target=None)
            assert self.drawn_offset() == 60


class WindowScreenshotTest(GraphicUnitTest):

    @requires_graphics
    def test_screenshot_saves_png(self):
        Image = pytest.importorskip('PIL.Image')
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget

        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            pytest.skip('Window.screenshot() is only implemented for SDL3')

        # A blue top-left quadrant on red catches flipped or garbled rows.
        win.clearcolor = (1, 0, 0, 1)
        widget = Widget()
        with widget.canvas:
            Color(0, 0, 1, 1)
            Rectangle(pos=(0, win.height / 2),
                      size=(win.width / 2, win.height / 2))
        win.add_widget(widget)
        try:
            # Take the screenshot after the frame was presented, when the
            # back buffer may be undefined (e.g. ANGLE/Metal).
            self.advance_frames(2)
            with tempfile.TemporaryDirectory() as tmpdir:
                path = win.screenshot(name=os.path.join(tmpdir, 'shot.png'))
                assert os.path.exists(path)
                with Image.open(path) as img:
                    img = img.convert('RGB')
                    w, h = img.size
                    assert (w, h) == tuple(win.size)
                    assert img.getpixel((w // 4, h // 4)) == (0, 0, 255)
                    assert img.getpixel((3 * w // 4, h // 4)) == (255, 0, 0)
                    assert img.getpixel((w // 4, 3 * h // 4)) == (255, 0, 0)
                    assert img.getpixel((3 * w // 4, 3 * h // 4)) == (
                        255, 0, 0)
        finally:
            win.remove_widget(widget)


class WindowRotationTest(GraphicUnitTest):

    def test_rotation_sizes(self):
        win = self.Window
        win.system_size = 320, 240

        for rotation in (0, 90, 180, 270):
            win.rotation = rotation

            # Comparison should be performed with unrotated size
            # as it also takes into account the window density
            w, h = win.unrotated_size
            if rotation in (90, 270):
                w, h = h, w

            assert win.size == (w, h)


class WindowUnrotatedSizeTest(GraphicUnitTest):

    def test_unrotated_size(self):
        win = self.Window
        win.system_size = 320, 240

        # This is automatically set by the window provider, but we can
        # force it manually for this specific test
        win._density = 3.0

        assert win.unrotated_size == (960, 720)


class WindowSizeTest(GraphicUnitTest):

    def test_window_size_property(self):
        win = self.Window

        # Test that setting the size property to 100, 100
        # sets the system_size to 100, 100 when the window is not rotated
        # and the density is 1.0
        win.rotation = 0
        win._density = 1.0
        win.size = 100, 100
        assert win.system_size == [100, 100]

        # Test that setting the size property to 100, 50 sets the system_size
        # to 50, 100 when the window is rotated 90 degrees and the density is
        # 1.0
        win.rotation = 90
        win._density = 1.0
        win.size = 100, 50
        assert win.system_size == [50, 100]

        # Test that setting the size property to 200, 100 sets the system_size
        # to 100, 50 when the window is unrotated and the density is 2.0
        win.rotation = 0
        win._density = 2.0
        win.size = 200, 100
        assert win.system_size == [100, 50]

        # Test that setting the size property to 100, 200 sets the system_size
        # to 100, 50 when the window is rotated 90 degrees and the density is
        # 2.0
        win.rotation = 90
        win._density = 2.0
        win.size = 100, 200
        assert win.system_size == [100, 50]


class WindowOpacityTest(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        self._prev_window_opacity = self.Window.opacity
        self._prev_history = LoggerHistory.history[:]

    def tearDown(self):
        self.Window.opacity = self._prev_window_opacity
        LoggerHistory.history[:] = self._prev_history
        super().tearDown()

    def get_new_opacity_value(self):
        opacity = self.Window.opacity
        opacity = opacity - 0.1 if opacity >= 0.9 else opacity + 0.1
        return round(opacity, 2)

    def check_opacity_support(self):
        LoggerHistory.clear_history()
        self.Window.opacity = self.get_new_opacity_value()
        return not LoggerHistory.history

    def test_window_opacity_property(self):
        if self.check_opacity_support():
            opacity = self.get_new_opacity_value()
            self.Window.opacity = opacity
            self.assertEqual(self.Window.opacity, opacity)

    def test_window_opacity_reports_success_and_failure(self):
        win = self.Window
        if type(win).__name__ != 'WindowSDL':
            self.skipTest('Window.opacity is only implemented for SDL3')
        opacity = self.get_new_opacity_value()
        observer = mock.Mock()
        win.bind(opacity=observer)
        LoggerHistory.clear_history()
        try:
            win.opacity = opacity
        finally:
            win.unbind(opacity=observer)
        # Ask SDL, as some video drivers can't change the opacity.
        applied = math.isclose(
            win._win.get_window_opacity(), opacity, abs_tol=1e-5)
        assert observer.called is applied
        assert bool(LoggerHistory.history) is not applied

        # Without a window, SDL refuses the change.
        LoggerHistory.clear_history()
        assert type(win._win)().set_window_opacity(opacity) is False
        assert LoggerHistory.history

    def test_window_opacity_clamping_positive(self):
        if self.check_opacity_support():
            self.Window.opacity = 1.5
            self.assertEqual(self.Window.opacity, 1.0)

    def test_window_opacity_clamping_negative(self):
        if self.check_opacity_support():
            self.Window.opacity = -1.5
            self.assertEqual(self.Window.opacity, 0.0)


class WindowSDLFailureTest(GraphicUnitTest):
    # SDL3 returns false on failure, where SDL2 returned a negative number.

    def setUp(self):
        super().setUp()
        if type(self.Window).__name__ != 'WindowSDL':
            self.skipTest('Only for the SDL3 window provider')

    def get_messages(self, level, func, *args):
        from kivy.core.window import _window_sdl3
        with mock.patch.object(_window_sdl3, 'Logger') as logger:
            func(*args)
        return [call.args[0] for call in getattr(logger, level).call_args_list]

    def set_vsync_without_context(self, vsync):
        # The GL context is only current in the main thread, so SDL refuses
        # to set the swap interval in another one.
        messages = []
        thread = threading.Thread(target=lambda: messages.extend(
            self.get_messages('debug', self.Window._win.set_vsync, vsync)))
        thread.start()
        thread.join()
        return messages

    def test_vsync_failure_tries_fallback(self):
        for vsync in (-1, 2):
            assert self.set_vsync_without_context(vsync)[1:] == [
                'WindowSDL: requested vsync failed, '
                'trying fallback to 1: failed']

    def test_vsync_failure_without_fallback(self):
        for vsync in (0, 1):
            assert self.set_vsync_without_context(vsync)[1:] == [
                'WindowSDL: requested vsync failed']

    def test_shape_failure_is_logged(self):
        from kivy.core.image import ImageLoader
        from kivy.resources import resource_find

        image = ImageLoader.load(
            resource_find('data/logo/kivy-icon-32.png'))
        # Without a window, SDL refuses the shape.
        storage = type(self.Window._win)()
        messages = self.get_messages('error', storage.set_shape, image)
        assert len(messages) == 1
        assert messages[0].startswith('Window: Setting shape failed: ')
        assert "b'" not in messages[0]


class WindowShapeTest(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        if type(self.Window).__name__ != 'WindowSDL':
            self.skipTest('Only for the SDL3 window provider')

    def set_shape(self, opacity):
        # Write the PNG here, as the ImageIO provider saves without alpha.
        def chunk(name, data):
            return (struct.pack('>I', len(data)) + name + data
                    + struct.pack('>I', zlib.crc32(name + data)))

        size = 4
        header = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)
        row = b'\0' + bytes([255, 255, 255, opacity] * size)
        filename = os.path.join(self.folder.name, f'{opacity}.png')
        with open(filename, 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
                    + chunk(b'IDAT', zlib.compress(row * size))
                    + chunk(b'IEND', b''))
        self.Window.shape_image = filename

    def draw_once(self):
        from kivy.graphics import opengl as gl

        self.Window.dispatch('on_draw')
        # Stay near the corner: other tests leave a density behind that makes
        # Window.size larger than the surface. ANGLE on Metal can't read RGB.
        return tuple(gl.glReadPixels(
            5, 5, 1, 1, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE))[:3]

    def test_shape_applies_to_the_first_draw(self):
        from kivy.graphics import Color, Rectangle

        win = self.Window
        context = win.render_context
        instructions = list(context.children)
        shader = context.shader.fs
        clearcolor = win.clearcolor
        self.folder = tempfile.TemporaryDirectory()
        try:
            win.clearcolor = 0, 0, 0, 1
            with win.canvas:
                Color(1, 1, 1, 1)
                Rectangle(size=win.size)
            assert self.draw_once() == (255, 255, 255)

            # The test window isn't shaped, so only check the drawing.
            win._set_fsshader_for_shape()
            with mock.patch.object(win, '_set_shape') as set_shape:
                for opacity in (0, 255, 0):
                    self.set_shape(opacity)
                    assert self.draw_once() == (opacity,) * 3
            assert set_shape.call_count == 3
            # Changing the shape must not pile up instructions.
            assert len(context.children) == len(instructions) + 1
        finally:
            win.shape_image = ''
            win._shape_binding = None
            for instruction in list(context.children):
                if instruction not in instructions:
                    context.remove(instruction)
            context.shader.fs = shader
            win.canvas.clear()
            win.clearcolor = clearcolor
            self.folder.cleanup()


class WindowNativeHandleTest(GraphicUnitTest):

    def test_native_handle_non_zero(self):
        win = self.Window
        native_handle = win.native_handle

        # The native handle is implemented on all the (known)
        # supported platforms, if it is not implemented we likely do
        # not have a WindowInfo implementation, and returns None
        self.assertNotEqual(native_handle, None)

        # Even if we have a WindowInfo implementation, and therefore
        # is not None, if returns 0, it means something is wrong.
        self.assertNotEqual(native_handle, 0)


class WindowSystemThemeTest(GraphicUnitTest):
    def test_get_system_theme_exists(self):
        """Test that the get_system_theme method exists and returns a string."""
        win = self.Window
        theme = win.get_system_theme()
        self.assertIsInstance(theme, str)
        self.assertIn(theme, ["light", "dark", "unknown"])

        print(f"Detected system theme: {theme}")

    def test_get_system_theme_valid_value(self):
        """Test that get_system_theme returns a valid theme when available."""
        win = self.Window
        theme = win.get_system_theme()

        # Skip the test if the system returns "unknown"
        if theme == "unknown":
            self.skipTest(
                "System theme detection is not available on this platform"
            )

        # We expect a valid theme: either 'light' or 'dark'
        self.assertIn(theme, ["light", "dark"])


class WindowClearcolorTest(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        prev = self.Window.clearcolor
        self._prev_clearcolor = list(prev) if prev is not None else None

    def tearDown(self):
        self.Window.clearcolor = self._prev_clearcolor
        super().tearDown()

    def test_clearcolor_none_skips_gl_clear(self):
        from kivy.graphics import opengl as gl

        win = self.Window
        win.clearcolor = None
        self.assertIsNone(win.clearcolor)

        with mock.patch.object(gl, 'glClearColor') as gl_clear_color, \
                mock.patch.object(gl, 'glClear') as gl_clear:
            win.clear()

        gl_clear_color.assert_not_called()
        gl_clear.assert_not_called()

    def test_clearcolor_color_calls_gl_clear(self):
        from kivy.graphics import opengl as gl

        win = self.Window
        win.clearcolor = (0.25, 0.5, 0.75, 1.0)
        self.assertEqual(win.clearcolor, [0.25, 0.5, 0.75, 1.0])

        with mock.patch.object(gl, 'glClearColor') as gl_clear_color, \
                mock.patch.object(gl, 'glClear') as gl_clear:
            win.clear()

        gl_clear_color.assert_called_once_with(0.25, 0.5, 0.75, 1.0)
        gl_clear.assert_called_once_with(
            gl.GL_COLOR_BUFFER_BIT
            | gl.GL_DEPTH_BUFFER_BIT
            | gl.GL_STENCIL_BUFFER_BIT
        )


class WindowViewportTest(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        win = self.Window
        self._prev_size = tuple(win._size)
        self._prev_density = win._density
        self._prev_rotation = win.rotation
        self._prev_softinput_mode = win.softinput_mode
        self._prev_softinput_offset = win._softinput_offset
        win._density = 1.0
        win.rotation = 0
        win.softinput_mode = ''
        win._size = (320, 240)
        win.update_viewport()

    def tearDown(self):
        win = self.Window
        win._size = self._prev_size
        win._density = self._prev_density
        win.rotation = self._prev_rotation
        win.softinput_mode = self._prev_softinput_mode
        win._softinput_offset = self._prev_softinput_offset
        win.update_viewport()
        super().tearDown()

    def test_update_viewport_skips_non_positive_size(self):
        from kivy.graphics import opengl as gl

        win = self.Window
        prev_proj = list(win.render_context['projection_mat'].get())
        prev_mv = list(win.render_context['modelview_mat'].get())
        prev_frag_mv = list(win.render_context['frag_modelview_mat'].get())

        for size in ((320, 0), (0, 240), (0, 0), (320, -10), (-10, 240)):
            win._size = size
            with mock.patch.object(gl, 'glViewport') as gl_viewport, \
                    mock.patch.object(win, 'update_childsize') as upd_child:
                win.update_viewport()
            gl_viewport.assert_not_called()
            upd_child.assert_not_called()
            self.assertEqual(
                list(win.render_context['projection_mat'].get()), prev_proj
            )
            self.assertEqual(
                list(win.render_context['modelview_mat'].get()), prev_mv
            )
            self.assertEqual(
                list(win.render_context['frag_modelview_mat'].get()),
                prev_frag_mv,
            )

        # Restoring a positive size updates the viewport and matrices again.
        win._size = (400, 300)
        with mock.patch.object(gl, 'glViewport') as gl_viewport, \
                mock.patch.object(win, 'update_childsize') as upd_child:
            win.update_viewport()
        gl_viewport.assert_called_once_with(0, 0, 400.0, 300.0)
        upd_child.assert_called_once_with()
        self.assertNotEqual(
            list(win.render_context['projection_mat'].get()), prev_proj
        )
