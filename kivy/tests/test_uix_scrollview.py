from kivy.tests.common import GraphicUnitTest

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.treeview import TreeView, TreeViewNode
from kivy.uix.widget import Widget
from kivy.base import EventLoop
from kivy.clock import Clock
from kivy.tests.common import UTMotionEvent

from time import sleep
from itertools import count

DEBUG = False
touch_id = count()


class _TestGrid(GridLayout):
    def __init__(self, **kwargs):
        kwargs['cols'] = 1
        kwargs['spacing'] = 10
        kwargs['size_hint'] = (None, None)
        super(_TestGrid, self).__init__(**kwargs)
        self.bind(minimum_height=self.setter('height'))
        self.bind(minimum_width=self.setter('width'))

        for i in range(10):
            self.add_widget(Label(
                size_hint=(None, None),
                height=100, width=1000,
                text=str(i)
            ))


class _TestScrollbarHorizontal(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_width'] = 20
        kwargs['do_scroll_y'] = False
        super(_TestScrollbarHorizontal, self).__init__(**kwargs)


class _TestScrollbarVertical(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_width'] = 20
        kwargs['do_scroll_x'] = False
        super(_TestScrollbarVertical, self).__init__(**kwargs)


class _TestScrollbarBoth(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_width'] = 20
        super(_TestScrollbarBoth, self).__init__(**kwargs)


class _TestScrollbarHorizontalMargin(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_margin'] = 40
        kwargs['bar_width'] = 20
        kwargs['do_scroll_y'] = False
        super(_TestScrollbarHorizontalMargin, self).__init__(**kwargs)


class _TestScrollbarVerticalMargin(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_margin'] = 40
        kwargs['bar_width'] = 20
        kwargs['do_scroll_x'] = False
        super(_TestScrollbarVerticalMargin, self).__init__(**kwargs)


class _TestScrollbarBothMargin(ScrollView):
    def __init__(self, **kwargs):
        kwargs['scroll_type'] = ["bars"]
        kwargs['bar_margin'] = 40
        kwargs['bar_width'] = 20
        super(_TestScrollbarBothMargin, self).__init__(**kwargs)


class ScrollViewTestCase(GraphicUnitTest):
    framecount = 0

    def process_points(self, scroll, points):
        win = EventLoop.window
        dt = 0.02

        for point in points:
            if DEBUG:
                print('point:', point, scroll.scroll_x, scroll.scroll_y)
                Clock.schedule_once(lambda *dt: sleep(0.5), 0)
                self.render(scroll)

            x, y, nx, ny, pos_x, pos_y, border_check = point
            scroll.bar_pos = (pos_x, pos_y)

            touch = UTMotionEvent("unittest", next(touch_id), {
                "x": x / float(win.width),
                "y": y / float(win.height),
            })

            # we start with the default top-left corner
            self.assertAlmostEqual(scroll.scroll_x, 0.0, delta=dt)
            self.assertAlmostEqual(scroll.scroll_y, 1.0, delta=dt)

            # check the collision with the margin empty area
            if border_check:
                EventLoop.post_dispatch_input("begin", touch)
                touch.move({
                    "x": nx / float(win.width),
                    "y": ny / float(win.height)
                })
                EventLoop.post_dispatch_input("update", touch)
                EventLoop.post_dispatch_input("end", touch)

                self.assertAlmostEqual(scroll.scroll_x, 0.0, delta=dt)
                self.assertAlmostEqual(scroll.scroll_y, 1.0, delta=dt)
                return

            EventLoop.post_dispatch_input("begin", touch)
            touch.move({
                "x": nx / float(win.width),
                "y": ny / float(win.height)
            })
            EventLoop.post_dispatch_input("update", touch)
            EventLoop.post_dispatch_input("end", touch)

            if DEBUG:
                print(scroll.scroll_x, scroll.scroll_y)
                Clock.schedule_once(lambda *dt: sleep(0.5), 0)
                self.render(scroll)

            # check the scroll position
            self.assertAlmostEqual(
                scroll.scroll_x, 0.0 if x == nx else 1.0,
                delta=dt
            )
            self.assertAlmostEqual(
                scroll.scroll_y, 1.0 if y == ny else 0.0,
                delta=dt
            )

            # reset scroll to original state
            scroll.scroll_x = 0.0
            scroll.scroll_y = 1.0

    def test_scrollbar_horizontal(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarHorizontal()
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        points = [
            [left, bottom, right, bottom, 'bottom', 'right', False],
            [left, top, right, top, 'top', 'right', False]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_scrollbar_vertical(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarVertical()
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        points = [
            [right, top, right, bottom, 'bottom', 'right', False],
            [left, top, left, bottom, 'bottom', 'left', False]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_scrollbar_both(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarBoth()
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        points = [
            [left, bottom, right, bottom, 'bottom', 'right', False],
            [left, top, right, top, 'top', 'right', False],
            [right, top, right, bottom, 'bottom', 'right', False],
            [left, top, left, bottom, 'bottom', 'left', False]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_scrollbar_horizontal_margin(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarHorizontalMargin()
        margin = scroll.bar_margin
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        # touch in the half of the bar
        m = margin + scroll.bar_width / 2.0
        points = [
            [left, bottom + m, right, bottom + m, 'bottom', 'right', False],
            [left, top - m, right, top - m, 'top', 'right', False],
            [left, bottom, right, bottom, 'bottom', 'right', True],
            [left, top, right, top, 'top', 'right', True]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_scrollbar_vertical_margin(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarVerticalMargin()
        margin = scroll.bar_margin
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        # touch in the half of the bar
        m = margin + scroll.bar_width / 2.0
        points = [
            [right - m, top, right - m, bottom, 'bottom', 'right', False],
            [left + m, top, left + m, bottom, 'bottom', 'left', False],
            [right, top, right, bottom, 'bottom', 'right', True],
            [left, top, left, bottom, 'bottom', 'left', True]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_scrollbar_both_margin(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = _TestScrollbarBothMargin()
        margin = scroll.bar_margin
        scroll.add_widget(grid)
        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        left, right = scroll.to_window(scroll.x, scroll.right)
        bottom, top = scroll.to_window(scroll.y, scroll.top)

        # touch in the half of the bar
        m = margin + scroll.bar_width / 2.0
        points = [
            [left, bottom + m, right, bottom + m, 'bottom', 'right', False],
            [left, top - m, right, top - m, 'top', 'right', False],
            [right - m, top, right - m, bottom, 'bottom', 'right', False],
            [left + m, top, left + m, bottom, 'bottom', 'left', False],
            [left, bottom, right, bottom, 'bottom', 'right', True],
            [left, top, right, top, 'top', 'right', True],
            [right, top, right, bottom, 'bottom', 'right', True],
            [left, top, left, bottom, 'bottom', 'left', True]
        ]
        self.process_points(scroll, points)
        self.render(scroll)

    def test_smooth_scroll_end(self):
        EventLoop.ensure_window()
        win = EventLoop.window
        grid = _TestGrid()
        scroll = ScrollView(smooth_scroll_end=10)

        assert scroll.smooth_scroll_end == 10
        scroll.add_widget(grid)

        # XXX this shouldn't be needed, but previous tests apparently
        # don't cleanup
        while win.children:
            win.remove_widget(win.children[0])

        win.add_widget(scroll)

        # get widgets ready
        EventLoop.idle()

        e = scroll.effect_y
        assert e.velocity == 0

        touch = UTMotionEvent("unittest", next(touch_id), {
            "x": scroll.center_x / float(win.width),
            "y": scroll.center_y / float(win.height),
        })

        touch.profile.append('button')
        touch.button = 'scrollup'

        EventLoop.post_dispatch_input("begin", touch)
        # EventLoop.post_dispatch_input("update", touch)
        assert e.velocity == 10 * scroll.scroll_wheel_distance
        EventLoop.idle()
        assert 0 < e.velocity < 10 * scroll.scroll_wheel_distance
        EventLoop.post_dispatch_input("end", touch)
        EventLoop.idle()
        assert 0 < e.velocity < 10 * scroll.scroll_wheel_distance

        # wait for velocity to die off
        while e.velocity:
            EventLoop.idle()

        touch = UTMotionEvent("unittest", next(touch_id), {
            "x": scroll.center_x / float(win.width),
            "y": scroll.center_y / float(win.height),
        })
        touch.profile.append('button')
        touch.button = 'scrolldown'

        EventLoop.post_dispatch_input("begin", touch)
        # EventLoop.post_dispatch_input("update", touch)
        assert e.velocity == -10 * scroll.scroll_wheel_distance
        EventLoop.idle()
        assert 0 > e.velocity > -10 * scroll.scroll_wheel_distance
        EventLoop.post_dispatch_input("end", touch)
        EventLoop.idle()
        assert 0 > e.velocity > -10 * scroll.scroll_wheel_distance

    def test_drag_empty_content(self):
        # Overscrolling content of height 0 (e.g. an empty RecycleView)
        # must not divide by zero in DampedScrollEffect.
        EventLoop.ensure_window()
        win = EventLoop.window
        scroll = ScrollView()
        scroll.add_widget(Widget(size_hint_y=None, height=0))

        while win.children:
            win.remove_widget(win.children[0])

        win.add_widget(scroll)
        EventLoop.idle()

        touch = UTMotionEvent("unittest", next(touch_id), {
            "x": scroll.center_x / float(win.width),
            "y": scroll.center_y / float(win.height),
        })
        EventLoop.post_dispatch_input("begin", touch)
        overscrolls = []
        for step in range(1, 5):
            touch.move({
                "x": scroll.center_x / float(win.width),
                "y": (scroll.center_y - step * 20) / float(win.height),
            })
            EventLoop.post_dispatch_input("update", touch)
            overscrolls.append(scroll.effect_y.overscroll)
        assert scroll.effect_y.overscroll != 0
        # the overscroll keeps following the finger instead of freezing
        assert abs(overscrolls[-1]) > abs(overscrolls[1])
        EventLoop.post_dispatch_input("end", touch)

        # the effect springs back to the content edge
        start = Clock.get_time()
        while scroll.effect_y.overscroll and Clock.get_time() - start < 5:
            EventLoop.idle()
        assert scroll.effect_y.overscroll == 0
        self.assertAlmostEqual(scroll.scroll_y, 1.0, delta=0.01)

    def touch_at(self, x, y):
        win = EventLoop.window
        return {"x": x / float(win.width), "y": y / float(win.height)}

    def test_scroll_enabled_during_touch(self):
        # Issue #2935: a direction that is enabled during a touch must not
        # raise an IndexError, or jump if it was scrolled before.
        scroll = ScrollView(always_overscroll=False)
        scroll.add_widget(Widget(size_hint=(None, None), size=(2000, 2000)))
        self.add_to_window(scroll)
        EventLoop.idle()

        cx, cy = scroll.center
        for axis, x, y in (('y', 0, 1), ('x', -1, 0), ('y', 0, 1)):
            scroll.effect_x.halt()
            scroll.effect_y.halt()
            scroll.do_scroll_x = axis != 'x'
            scroll.do_scroll_y = axis != 'y'
            scroll.scroll_x = 0
            scroll.scroll_y = 1
            EventLoop.idle()

            # the touch starts somewhere else each time
            cx -= 20
            cy -= 20
            touch = UTMotionEvent(
                "unittest", next(touch_id), self.touch_at(cx, cy))
            EventLoop.post_dispatch_input("begin", touch)
            touch.move(self.touch_at(cx + x * 60, cy + y * 60))
            EventLoop.post_dispatch_input("update", touch)
            scroll.do_scroll_x = scroll.do_scroll_y = True
            touch.move(self.touch_at(cx + x * 90, cy + y * 90))
            EventLoop.post_dispatch_input("update", touch)

            # the content moves by the 30 pixels since it is enabled
            if axis == 'x':
                moved = scroll.scroll_x * (2000 - scroll.width)
            else:
                moved = (1 - scroll.scroll_y) * (2000 - scroll.height)
            self.assertAlmostEqual(moved, 30, delta=0.5)
            EventLoop.post_dispatch_input("end", touch)

    def test_scroll_disabled_during_touch(self):
        # The effect has to return from an overscroll if its direction is
        # disabled before the end of the touch.
        scroll = ScrollView()
        scroll.add_widget(Widget(size_hint_y=None, height=2000))
        self.add_to_window(scroll)
        EventLoop.idle()

        cx, cy = scroll.center
        touch = UTMotionEvent(
            "unittest", next(touch_id), self.touch_at(cx, cy))
        EventLoop.post_dispatch_input("begin", touch)
        for step in range(1, 5):
            touch.move(self.touch_at(cx, cy - step * 20))
            EventLoop.post_dispatch_input("update", touch)
        assert scroll.scroll_y > 1
        scroll.do_scroll_y = False
        EventLoop.post_dispatch_input("end", touch)

        start = Clock.get_time()
        while scroll.effect_y.overscroll and Clock.get_time() - start < 5:
            EventLoop.idle()
        self.assertAlmostEqual(scroll.scroll_y, 1.0, delta=0.01)

    def test_scroll_to_content_shorter_than_viewport(self):
        # Issue #8717: scroll_to must not jump short content to the bottom
        # when always_overscroll is enabled (the default).
        EventLoop.ensure_window()
        win = EventLoop.window
        while win.children:
            win.remove_widget(win.children[0])

        scroll = ScrollView(size_hint=(None, None), size=(400, 400))
        grid = GridLayout(
            cols=1,
            row_force_default=True,
            row_default_height=70,
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter('height'))
        scroll.add_widget(grid)
        win.add_widget(scroll)

        w1 = Widget()
        grid.add_widget(w1)
        self.advance_frames(5)
        self.assertAlmostEqual(scroll.scroll_y, 1.0)
        self.assertAlmostEqual(scroll.g_translate.y, scroll.top - grid.height)

        # Already visible and shorter than the ScrollView: stays at the top.
        scroll.scroll_to(w1, animate=False)
        self.advance_frames(5)
        self.assertAlmostEqual(scroll.scroll_y, 1.0)
        self.assertAlmostEqual(scroll.g_translate.y, scroll.top - grid.height)

        # Overscrolled down while shorter: returns to the top.
        scroll.scroll_y = 0.0
        self.advance_frames(5)
        scroll.scroll_to(w1, animate=False)
        self.advance_frames(5)
        self.assertAlmostEqual(scroll.scroll_y, 1.0)
        self.assertAlmostEqual(scroll.g_translate.y, scroll.top - grid.height)

        # Equal height boundary: stays at scroll_y=1.0.
        scroll.height = grid.height
        self.advance_frames(5)
        scroll.scroll_to(w1, animate=False)
        self.advance_frames(5)
        self.assertAlmostEqual(scroll.scroll_y, 1.0)
        scroll.height = 400
        self.advance_frames(5)

        # Content taller than the ScrollView: scrolls down to reveal the item.
        for _ in range(6):
            last = Widget()
            grid.add_widget(last)
        self.advance_frames(5)
        self.assertGreater(grid.height, scroll.height)
        scroll.scroll_to(last, animate=False)
        self.advance_frames(5)
        self.assertLess(scroll.scroll_y, 1.0)
        pos = scroll.parent.to_widget(*last.to_window(*last.pos))
        cor = scroll.parent.to_widget(*last.to_window(last.right, last.top))
        self.assertGreaterEqual(pos[1], scroll.y)
        self.assertLessEqual(cor[1], scroll.top)

    def add_to_window(self, widget):
        EventLoop.ensure_window()
        win = EventLoop.window
        while win.children:
            win.remove_widget(win.children[0])
        win.add_widget(widget)

    def assert_visible(self, scroll, widget):
        bottom = scroll.parent.to_widget(*widget.to_window(*widget.pos))[1]
        self.assertGreaterEqual(bottom, scroll.y)
        self.assertLessEqual(bottom + widget.height, scroll.top)

    def test_scroll_to_keeps_scroll_y_of_horizontal_strip(self):
        # A strip that only scrolls sideways, resting at the bottom.
        scroll = ScrollView(
            size_hint=(None, None), size=(400, 400),
            do_scroll_y=False, scroll_y=0)
        strip = GridLayout(
            rows=1, col_force_default=True, col_default_width=100,
            size_hint=(None, None), height=100)
        strip.bind(minimum_width=strip.setter('width'))
        for _ in range(8):
            last = Widget()
            strip.add_widget(last)
        scroll.add_widget(strip)
        self.add_to_window(scroll)
        self.advance_frames(5)

        scroll.scroll_to(last, animate=False)
        self.advance_frames(5)

        self.assertAlmostEqual(scroll.scroll_x, 1.0)
        self.assertAlmostEqual(scroll.scroll_y, 0.0)
        self.assertAlmostEqual(scroll.g_translate.y, scroll.y)

    def test_scroll_to_keeps_log_at_its_newest_line(self):
        # Without overscroll, scroll_y=0 set while the log is short makes it
        # follow the newest line once it is taller than the ScrollView.
        scroll = ScrollView(
            size_hint=(None, None), size=(400, 400),
            always_overscroll=False, scroll_y=0)
        log = GridLayout(
            cols=1, row_force_default=True, row_default_height=70,
            size_hint_y=None)
        log.bind(minimum_height=log.setter('height'))
        line = Widget()
        log.add_widget(line)
        scroll.add_widget(log)
        self.add_to_window(scroll)
        self.advance_frames(5)

        scroll.scroll_to(line, animate=False)
        self.advance_frames(5)
        self.assertAlmostEqual(scroll.scroll_y, 0.0)

        for _ in range(9):
            line = Widget()
            log.add_widget(line)
        self.advance_frames(5)
        self.assertGreater(log.height, scroll.height)
        self.assertAlmostEqual(scroll.scroll_y, 0.0)
        self.assert_visible(scroll, line)

    def test_scroll_to_waits_for_nested_layout(self):
        # Only the inner layout is pending when scroll_to is called.
        scroll = ScrollView(size_hint=(None, None), size=(400, 400))
        content = BoxLayout(orientation='vertical', size_hint_y=None)
        content.bind(minimum_height=content.setter('height'))
        grid = GridLayout(
            cols=1, row_force_default=True, row_default_height=70,
            size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        for _ in range(5):
            grid.add_widget(Widget())
        content.add_widget(grid)
        scroll.add_widget(content)
        self.add_to_window(scroll)
        self.advance_frames(5)
        self.assertLess(content.height, scroll.height)

        row = Widget()
        grid.add_widget(row)
        self.assertFalse(content._trigger_layout.is_triggered)
        scroll.scroll_to(row, animate=False)
        self.advance_frames(5)

        self.assertGreater(content.height, scroll.height)
        self.assert_visible(scroll, row)

    def test_scroll_to_waits_for_tree_view(self):
        # TreeView has a _trigger_layout but isn't a Layout.
        scroll = ScrollView(size_hint=(None, None), size=(400, 400))
        tree = TreeView(hide_root=True, size_hint_y=None)
        tree.bind(minimum_height=tree.setter('height'))

        class Node(Widget, TreeViewNode):
            pass

        def add_node():
            return tree.add_node(Node(size_hint_y=None, height=70))

        for _ in range(5):
            add_node()
        scroll.add_widget(tree)
        self.add_to_window(scroll)
        self.advance_frames(5)
        self.assertLess(tree.height, scroll.height)

        node = add_node()
        scroll.scroll_to(node, animate=False)
        self.advance_frames(5)

        self.assertGreater(tree.height, scroll.height)
        self.assert_visible(scroll, node)


if __name__ == '__main__':
    import unittest
    unittest.main()
