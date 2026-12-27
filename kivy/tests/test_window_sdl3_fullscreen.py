import os
import subprocess
import sys

import pytest

from kivy.tests.common import requires_graphics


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
