"""WindowSDL must take the modifiers of a key press from SDL's modifier state.

Keycodes and the KMOD_* flags are unrelated numbers that overlap: numpad 0 is
keycode 256 in Kivy, the same value as KMOD_LALT.
"""
from unittest import mock

import pytest

from kivy.base import EventLoop
from kivy.tests.common import requires_graphics


class FakeSDLWin:
    def __init__(self, events):
        self.events = list(events)

    def poll(self):
        if self.events:
            return self.events.pop(0)
        return False


@pytest.fixture
def press():
    """Send a key down through mainloop, return the (key, modifiers) seen."""
    from kivy.core.window import Window, window_sdl3

    if not isinstance(Window, window_sdl3.WindowSDL):
        pytest.skip('needs the SDL3 window provider')

    pressed = []

    def on_key_down(window, key, scancode, codepoint, modifiers):
        pressed.append((key, sorted(modifiers)))
        return True

    def press(key, mod):
        sdl_key = getattr(window_sdl3, key)
        events = [('keydown', getattr(window_sdl3, mod), sdl_key, 0, None)]
        # Window is shared by all tests, so only swap its SDL window here
        with mock.patch.object(Window, '_win', FakeSDLWin(events)), \
                mock.patch.object(EventLoop, 'quit', False):
            Window.mainloop()
        assert len(pressed) == 1
        return pressed[0]

    old_modifiers = Window._modifiers
    Window.bind(on_key_down=on_key_down)
    yield press
    Window.unbind(on_key_down=on_key_down)
    Window._modifiers = old_modifiers


@requires_graphics
@pytest.mark.parametrize('mod, modifiers', [
    ('KMOD_NONE', []),
    ('KMOD_NUM', ['numlock']),
    ('KMOD_LALT', ['alt']),
])
def test_numpad_0_modifiers(press, mod, modifiers):
    assert press('SDLK_KP_0', mod) == (256, modifiers)


@requires_graphics
@pytest.mark.parametrize('key, mod, expected', [
    ('SDLK_LALT', 'KMOD_LALT', (308, ['alt'])),
    ('SDLK_LCTRL', 'KMOD_LCTRL', (305, ['ctrl'])),
])
def test_modifier_key_reports_itself(press, key, mod, expected):
    assert press(key, mod) == expected
