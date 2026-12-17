import pytest


@pytest.mark.parametrize(
    "offset", [(0, 0), (70, 50)], ids=["origin", "offset"]
)
def test_delayed_release_reaches_the_child(kivy_init, kivy_clock_advance, offset):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.behaviors.drag import DragBehavior
    from kivy.uix.relativelayout import RelativeLayout
    from kivy.uix.widget import Widget

    class Draggable(DragBehavior, Widget):
        pass

    parent = RelativeLayout(pos=offset, size=(180, 150), size_hint=(None, None))
    box = Draggable(size_hint=(None, None), size=(180, 150),
                    drag_rectangle=(0, 0, 180, 150), drag_timeout=100)
    child = Widget(size_hint=(None, None), size=(180, 150))
    box.add_widget(child)
    parent.add_widget(box)
    Window.add_widget(parent)

    overlay = Widget()
    overlay.bind(on_touch_up=lambda *_: True)

    releases = []

    def child_up(instance, touch):
        if instance.collide_point(*touch.pos):
            releases.append((touch.pos, touch.opos, touch.ppos))

    child.bind(on_touch_up=child_up)
    try:
        advance_frames(2)
        touch = UnitTestTouch(parent.x + 155, parent.y + 125)
        touch.touch_down()
        # A tap shorter than drag_timeout, with something else consuming the
        # touch up, so the release only arrives through the delayed dispatch.
        Window.add_widget(overlay)
        touch.touch_up()
        kivy_clock_advance(0.2)
        assert len(releases) == 1
        # A tap must not read as a drag of the parent's offset.
        pos, opos, ppos = releases[0]
        assert opos == pos
        assert ppos == pos
    finally:
        Window.remove_widget(overlay)
        Window.remove_widget(parent)


@pytest.mark.parametrize(
    "drag_rectangle",
    [(0, 0, 180, 150), (0, 0, 20, 20)],
    ids=["inside_drag_rect", "outside_drag_rect"],
)
def test_tap_on_a_draggable_carousel(
    kivy_init, kivy_clock_advance, drag_rectangle
):
    # Carousel keeps its touch state under the same touch.ud key as
    # DragBehavior, and schedules a _do_touch_up of its own.
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.behaviors.drag import DragBehavior
    from kivy.uix.button import Button
    from kivy.uix.carousel import Carousel

    class DraggableCarousel(DragBehavior, Carousel):
        pass

    carousel = DraggableCarousel(
        size_hint=(None, None), size=(180, 150),
        drag_rectangle=drag_rectangle, drag_timeout=100)
    button = Button()
    carousel.add_widget(button)
    Window.add_widget(carousel)

    events = []
    button.bind(on_press=lambda *_: events.append("press"))
    button.bind(on_release=lambda *_: events.append("release"))
    try:
        advance_frames(2)
        touch = UnitTestTouch(90, 75)
        touch.touch_down()
        touch.touch_up()
        # Each class delays its own release, one after the other.
        for _ in range(3):
            kivy_clock_advance(0.2)
        assert events == ["press", "release"]
    finally:
        Window.remove_widget(carousel)
