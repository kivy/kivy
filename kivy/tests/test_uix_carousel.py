import pytest

from kivy.tests.fixtures import kivy_init as kivy_init


@pytest.fixture(
    scope='session', params=(True, False), ids=lambda v: 'loop=' + str(v))
def loop(request):
    return request.param


def test_remove_widget(loop):
    from kivy.uix.carousel import Carousel
    from kivy.uix.widget import Widget

    c = Carousel(loop=loop)
    assert c.index is None
    assert c.current_slide is None
    assert len(c.children) == 0
    assert len(c.slides) == 0

    N_SLIDES = 4
    for i in range(N_SLIDES):
        c.add_widget(Widget())
    assert c.index == 0
    assert c.current_slide == c.slides[0]
    assert len(c.children) == 3 if loop else 2
    assert len(c.slides) == N_SLIDES

    # test issue #6370
    c.index = len(c.slides) - 1
    c.remove_widget(c.slides[0])

    # remove a slide(smaller index than the current_slide's).
    c.index = 1
    old_current_slide = c.current_slide
    c.remove_widget(c.slides[c.index - 1])
    assert c.index == 0
    assert c.current_slide is old_current_slide
    assert len(c.children) == 2
    assert len(c.slides) == 2

    # remove a slide(bigger index than the current_slide's).
    old_current_slide = c.current_slide
    c.remove_widget(c.slides[c.index + 1])
    assert c.index == 0
    assert c.current_slide is old_current_slide
    assert len(c.children) == 1
    assert len(c.slides) == 1

    # remove the current_slide(the last one left).
    c.remove_widget(c.current_slide)
    assert c.index is None
    assert c.current_slide is None
    assert len(c.children) == 0
    assert len(c.slides) == 0


@pytest.mark.parametrize(
    ('n_slides', 'index', 'loop',
    'index_of_previous_slide', 'index_of_next_slide'),
    (
        (1, 0, False, None, None),
        (1, 0, True, None, None),
        (2, 0, False, None, 1),
        (2, 0, True, 1, 1),
        (2, 1, False, 0, None),
        (2, 1, True, 0, 0),
        (3, 0, False, None, 1),
        (3, 0, True, 2, 1),
        (3, 1, False, 0, 2),
        (3, 1, True, 0, 2),
        (3, 2, False, 1, None),
        (3, 2, True, 1, 0),
    )
)
def test_previous_and_next(
    n_slides, index, loop, index_of_previous_slide, index_of_next_slide
):
    from kivy.uix.carousel import Carousel
    from kivy.uix.widget import Widget
    c = Carousel(loop=loop)
    for i in range(n_slides):
        c.add_widget(Widget())
    c.index = index
    p_slide = c.previous_slide
    assert (p_slide and c.slides.index(p_slide)) == index_of_previous_slide
    n_slide = c.next_slide
    assert (n_slide and c.slides.index(n_slide)) == index_of_next_slide


@pytest.mark.parametrize(
    "offset", [(0, 0), (70, 50)], ids=["origin", "offset"]
)
def test_grabbed_tap_releases_slide_button(
    kivy_init, kivy_clock_advance, offset
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=offset, size=(180, 150))
    carousel = Carousel(size_hint=(None, None), size=parent.size)
    button = Button(always_release=False)
    carousel.add_widget(button)
    parent.add_widget(carousel)
    Window.add_widget(parent)

    overlay = Widget()
    overlay.bind(on_touch_up=lambda *_: True)

    events = []
    button.bind(on_press=lambda *_: events.append("press"))
    button.bind(on_release=lambda *_: events.append("release"))
    try:
        advance_frames(2)
        # This is inside the button in window coordinates, but outside
        # its local bounds when the parent is offset.
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        # A new overlay can consume the ordinary touch-up dispatch.
        # The carousel still receives the release through its grab.
        Window.add_widget(overlay)
        touch.touch_up()
        assert events == ["press"]

        kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        if overlay.parent is Window:
            Window.remove_widget(overlay)
        Window.remove_widget(parent)


if __name__ == "__main__":
    pytest.main(args=[
        __file__,
    ])
