"""WindowSDL must turn the Android back key into Escape (key 27).

Kivy pauses the app, closes a ModalView, etc. on key 27. SDL sends the back
button and gesture as SDLK_AC_BACK, whose value changed between SDL2 and SDL3.
This test drives mainloop with a fake SDL window, so it needs no real window
and no Android device.
"""
from unittest import mock

import pytest

from kivy.base import EventLoop
from kivy.tests.common import requires_graphics

# SDL3/SDL_scancode.h
SDL_SCANCODE_AC_BACK = 282
# SDL_SCANCODE_TO_KEYCODE() in SDL3/SDL_keycode.h
SDLK_AC_BACK = SDL_SCANCODE_AC_BACK | (1 << 30)


def press_back(platform):
    """Send the back key through mainloop; return the on_keyboard key."""
    from kivy.core.window import window_sdl3

    events = [('keydown', 0, SDLK_AC_BACK, SDL_SCANCODE_AC_BACK, None)]
    keys = []

    def on_keyboard(window, key, *largs):
        keys.append(key)
        return True

    # Skip WindowBase.__init__: it would create a second real window. The
    # window is a singleton, so also hide the real one (if any) and restore it
    # afterwards; other tests must not get this fake window.
    with mock.patch.object(window_sdl3, 'platform', platform), \
            mock.patch.object(window_sdl3, '_WindowSDL3Storage') as storage, \
            mock.patch.object(window_sdl3.WindowBase, '__init__'), \
            mock.patch.object(
                window_sdl3.WindowSDL, '_WindowBase__instance', None), \
            mock.patch.object(EventLoop, 'quit', False):
        storage.return_value.poll.side_effect = (
            lambda: events.pop(0) if events else False)
        window = window_sdl3.WindowSDL()
        window.bind(on_keyboard=on_keyboard)
        window.mainloop()
    return keys


@requires_graphics
@pytest.mark.parametrize('platform, expected', [
    ('android', 27),
    ('linux', SDLK_AC_BACK),
])
def test_back_key(platform, expected):
    assert press_back(platform) == [expected]
