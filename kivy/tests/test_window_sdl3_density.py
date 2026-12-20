"""WindowSDL must schedule a resize when pixel density changes dynamically.

On Wayland (e.g. Sway fractional/integer scaling), changing the output scale
emits windowpixelsizechanged without necessarily changing the logical window
size, so _update_density() must schedule a resize when _density changes.
"""
from unittest import mock

import pytest

from kivy.base import EventLoop
from kivy.tests.common import requires_graphics


class FakeSDLWin:
    def __init__(self, density=1.0, events=None):
        self.density = density
        self.events = list(events or [])

    def get_window_pixel_density(self):
        return self.density

    def poll(self):
        if self.events:
            return self.events.pop(0)
        return False


def _make_window(density=1.0, initialized=True, events=None):
    from kivy.core.window.window_sdl3 import WindowSDL

    window = WindowSDL.__new__(WindowSDL)
    window._density = density
    window._size = [800, 600]
    window._do_resize_ev = None
    window._pause_loop = False
    window.initialized = initialized
    window._win = FakeSDLWin(density=density, events=events)
    return window


@requires_graphics
def test_update_density_schedules_resize_when_density_changes():
    window = _make_window(density=1.0, initialized=True)
    window._win.density = 1.25

    with mock.patch.object(window, '_schedule_resize') as schedule_resize:
        window._update_density()

    assert window._density == 1.25
    schedule_resize.assert_called_once_with()


@requires_graphics
def test_update_density_skips_resize_when_unchanged_or_uninitialized():
    window = _make_window(density=1.25, initialized=True)
    with mock.patch.object(window, '_schedule_resize') as schedule_resize:
        window._update_density()
    schedule_resize.assert_not_called()

    uninit_window = _make_window(density=1.0, initialized=False)
    uninit_window._win.density = 2.0
    with mock.patch.object(uninit_window, '_schedule_resize') as schedule_resize:
        uninit_window._update_density()
    assert uninit_window._density == 2.0
    schedule_resize.assert_not_called()


@requires_graphics
def test_windowpixelsizechanged_schedules_resize_on_density_change():
    window = _make_window(
        density=1.0,
        initialized=True,
        events=[('windowpixelsizechanged',)],
    )
    window._win.density = 2.0

    with mock.patch.object(window, '_schedule_resize') as schedule_resize, \
            mock.patch.object(EventLoop, 'quit', False):
        window.mainloop()

    assert window._density == 2.0
    schedule_resize.assert_called_once_with()
