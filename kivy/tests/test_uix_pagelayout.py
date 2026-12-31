import pytest

EVENTS = ('on_touch_down', 'on_touch_move', 'on_touch_up')


@pytest.fixture()
def make_layout(kivy_init):
    """Return a function that shows a PageLayout and records the touch events
    each page receives, as (page number, event name).
    """
    from kivy.core.window import Window
    from kivy.tests.common import advance_frames
    from kivy.uix.pagelayout import PageLayout
    from kivy.uix.widget import Widget

    def make(n_pages, page=0, cls=PageLayout, consume=True, **kwargs):
        events = []

        class Page(Widget):
            def record(self, event, touch):
                events.append((self.number, event))
                return consume

            def on_touch_down(self, touch):
                return self.record('on_touch_down', touch)

            def on_touch_move(self, touch):
                return self.record('on_touch_move', touch)

            def on_touch_up(self, touch):
                return self.record('on_touch_up', touch)

        layout = cls(page=page, anim_kwargs={'d': 0}, **kwargs)
        for number in range(n_pages):
            widget = Page()
            widget.number = number
            layout.add_widget(widget)
        Window.add_widget(layout)
        advance_frames(3)
        return layout, events

    return make


@pytest.mark.parametrize('n_pages, page', [
    (n_pages, page) for n_pages in range(1, 5) for page in range(n_pages)])
def test_touch_goes_to_current_page(make_layout, n_pages, page):
    from kivy.tests.common import UnitTestTouch

    layout, events = make_layout(n_pages, page)
    touch = UnitTestTouch(*layout.center)
    touch.touch_down()
    touch.touch_move(layout.center_x + 10, layout.center_y)
    touch.touch_up()
    assert events == [(page, event) for event in EVENTS]


def test_touch_reaches_handlers_bound_to_the_page(make_layout):
    from kivy.tests.common import UnitTestTouch

    layout, events = make_layout(3)
    handled = []
    for event in EVENTS:
        layout.children[-1].fbind(
            event, lambda name, *_: handled.append(name), event)
    touch = UnitTestTouch(*layout.center)
    touch.touch_down()
    touch.touch_move(layout.center_x + 10, layout.center_y)
    touch.touch_up()
    assert handled == list(EVENTS)


def test_page_layout_combined_with_button_behavior(make_layout):
    from kivy.tests.common import UnitTestTouch
    from kivy.uix.behaviors import ButtonBehavior
    from kivy.uix.pagelayout import PageLayout

    class ButtonPageLayout(ButtonBehavior, PageLayout):
        pass

    layout, events = make_layout(
        2, cls=ButtonPageLayout, consume=False, border=0)
    fired = []
    layout.bind(on_press=lambda *_: fired.append('on_press'),
                on_release=lambda *_: fired.append('on_release'))
    touch = UnitTestTouch(*layout.center)
    touch.touch_down()
    touch.touch_move(layout.center_x + 10, layout.center_y)
    touch.touch_up()
    assert fired == ['on_press', 'on_release']
    assert events == [(0, event) for event in EVENTS]


def test_touch_stays_with_its_page_when_the_page_changes(make_layout):
    from kivy.tests.common import UnitTestTouch

    layout, events = make_layout(3)
    touch = UnitTestTouch(*layout.center)
    touch.touch_down()
    layout.page = 1
    touch.touch_move(layout.center_x + 10, layout.center_y)
    touch.touch_up()
    assert events == [(0, event) for event in EVENTS]


@pytest.mark.parametrize('change', ['remove', 'disable'])
def test_touch_ends_when_page_is_unavailable(make_layout, change):
    from kivy.tests.common import UnitTestTouch

    layout, events = make_layout(3)
    touch = UnitTestTouch(*layout.center)
    touch.touch_down()
    if change == 'remove':
        layout.remove_widget(layout.children[-1])
    else:
        layout.disabled = True
    touch.touch_move(layout.center_x + 10, layout.center_y)
    touch.touch_up()
    assert events == [(0, 'on_touch_down')]


@pytest.mark.parametrize('start, direction', [(0, 1), (1, 1), (1, -1), (2, -1)])
def test_swipe_changes_page_without_touching_it(make_layout, start, direction):
    from kivy.tests.common import UnitTestTouch

    layout, events = make_layout(3, start)
    begin, end = layout.right - 5, layout.x + 5
    if direction < 0:
        begin, end = end, begin
    touch = UnitTestTouch(begin, layout.center_y)
    touch.touch_down()
    touch.touch_move(end, layout.center_y)
    touch.touch_up()
    assert layout.page == start + direction
    assert events == []
