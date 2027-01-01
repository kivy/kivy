import pytest


def run_frames(count=3):
    from kivy.base import EventLoop
    for _ in range(count):
        EventLoop.idle()


@pytest.fixture
def spinner():
    from kivy.core.window import Window
    from kivy.uix.dropdown import DropDown
    from kivy.uix.spinner import Spinner

    class FastDropDown(DropDown):
        def __init__(self, **kwargs):
            kwargs.setdefault('min_state_time', 0)
            super().__init__(**kwargs)

    spinner = Spinner(
        text='a', values=['a', 'b'], dropdown_cls=FastDropDown,
        size_hint=(None, None))
    spinner.dismissed = 0

    def count_dismiss(*args):
        spinner.dismissed += 1
    spinner._dropdown.bind(on_dismiss=count_dismiss)

    Window.add_widget(spinner)
    yield spinner
    Window.remove_widget(spinner._dropdown)
    Window.remove_widget(spinner)


def test_spinner_close_and_reopen_in_same_frame(spinner):
    spinner.is_open = True
    run_frames()
    spinner.is_open = False
    spinner.is_open = True
    run_frames()

    assert spinner.is_open
    assert spinner._dropdown.parent is not None
    assert spinner.dismissed == 0


def test_spinner_select_closes_once(spinner):
    spinner.is_open = True
    run_frames()
    spinner._dropdown.select('b')
    run_frames()

    assert spinner.text == 'b'
    assert not spinner.is_open
    assert spinner._dropdown.parent is None
    assert spinner.dismissed == 1
