from kivy.clock import Clock
from kivy.input.postproc import kivy_postproc_modules
from kivy.tests.common import GraphicUnitTest
from kivy.uix.widget import Widget


def repeating_events():
    return [ev for ev in Clock.get_events() if ev.loop]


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
        events_before = len(repeating_events())

        monitor.start(self.win, self.root)
        self.advance_frames(1)

        self.assertGreater(len(self.win.canvas.after.children), canvas_before)
        self.assertIn('fps', kivy_postproc_modules)
        self.assertEqual(len(repeating_events()), events_before + 2)

        monitor.stop(self.win, self.root)
        self.advance_frames(1)

        # nothing of the module is left behind
        self.assertEqual(len(self.win.canvas.after.children), canvas_before)
        self.assertEqual(len(self.win.get_property_observers('size')),
                         observers_before)
        self.assertEqual(len(repeating_events()), events_before)
        self.assertNotIn('fps', kivy_postproc_modules)
