from kivy.tests.common import GraphicUnitTest


class SplitterTestCase(GraphicUnitTest):

    def build(self, sizable_from='right', **kwargs):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.splitter import Splitter
        from kivy.uix.widget import Widget

        orientation = 'horizontal'
        if sizable_from in ('top', 'bottom'):
            orientation = 'vertical'
        layout = BoxLayout(orientation=orientation, size=(1000, 1000))
        splitter = Splitter(sizable_from=sizable_from, **kwargs)
        splitter.add_widget(Widget())
        layout.add_widget(splitter)
        layout.add_widget(Widget())
        return layout, splitter

    def test_max_size_before_drag(self):
        layout, splitter = self.build(min_size=100, max_size=300)
        layout.do_layout()
        self.assertEqual(splitter.width, 300)

        layout.width = 2000
        layout.do_layout()
        self.assertEqual(splitter.width, 300)

    def test_min_size_before_drag(self):
        layout, splitter = self.build(min_size=400, max_size=600)
        layout.width = 500
        layout.do_layout()
        self.assertEqual(splitter.width, 400)

    def test_vertical_max_size_before_drag(self):
        layout, splitter = self.build(
            sizable_from='top', min_size=100, max_size=300)
        layout.do_layout()
        self.assertEqual(splitter.height, 300)
        self.assertIsNone(splitter.size_hint_max_x)

    def test_size_limits_follow_properties(self):
        layout, splitter = self.build(min_size=100, max_size=300)
        splitter.max_size = 200
        layout.do_layout()
        self.assertEqual(splitter.width, 200)

        splitter.sizable_from = 'bottom'
        self.assertIsNone(splitter.size_hint_min_x)
        self.assertIsNone(splitter.size_hint_max_x)
        self.assertEqual(splitter.size_hint_min_y, 100)
        self.assertEqual(splitter.size_hint_max_y, 200)
