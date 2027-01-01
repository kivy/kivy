import pytest

from kivy.tests import async_run, UnitKivyApp


def dropdown_app():
    from kivy.app import App
    from kivy.uix.button import Button
    from kivy.uix.dropdown import DropDown
    from kivy.uix.label import Label

    class RootButton(Button):

        dropdown = None

        def on_touch_down(self, touch):
            assert self.dropdown.attach_to is None
            return super(RootButton, self).on_touch_down(touch)

        def on_touch_move(self, touch):
            assert self.dropdown.attach_to is None
            return super(RootButton, self).on_touch_move(touch)

        def on_touch_up(self, touch):
            assert self.dropdown.attach_to is None
            return super(RootButton, self).on_touch_up(touch)

    class TestApp(UnitKivyApp, App):
        def build(self):
            root = RootButton(text='Root')
            self.attach_widget = Label(text='Attached widget')
            root.add_widget(self.attach_widget)

            root.dropdown = self.dropdown = DropDown(
                auto_dismiss=True, min_state_time=0)
            self.inner_widget = w = Label(
                size_hint=(None, None), text='Dropdown')
            root.dropdown.add_widget(w)
            return root

    return TestApp()


@async_run(app_cls_func=dropdown_app)
async def test_dropdown_app(kivy_app):
    await kivy_app.wait_clock_frames(2)
    dropdown = kivy_app.dropdown
    button = kivy_app.root
    assert dropdown.attach_to is None

    kivy_app.attach_widget.size = button.width * 3 / 5, 2
    kivy_app.attach_widget.top = button.height
    kivy_app.inner_widget.size = button.width * 3 / 5, button.height

    # just press button
    async for _ in kivy_app.do_touch_down_up(widget=button):
        pass
    async for _ in kivy_app.do_touch_drag(widget=button, dx=button.width / 4):
        pass

    # open dropdown
    dropdown.open(kivy_app.attach_widget)
    dropdown.pos = 0, 0
    await kivy_app.wait_clock_frames(2)
    assert dropdown.attach_to is not None

    # press within dropdown area - should stay open
    async for _ in kivy_app.do_touch_down_up(widget=button):
        pass
    assert dropdown.attach_to is not None
    # start in dropdown but release outside - should stay open
    async for _ in kivy_app.do_touch_drag(widget=button, dx=button.width / 4):
        pass
    assert dropdown.attach_to is not None

    # start outside but release in dropdown - should close
    async for _ in kivy_app.do_touch_drag(
            pos=(button.center_x + button.width / 4, button.center_y),
            target_widget=button):
        pass
    assert dropdown.attach_to is None

    # open dropdown again
    dropdown.open(kivy_app.attach_widget)
    dropdown.pos = 0, 0
    await kivy_app.wait_clock_frames(2)
    assert dropdown.attach_to is not None

    # press outside dropdown area to close it - should close
    async for _ in kivy_app.do_touch_down_up(
            pos=(button.center_x + button.width / 4, button.center_y)):
        pass
    assert dropdown.attach_to is None


def test_dropdown_opens_from_button():
    """The documented way to open a dropdown."""
    from kivy.base import EventLoop
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch
    from kivy.uix.button import Button
    from kivy.uix.dropdown import DropDown

    dropdown = DropDown()
    button = Button(size_hint=(None, None))
    button.bind(on_release=dropdown.open)
    Window.add_widget(button)
    EventLoop.idle()

    touch = UnitTestTouch(*button.center)
    touch.touch_down()
    touch.touch_up()

    assert dropdown.attach_to is button
    Window.remove_widget(dropdown)
    Window.remove_widget(button)


@pytest.fixture
def dropdown_on_window():
    from kivy.core.window import Window
    from kivy.uix.button import Button
    from kivy.uix.dropdown import DropDown

    dropdown = DropDown(min_state_time=0)
    dropdown.dismissed = 0

    def count_dismiss(*args):
        dropdown.dismissed += 1
    dropdown.bind(on_dismiss=count_dismiss)

    buttons = [Button(size_hint=(None, None)) for _ in range(2)]
    for button in buttons:
        Window.add_widget(button)
    yield dropdown, buttons
    Window.remove_widget(dropdown)
    for button in buttons:
        Window.remove_widget(button)


def run_frames(count=3):
    from kivy.base import EventLoop
    for _ in range(count):
        EventLoop.idle()


def test_dropdown_open_twice_on_same_widget(dropdown_on_window):
    from kivy.core.window import Window
    dropdown, (button, _) = dropdown_on_window

    dropdown.open(button)
    dropdown.open(button)
    run_frames()

    assert dropdown.attach_to is button
    assert dropdown.parent is Window
    assert dropdown.dismissed == 0


def test_dropdown_open_on_other_widget(dropdown_on_window):
    from kivy.core.window import Window
    dropdown, (first, second) = dropdown_on_window

    dropdown.open(first)
    dropdown.open(second)
    run_frames()

    assert dropdown.attach_to is second
    assert dropdown.parent is Window
    assert Window.children.count(dropdown) == 1
    assert dropdown.dismissed == 1


def test_dropdown_reopen_cancels_pending_dismiss(dropdown_on_window):
    from kivy.core.window import Window
    dropdown, (button, _) = dropdown_on_window

    dropdown.open(button)
    run_frames()
    dropdown.dismiss()
    dropdown.open(button)
    run_frames()

    assert dropdown.attach_to is button
    assert dropdown.parent is Window
    assert dropdown.dismissed == 0


def test_dropdown_dismiss_twice_dispatches_once(dropdown_on_window):
    dropdown, (button, _) = dropdown_on_window

    dropdown.open(button)
    run_frames()
    dropdown.dismiss()
    dropdown.dismiss()
    run_frames()

    assert dropdown.attach_to is None
    assert dropdown.parent is None
    assert dropdown.dismissed == 1
