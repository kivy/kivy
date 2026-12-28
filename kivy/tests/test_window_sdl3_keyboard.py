'''When WindowSDL shows and hides the keyboard on Android.

Android ignores the request until the window has the focus, SDL ignores it
while it has the keyboard open for another widget, and neither follows the
position of the target after the keyboard is shown.
'''
import sys
import types
from time import monotonic, sleep
from unittest import mock

import pytest

from kivy.base import EventLoop
from kivy.clock import ClockBase
from kivy.tests.common import requires_graphics


class FakeSDLWindow:
    window_size = (800, 600)

    def __init__(self):
        self.events = []
        self.active = False
        self.shown = 0
        self.hidden = 0

    def poll(self):
        return self.events.pop(0) if self.events else False

    def get_current_key_modifiers(self):
        return 0

    def show_keyboard(self, *args):
        self.shown += 1
        self.active = True

    def hide_keyboard(self):
        self.hidden += 1
        self.active = False

    def is_keyboard_shown(self):
        return self.active


class Android:
    def __init__(self, window):
        self.window = window
        self.sdl = FakeSDLWindow()
        self.clock = ClockBase()
        self.has_focus = True
        self.shown = []  # the arguments of each show_keyboard()

    def show_keyboard(self, *args):
        self.shown.append(args)

    @property
    def tops(self):
        return [args[3] for args in self.shown]

    def gain_focus(self):
        self.sdl.events.append(('windowfocusgained', ))
        self.window.mainloop()

    def tick(self, count=3):
        for _ in range(count):
            self.clock.tick()

    def wait_until_shown(self, times=1):
        end = monotonic() + 10
        while len(self.shown) < times and monotonic() < end:
            self.clock.tick()


@pytest.fixture
def android():
    from kivy.core.window import Window, window_sdl3

    if not isinstance(Window, window_sdl3.WindowSDL):
        pytest.skip('needs the SDL3 window provider')

    android = Android(Window)
    platform = types.ModuleType('kivy.mobile._platform.android')
    platform.has_window_focus = lambda: android.has_focus
    platform.show_keyboard = android.show_keyboard
    modules = {
        'kivy.mobile': types.ModuleType('kivy.mobile'),
        'kivy.mobile._platform': types.ModuleType('kivy.mobile._platform'),
        'kivy.mobile._platform.android': platform,
    }
    mode = Window.softinput_mode
    # Window and Clock are shared by all tests. Earlier tests may have left
    # their own SDL window in it, a requested keyboard, or scheduled events.
    with mock.patch.dict(sys.modules, modules), \
            mock.patch.object(window_sdl3, 'platform', 'android'), \
            mock.patch.object(window_sdl3, 'Clock', android.clock), \
            mock.patch.object(Window, '_win', android.sdl), \
            mock.patch.object(Window, 'allow_vkeyboard', False), \
            mock.patch.object(EventLoop, 'quit', False):
        Window.release_keyboard()
        android.tick()
        android.sdl.hidden = 0
        yield android
        Window.release_keyboard()
    Window.softinput_mode = mode


@pytest.fixture
def target():
    from kivy.uix.widget import Widget
    return Widget(size=(100, 40))


@requires_graphics
@pytest.mark.parametrize('mode, area', [
    ('', (0, 0, 10, 1)),
    ('pan', (0, 595, 800, 5)),
    ('below_target', (30, 500, 100, 40)),
])
def test_shown_immediately_if_window_has_focus(android, target, mode, area):
    android.window.softinput_mode = mode
    target.pos = 30, 60
    android.window.request_keyboard(None, target, 'number', False)
    assert android.shown == [('number', False, *area)]
    android.tick()
    assert len(android.shown) == 1


@requires_graphics
def test_waits_for_window_focus(android, target):
    android.window.softinput_mode = 'below_target'
    android.has_focus = False
    keyboard = android.window.request_keyboard(None, target)
    # SDL reports the focus before the window has it
    android.gain_focus()
    sleep(.25)  # longer than it takes to notice that the user closed it
    android.tick()
    assert not android.shown and not android.sdl.shown
    assert keyboard.target is target

    target.y = 160  # the layout is done in the meantime
    android.has_focus = True
    android.wait_until_shown()
    android.tick()
    assert android.tops == [400]


@requires_graphics
def test_not_shown_if_released_while_waiting(android, target):
    android.has_focus = False
    android.window.request_keyboard(None, target).release()
    android.has_focus = True
    sleep(.1)  # longer than it waits before it checks the focus again
    android.tick()
    assert not android.shown and not android.sdl.shown


@requires_graphics
def test_shown_again_when_window_regains_focus(android, target):
    keyboard = android.window.request_keyboard(None, target)
    android.has_focus = False
    android.gain_focus()
    sleep(.25)
    android.tick()
    assert keyboard.target is target
    assert len(android.shown) == 1

    android.has_focus = True
    android.wait_until_shown(2)
    assert len(android.shown) == 2
    assert not android.sdl.hidden


@requires_graphics
def test_not_shown_on_window_focus_without_request(android, target):
    android.window.request_keyboard(None, target).release()
    android.gain_focus()
    android.tick()
    assert len(android.shown) == 1


@requires_graphics
def test_not_hidden_when_another_widget_requests_it(android, target):
    from kivy.uix.widget import Widget
    window = android.window
    window.request_keyboard(None, target, 'text')
    second = window.request_keyboard(None, Widget(), 'number')
    android.tick()
    assert [args[0] for args in android.shown] == ['text', 'number']
    # hiding it is asynchronous, so showing it right after would close it
    assert not android.sdl.hidden

    second.release()
    android.tick()
    assert android.sdl.hidden == 1


@requires_graphics
def test_request_without_window_focus_after_release(android, target):
    from kivy.uix.widget import Widget
    window, second = android.window, Widget()
    window.request_keyboard(None, target)
    android.has_focus = False
    keyboard = window.request_keyboard(None, second)
    android.tick()
    sleep(.25)
    android.tick()
    # it isn't open yet, but the user didn't close it
    assert keyboard.target is second


@requires_graphics
def test_released_when_user_closes_it(android, target):
    keyboard = android.window.request_keyboard(None, target)
    android.sdl.active = False
    sleep(.25)
    android.tick()
    assert keyboard.target is None


@requires_graphics
def test_below_target_follows_layout(android, target):
    android.window.softinput_mode = 'below_target'
    android.window.request_keyboard(None, target)
    target.y = 160
    android.tick()
    assert android.tops == [560, 400]
    # but it isn't updated for each step of an animation
    target.y = 260
    android.tick()
    assert android.tops == [560, 400]


@requires_graphics
def test_other_platforms_are_unchanged(android, target):
    from kivy.core.window import window_sdl3
    android.has_focus = False
    with mock.patch.object(window_sdl3, 'platform', 'linux'):
        keyboard = android.window.request_keyboard(None, target)
        assert android.sdl.shown == 1
        android.gain_focus()
        assert android.sdl.shown == 1
        keyboard.release()
        assert not android.sdl.active
    assert not android.shown
