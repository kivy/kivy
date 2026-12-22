from kivy.clock import Clock
from kivy.input.postproc import kivy_postproc_modules
from kivy.tests.common import GraphicUnitTest
from kivy.uix.widget import Widget


def monitor_events():
    # only the module's own callbacks: widgets left over from earlier tests
    # can start or finish animations while this test advances frames
    from kivy.modules import monitor
    callbacks = (monitor.update_fps, monitor.update_stats)
    return [ev for ev in Clock.get_events()
            if getattr(ev.get_callback(), 'func', None) in callbacks]


class MonitorModuleTestCase(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        from kivy.base import EventLoop
        EventLoop.ensure_window()
        self.win = EventLoop.window
        for child in self.win.children[:]:
            self.win.remove_widget(child)
        self.root = Widget()
        self.render(self.root)

    def tearDown(self, *args, **kwargs):
        from kivy.modules import monitor
        monitor.stop(self.win, self.root)
        super().tearDown(*args, **kwargs)

    def test_stop_undoes_start(self):
        from kivy.modules import monitor

        canvas_before = len(self.win.canvas.after.children)
        observers_before = len(self.win.get_property_observers('size'))
        events_before = len(monitor_events())

        monitor.start(self.win, self.root)
        self.advance_frames(1)

        self.assertGreater(len(self.win.canvas.after.children), canvas_before)
        self.assertIn('fps', kivy_postproc_modules)
        self.assertEqual(len(monitor_events()), events_before + 2)

        monitor.stop(self.win, self.root)
        self.advance_frames(1)

        # nothing of the module is left behind
        self.assertEqual(len(self.win.canvas.after.children), canvas_before)
        self.assertEqual(len(self.win.get_property_observers('size')),
                         observers_before)
        self.assertEqual(len(monitor_events()), events_before)
        self.assertNotIn('fps', kivy_postproc_modules)

    def test_restart_after_stop(self):
        from kivy.base import EventLoop
        from kivy.modules import monitor

        monitor.start(self.win, self.root)
        self.advance_frames(1)
        first = kivy_postproc_modules['fps']
        self.assertIn(first, EventLoop.postproc_modules)

        # input while the module is running, then stop
        first.process([object()] * 5)
        self.assertEqual(monitor._statsinput, 5)
        monitor.stop(self.win, self.root)
        self.assertNotIn(first, EventLoop.postproc_modules)
        self.assertEqual(monitor._statsinput, 0)
        self.assertEqual(monitor._maxinput, -1)

        # a restart has to hook into the event loop again, or the graph gets
        # no input at all
        monitor.start(self.win, self.root)
        self.advance_frames(1)
        second = kivy_postproc_modules['fps']
        self.assertIsNot(second, first)
        self.assertIn(second, EventLoop.postproc_modules)
        monitor.stop(self.win, self.root)
        self.assertNotIn(second, EventLoop.postproc_modules)

    def test_stop_after_canvas_cleared(self):
        from kivy.modules import monitor

        observers_before = len(self.win.get_property_observers('size'))
        monitor.start(self.win, self.root)
        self.advance_frames(1)
        # the application clears the canvas under the module's feet
        self.win.canvas.after.clear()
        monitor.stop(self.win, self.root)
        self.assertNotIn('fps', kivy_postproc_modules)
        self.assertEqual(len(self.win.get_property_observers('size')),
                         observers_before)
        self.assertEqual(self.root.instructions, [])
