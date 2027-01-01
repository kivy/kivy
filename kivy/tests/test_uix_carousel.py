import pytest


@pytest.fixture(
    scope='session', params=(True, False), ids=lambda v: 'loop=' + str(v))
def loop(request):
    return request.param


def test_clear_widgets(loop):
    from kivy.uix.carousel import Carousel
    from kivy.uix.widget import Widget

    carousel = Carousel(loop=loop)
    first, second, third = Widget(), Widget(), Widget()
    for slide in (first, second, third):
        carousel.add_widget(slide)

    visible = carousel.children[:]
    carousel.clear_widgets([])
    assert carousel.children == visible

    carousel.clear_widgets([second])
    assert carousel.slides == [first, third]
    assert second.parent is None
    assert carousel.current_slide is first
    assert first.parent.parent is carousel
    assert third.parent.parent is carousel

    carousel.clear_widgets(carousel.slides)
    assert carousel.slides == []
    assert carousel.children == []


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
    ('n_slides', 'index', 'position'),
    (
        (0, 0, 0),
        (0, 2, 0),
        (1, 1, 1),
        (3, 0, 3),
        (3, 1, 1),
        (3, 2, 2),
        (3, 3, 3),
        (3, 4, 3),
        (3, -1, 0),
    )
)
def test_add_widget_index(loop, n_slides, index, position):
    # test issue #8388
    from kivy.uix.carousel import Carousel
    from kivy.uix.widget import Widget

    c = Carousel(loop=loop)
    expected = [Widget() for i in range(n_slides)]
    for slide in expected:
        c.add_widget(slide)

    new_slide = Widget()
    c.add_widget(new_slide, index=index)
    expected.insert(position, new_slide)
    assert c.slides == expected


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
def test_held_tap_presses_the_slide_button(
    kivy_init, kivy_clock_advance, offset
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout

    parent = RelativeLayout(pos=offset, size=(180, 150), size_hint=(None, None))
    carousel = Carousel(scroll_timeout=100)
    button = Button(always_release=False)
    carousel.add_widget(button)
    parent.add_widget(carousel)
    Window.add_widget(parent)

    events = []
    button.bind(on_press=lambda *_: events.append("press"))
    button.bind(on_release=lambda *_: events.append("release"))
    try:
        advance_frames(2)
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        # Holding past scroll_timeout hands the touch to the slides, which is
        # the path that used to hit test in window coordinates.
        kivy_clock_advance(0.2)
        assert events == ["press"]

        touch.touch_up()
        kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        Window.remove_widget(parent)



if __name__ == "__main__":
    pytest.main(args=[
        __file__,
    ])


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

    parent = RelativeLayout(pos=offset, size=(180, 150), size_hint=(None, None))
    carousel = Carousel()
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
        Window.remove_widget(overlay)
        Window.remove_widget(parent)


@pytest.mark.parametrize(
    "offset", [(0, 0), (70, 50)], ids=["origin", "offset"]
)
def test_grabbed_tap_releases_when_the_parent_moves(
    kivy_init, kivy_clock_advance, offset
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=offset, size=(180, 150), size_hint=(None, None))
    carousel = Carousel()
    button = Button(always_release=False)
    carousel.add_widget(button)
    parent.add_widget(carousel)
    Window.add_widget(parent)

    overlay = Widget()
    overlay.bind(on_touch_up=lambda *_: True)

    events = []

    def pressed(*_):
        events.append("press")
        # A sliding Screen moves its content as the touch is released; on_press
        # fires after the finger is up, so the move lands before the release.
        parent.x -= 60

    button.bind(on_press=pressed)
    button.bind(on_release=lambda *_: events.append("release"))
    try:
        advance_frames(2)
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        Window.add_widget(overlay)
        touch.touch_up()
        assert events == ["press"]

        # The release must reach the button the finger lifted on, wherever the
        # parent has moved to after the finger lifted.
        kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        Window.remove_widget(overlay)
        Window.remove_widget(parent)


def test_grabbed_tap_releases_after_leaving_the_parent(
    kivy_init, kivy_clock_advance
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=(70, 50), size=(180, 150), size_hint=(None, None))
    carousel = Carousel()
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
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        Window.add_widget(overlay)
        touch.touch_up()
        assert events == ["press"]

        # A screen replaced after the finger lifted takes the carousel out of
        # its parent before the delayed release runs.
        kivy_clock_advance(0.05)
        parent.remove_widget(carousel)
        kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        Window.remove_widget(overlay)
        Window.remove_widget(parent)


def test_grabbed_tap_leaves_the_touch_in_window_coordinates(
    kivy_init, kivy_clock_advance
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=(70, 50), size=(180, 150), size_hint=(None, None))
    carousel = Carousel()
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
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        lifted = tuple(touch.pos)
        Window.add_widget(overlay)
        touch.touch_up()
        assert events == ["press"]

        kivy_clock_advance(0.2)
        assert events == ["press", "release"]

        # The delayed release converts the touch for the slides and then puts
        # it back: a ScrollView's own delayed touch-up would convert the
        # shifted point a second time.
        assert tuple(touch.pos) == lifted
        assert touch.push_attrs_stack == []
    finally:
        Window.remove_widget(overlay)
        Window.remove_widget(parent)


def test_grabbed_tap_releases_after_moving_to_the_window(
    kivy_init, kivy_clock_advance
):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=(70, 50), size=(180, 150), size_hint=(None, None))
    carousel = Carousel(size_hint=(None, None), size=(180, 150))
    button = Button(always_release=False)
    carousel.add_widget(button)
    parent.add_widget(carousel)
    Window.add_widget(parent)

    overlay = Widget()
    overlay.bind(on_touch_up=lambda *_: True)

    events = []

    def pressed(*_):
        events.append("press")
        # Bringing a carousel to the front moves it to the Window, at the same
        # place on screen, so the parent the tap was measured in is gone by
        # the time the delayed release runs.
        parent.remove_widget(carousel)
        carousel.pos = (70, 50)
        Window.add_widget(carousel)

    button.bind(on_press=pressed)
    button.bind(on_release=lambda *_: events.append("release"))
    try:
        advance_frames(2)
        # Near the bottom-left corner: measured in the Window's coordinates
        # the point is inside the carousel, but the saved parent-relative one
        # is not, so the restore alone loses the release.
        touch = UnitTestTouch(parent.x + 20, parent.y + 20)
        touch.touch_down()
        Window.add_widget(overlay)
        touch.touch_up()
        assert events == ["press"]

        kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        Window.remove_widget(overlay)
        if carousel.parent is not None:
            carousel.parent.remove_widget(carousel)
        Window.remove_widget(parent)


@pytest.mark.parametrize(
    "offset", [(0, 0), (70, 50)], ids=["origin", "offset"]
)
def test_grabbed_tap_toggles_a_switch(kivy_init, kivy_clock_advance, offset):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.carousel import Carousel
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.switch import Switch
    from kivy.uix.widget import Widget

    parent = RelativeLayout(pos=offset, size=(180, 150), size_hint=(None, None))
    carousel = Carousel()
    switch = Switch(activated=False, size_hint=(None, None), size=(180, 150))
    carousel.add_widget(switch)
    parent.add_widget(carousel)
    Window.add_widget(parent)

    overlay = Widget()
    overlay.bind(on_touch_up=lambda *_: True)
    try:
        advance_frames(2)
        touch = UnitTestTouch(parent.x + 90, parent.y + 75)
        touch.touch_down()
        Window.add_widget(overlay)
        touch.touch_up()
        kivy_clock_advance(0.2)
        # A tap, not a drag: Switch reads abs(ox - x) to tell them apart, so
        # both points have to be in the same coordinates.
        assert switch.activated is True
    finally:
        Window.remove_widget(overlay)
        Window.remove_widget(parent)



if __name__ == "__main__":
    pytest.main(args=[
        __file__,
    ])
