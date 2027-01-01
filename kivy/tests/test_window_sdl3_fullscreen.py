import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from kivy.core.window import (
    _fullscreen_from_windowed_env, _sdl_fullscreen_requested)
from kivy.tests.common import requires_graphics


@pytest.mark.parametrize('mode, expected', [
    (True, True),
    ('auto', True),
    (False, False),
    ('fake', False),
])
def test_sdl_fullscreen_requested(mode, expected):
    assert _sdl_fullscreen_requested(mode) is expected


@pytest.mark.parametrize('env_value, current, expected', [
    ('False', False, 'auto'),
    ('True', 'auto', False),
    (None, 'auto', 'auto'),
    (None, False, False),
    ('maybe', True, True),
])
def test_fullscreen_from_windowed_env(env_value, current, expected):
    assert _fullscreen_from_windowed_env(env_value, current) == expected


@requires_graphics
@pytest.mark.parametrize('mode', [True, 'auto'])
def test_fullscreen_auto_stays_on_after_resize(mode):
    # iOS Config is 'auto'. A resize used to call set_fullscreen_mode('auto')
    # on the exit path, which SDL treated as off, so UIScene showed the bars.
    from kivy.core.window.window_sdl3 import WindowBase, WindowSDL

    window = mock.Mock(spec=WindowSDL, initialized=True, fullscreen=mode,
                       _fake_fullscreen=False)
    window._win = mock.Mock(window_size=[400, 800])
    window.system_size = (400, 800)
    with mock.patch.object(WindowBase, 'create_window'):
        WindowSDL.create_window(window)

    window._win.set_fullscreen_mode.assert_called_once_with(True)
    window._win.wait_fullscreen_exit.assert_not_called()
    window._win.resize_window.assert_not_called()
    assert window._size == [400, 800]


@requires_graphics
@pytest.mark.parametrize('resize_on_exit', [False, True])
def test_fullscreen_exit_order(resize_on_exit):
    from kivy.core.window.window_sdl3 import WindowBase, WindowSDL

    window = mock.Mock(spec=WindowSDL, initialized=True, fullscreen=False,
                       _fake_fullscreen=False)
    window._win = mock.Mock(window_size=[1920, 1080])
    window.system_size = (640, 420) if resize_on_exit else (1920, 1080)
    with mock.patch.object(WindowBase, 'create_window'):
        WindowSDL.create_window(window)

    # On asynchronous backends SDL ignores a resize until the exit completes.
    if resize_on_exit:
        window._win.assert_has_calls([
            mock.call.set_fullscreen_mode(False),
            mock.call.wait_fullscreen_exit(),
            mock.call.resize_window(640, 420),
        ])
    else:
        window._win.set_fullscreen_mode.assert_called_once_with(False)
        window._win.wait_fullscreen_exit.assert_not_called()
        window._win.resize_window.assert_not_called()


@requires_graphics
def test_fullscreen_off_clears_border():
    # Leaving fullscreen reapplies the window border. On iOS the matching
    # BORDERLESS clear is inside _WindowSDL3Storage.set_fullscreen_mode.
    from kivy.core.window.window_sdl3 import WindowBase, WindowSDL

    window = mock.Mock(
        spec=WindowSDL, initialized=True, fullscreen=False,
        _fake_fullscreen=False, borderless=False, custom_titlebar=False)
    window._win = mock.Mock(window_size=[400, 800])
    window.system_size = (400, 800)
    with mock.patch.object(WindowBase, 'create_window'):
        WindowSDL.create_window(window)

    window._win.set_fullscreen_mode.assert_called_once_with(False)
    window._win.set_border_state.assert_called_with(False)


@requires_graphics
def test_fullscreen_exit_timeout():
    from kivy.core.window.window_sdl3 import WindowBase, WindowSDL

    window = mock.Mock(spec=WindowSDL, initialized=True, fullscreen=False,
                       _fake_fullscreen=False, _pause_loop=False)
    window._win = mock.Mock(window_size=[1920, 1080])
    window._win.wait_fullscreen_exit.return_value = False
    window.system_size = (640, 420)
    with mock.patch.object(WindowBase, 'create_window'):
        WindowSDL.create_window(window)

    # The exit has not finished: keep the size, and follow the real one.
    window._win.resize_window.assert_not_called()
    assert window._size == [1920, 1080]

    # It is applied once, when SDL reports that the exit is complete.
    window._win.wait_fullscreen_exit.return_value = True
    for _ in range(2):
        window._win.poll.side_effect = [('windowleavefullscreen',), False]
        WindowSDL.mainloop(window)
    window._win.resize_window.assert_called_once_with(640, 420)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows fullscreen')
@pytest.mark.parametrize('resize_on_exit', [False, True])
@requires_graphics
def test_desktop_fullscreen_startup(resize_on_exit):
    # Use a fresh window and isolate a possible native crash (issue #9691).
    script = f"""
from kivy.config import Config
Config.set('graphics', 'fullscreen', '1')
Config.set('graphics', 'width', '400')
Config.set('graphics', 'height', '300')

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics.opengl import GL_VIEWPORT, glGetIntegerv
from kivy.uix.widget import Widget

resize_on_exit = {resize_on_exit}
assert Window.fullscreen is True
width, height = Window._win.window_size
assert tuple(Window.system_size) == (width, height)
root = Widget()
Window.add_widget(root)
desktop = Window.size

if not resize_on_exit:
    # Desktop fullscreen ignores resize requests. Kivy must follow SDL
    # even when SDL sends no resize event.
    Window.size = (desktop[0] - 1, desktop[1] - 1)
    Clock.tick_draw()
    assert Window.size == desktop
    assert tuple(root.size) == desktop
    assert tuple(glGetIntegerv(GL_VIEWPORT)[2:]) == desktop
    assert Window._win.window_size == [width, height]

Window.fullscreen = False
if resize_on_exit:
    Window.size = (520, 360)
Clock.tick_draw()
Window.mainloop()
expected = [520, 360] if resize_on_exit else [400, 300]
assert Window._win.window_size == expected
assert list(Window.system_size) == Window._win.window_size
"""
    subprocess.run(
        [sys.executable, '-X', 'faulthandler', '-c', script],
        env=dict(os.environ, KIVY_WINDOW='sdl3'), check=True, timeout=30)


def _showcase_kv():
    return (
        Path(__file__).resolve().parents[2] /
        'examples/demo/showcase/showcase.kv').read_text()


def test_showcase_fullscreen_switch_uses_activated():
    # Kivy 3 Switch dropped active / on_active with no alias, so the
    # showcase chrome toggle must bind activated.
    kv = _showcase_kv()
    assert 'on_activated:' in kv
    assert 'self.activated' in kv
    assert 'on_active:' not in kv


def test_fullscreen_docs_cover_safe_area_look():
    # Property objects do not keep the assignment docstring at runtime.
    src = (
        Path(__file__).resolve().parents[1] / 'core/window/__init__.py'
    ).read_text()
    assert 'together with :attr:`safe_area`' in src
    assert 'Window.fullscreen = False' in src
    assert "Window.fullscreen = 'auto'" in src
    assert 'Window.fullscreen = True' in src
    assert 'Kivy does not apply these insets' in src
    assert 'edge-to-edge' in src


def test_showcase_pads_safe_area_only_when_overlay():
    kv = _showcase_kv()
    # ActionBar grows into the top inset; content uses the other edges.
    assert (
        "dp(48) + (0 if Window.fullscreen else Window.safe_area['top'])"
        in kv)
    assert "0 if Window.fullscreen else Window.safe_area['left']" in kv
    assert "0 if Window.fullscreen else Window.safe_area['right']" in kv
    assert "0 if Window.fullscreen else Window.safe_area['bottom']" in kv
