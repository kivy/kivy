"""WindowSDL.mainloop must not lose a resize that arrives during a pause.

On iOS 27.2, rotating the device while the app is in the background makes SDL
queue the resize before SDL_EVENT_DID_ENTER_FOREGROUND ends the pause, and the
pause loop discards it. These tests drive mainloop with a fake SDL window, so
they need no real window and no mobile platform.
"""
from unittest import mock

import pytest

from kivy.base import EventLoop
from kivy.tests.common import requires_graphics

PORTRAIT = [440, 956]
LANDSCAPE = [956, 440]


class FakeSDLWindow:
    """Plays a fixed list of events, then ends the pause on the next wait."""

    def __init__(self, window, paused_events, window_size):
        self.window = window
        self.paused_events = list(paused_events)
        self.window_size = window_size

    def wait_event(self):
        if not self.paused_events:
            # what the event filter does on SDL_EVENT_DID_ENTER_FOREGROUND
            self.window._pause_loop = False

    def poll(self):
        if self.window._pause_loop and self.paused_events:
            return self.paused_events.pop(0)
        return False


@pytest.fixture
def sdl_window():
    from kivy.core.window.window_sdl3 import WindowSDL

    # Bypass __init__: it would create a second real window.
    window = WindowSDL.__new__(WindowSDL)
    window._size = list(PORTRAIT)
    window._do_resize_ev = None
    with mock.patch.object(window, '_update_density') as update_density, \
            mock.patch('kivy.core.window.window_sdl3.Clock') as clock, \
            mock.patch.object(EventLoop, 'quit', False):
        yield window, update_density, clock.schedule_once


def run_mainloop(window, paused_events, window_size, pause=True):
    window._pause_loop = pause
    window._win = FakeSDLWindow(window, paused_events, window_size)
    window.mainloop()


@requires_graphics
def test_resize_discarded_while_paused_is_applied_on_resume(sdl_window):
    window, update_density, schedule_resize = sdl_window
    run_mainloop(
        window,
        [('windowresized', *LANDSCAPE), ('windowpixelsizechanged',)],
        LANDSCAPE)

    assert window._size == LANDSCAPE
    update_density.assert_called_once_with()
    schedule_resize.assert_called_once_with(window._do_resize, .1)


@requires_graphics
def test_resume_without_size_change_schedules_nothing(sdl_window):
    window, update_density, schedule_resize = sdl_window
    run_mainloop(window, [], list(PORTRAIT))

    assert window._size == PORTRAIT
    update_density.assert_not_called()
    schedule_resize.assert_not_called()


@requires_graphics
def test_unpaused_mainloop_does_not_read_size_back(sdl_window):
    window, update_density, schedule_resize = sdl_window
    # SDL's size differs, but no pause ran: the normal resize event path
    # owns this, not the resume check.
    run_mainloop(window, [], LANDSCAPE, pause=False)

    assert window._size == PORTRAIT
    schedule_resize.assert_not_called()
