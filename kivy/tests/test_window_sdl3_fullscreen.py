import os
import subprocess
import sys

import pytest

from kivy.tests.common import requires_graphics


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows fullscreen')
@requires_graphics
def test_desktop_fullscreen_startup():
    # Use a fresh window and isolate a possible native crash (issue #9691).
    script = """
from kivy.config import Config
Config.set('graphics', 'fullscreen', '1')

from kivy.core.window import Window

assert Window.fullscreen is True
width, height = Window._win.window_size
# A queued resize can still request the old windowed size. Make sure
# the request differs from the desktop even on a small display.
Window._win.resize_window(width - 1, height - 1)
assert tuple(Window.system_size) == (width, height)
assert Window._win.window_size == [width, height]
"""
    subprocess.run(
        [sys.executable, '-X', 'faulthandler', '-c', script],
        env=dict(os.environ, KIVY_WINDOW='sdl3'), check=True, timeout=30)
