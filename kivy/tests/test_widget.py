import unittest
from tempfile import mkdtemp
from shutil import rmtree

from kivy.tests.common import GraphicUnitTest


class WidgetTestCase(unittest.TestCase):

    def setUp(self):
        from kivy.uix.widget import Widget
        self.cls = Widget
        self.root = Widget()

    def test_add_remove_widget(self):
        root = self.root
        self.assertEqual(root.children, [])
        c1 = self.cls()
        root.add_widget(c1)
        self.assertEqual(root.children, [c1])
        root.remove_widget(c1)
        self.assertEqual(root.children, [])

    def _bind_children_observer(self, widget, readd):
        # Like the Inspector, which keeps itself on top by removing and
        # re-adding itself from a `children` observer, while add_widget()
        # is still running.
        root = self.root
        state = {'busy': False, 'canvas_seen': None}

        def observer(instance, children):
            if state['busy'] or widget not in children:
                return
            state['canvas_seen'] = widget.canvas in root.canvas.children
            state['busy'] = True
            root.remove_widget(widget)
            if readd:
                root.add_widget(widget)
            state['busy'] = False

        root.bind(children=observer)
        return state, observer

    def test_children_observer_readding_widget_adds_canvas_once(self):
        root = self.root
        for index in (0, 1):
            root.clear_widgets()
            root.add_widget(self.cls())
            root.add_widget(self.cls())
            widget = self.cls()
            state, observer = self._bind_children_observer(
                widget, readd=True)
            root.add_widget(widget, index=index)
            root.unbind(children=observer)
            self.assertTrue(state['canvas_seen'], index)
            self.assertEqual(root.children.count(widget), 1, index)
            self.assertEqual(
                root.canvas.children.count(widget.canvas), 1, index)

            root.remove_widget(widget)
            self.assertNotIn(widget.canvas, root.canvas.children, index)
            # remove_widget() unbinds the motion filter observer once; a
            # second binding would still register the widget.
            widget.register_for_motion_event('hover')
            self.assertNotIn('hover', root.motion_filter, index)

    def test_children_observer_removing_widget_leaves_no_canvas(self):
        root = self.root
        widget = self.cls()
        widget.register_for_motion_event('hover')
        self._bind_children_observer(widget, readd=False)
        root.add_widget(widget)
        self.assertEqual(root.children, [])
        self.assertIsNone(widget.parent)
        self.assertNotIn(widget.canvas, root.canvas.children)
        self.assertNotIn('hover', root.motion_filter)

    def test_invalid_add_widget(self):
        from kivy.uix.widget import WidgetException
        try:
            # None of them should work
            self.root.add_widget(None)
            self.root.add_widget(WidgetException)
            self.root.add_widget(self.cls)
            self.fail()
        except WidgetException:
            pass

    def test_clear_widgets(self):
        root = self.root
        self.assertEqual(root.children, [])

        c1 = self.cls()
        c2 = self.cls()
        c3 = self.cls()
        root.add_widget(c1, index=0)
        root.add_widget(c2, index=1)
        root.add_widget(c3, index=2)
        self.assertEqual(root.children, [c1, c2, c3])

        root.clear_widgets([c2])
        self.assertEqual(root.children, [c1, c3])

        root.clear_widgets([])
        self.assertEqual(root.children, [c1, c3])

        root.clear_widgets()
        self.assertEqual(root.children, [])

    def test_clear_widgets_children(self):
        root = self.root
        for _ in range(10):
            root.add_widget(self.cls())
        self.assertEqual(len(root.children), 10)

        root.clear_widgets(root.children)
        self.assertEqual(root.children, [])

    def test_position(self):
        wid = self.root
        wid.x = 50
        self.assertEqual(wid.x, 50)
        self.assertEqual(wid.pos, [50, 0])
        wid.y = 60
        self.assertEqual(wid.y, 60)
        self.assertEqual(wid.pos, [50, 60])
        wid.pos = (0, 0)
        self.assertEqual(wid.pos, [0, 0])
        self.assertEqual(wid.x, 0)
        self.assertEqual(wid.y, 0)

    def test_size(self):
        wid = self.root
        wid.width = 50
        self.assertEqual(wid.width, 50)
        self.assertEqual(wid.size, [50, 100])
        wid.height = 60
        self.assertEqual(wid.height, 60)
        self.assertEqual(wid.size, [50, 60])
        wid.size = (100, 100)
        self.assertEqual(wid.size, [100, 100])
        self.assertEqual(wid.width, 100)
        self.assertEqual(wid.height, 100)

    def test_collision(self):
        wid = self.root
        self.assertEqual(wid.pos, [0, 0])
        self.assertEqual(wid.size, [100, 100])
        self.assertEqual(wid.collide_point(-1, -1), False)
        self.assertEqual(wid.collide_point(0, 0), True)
        self.assertEqual(wid.collide_point(50, 50), True)
        self.assertEqual(wid.collide_point(100, 100), True)
        self.assertEqual(wid.collide_point(200, 0), False)
        self.assertEqual(wid.collide_point(500, 500), False)

    # Currently rejected with a Shader didn't link, but work alone.
    @unittest.skip("Doesn't work with testsuite, but work alone")
    def test_export_to_png(self):
        from kivy.core.image import Image as CoreImage
        from kivy.uix.button import Button
        from os.path import join

        wid = Button(text='test', size=(200, 100), size_hint=(None, None))
        self.root.add_widget(wid)

        tmp = mkdtemp()
        wid.export_to_png(join(tmp, 'a.png'))
        wid.export_to_png(join(tmp, 'b.png'), scale=.5)
        wid.export_to_png(join(tmp, 'c.png'), scale=2)

        self.assertEqual(CoreImage(join(tmp, 'a.png')).size, (200, 100))
        self.assertEqual(CoreImage(join(tmp, 'b.png')).size, (100, 50))
        self.assertEqual(CoreImage(join(tmp, 'c.png')).size, (400, 200))
        rmtree(tmp)

        self.root.remove_widget(wid)

    def test_disabled(self):
        from kivy.uix.widget import Widget
        w = Widget(disabled=None)
        w.disabled = False
        w.disabled = True
        self.assertEqual(w.disabled, True)


class WidgetExportTestCase(GraphicUnitTest):
    framecount = 0

    def check_canvas_restored(self, parent, **kwargs):
        # https://github.com/kivy/kivy/issues/7454
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget

        widget = Widget()
        parent.add_widget(widget, **kwargs)
        self.render(parent)
        self.advance_frames(2)
        with widget.canvas:
            color = Color(1, 0, 0)
            Rectangle(pos=widget.pos, size=widget.size)
        group = widget.canvas.parent_group
        children = group.children[:]

        pixels = widget.export_as_image().texture.pixels
        self.assertEqual(pixels[:4], b'\xff\x00\x00\xff')
        self.assertIs(widget.canvas.parent_group, group)
        self.assertEqual(group.children, children)

        # A change of the widget is drawn.
        self.advance_frames(2)
        self.assertFalse(self.Window.canvas.needs_redraw)
        color.rgb = 0, 1, 0
        self.assertTrue(self.Window.canvas.needs_redraw)

        parent.remove_widget(widget)
        self.assertNotIn(widget.canvas, group.children)
        self.assertIsNone(widget.canvas.parent_group)

    def test_export(self):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget

        parent = BoxLayout()
        parent.add_widget(Widget())
        parent.add_widget(Widget())
        self.check_canvas_restored(parent, index=1)

    def test_export_in_canvas_before(self):
        from kivy.uix.floatlayout import FloatLayout
        self.check_canvas_restored(FloatLayout(), canvas='before')

    def test_export_in_scrollview(self):
        from kivy.uix.scrollview import ScrollView
        self.check_canvas_restored(ScrollView())

    def test_export_in_effectwidget(self):
        from kivy.uix.effectwidget import EffectWidget
        self.check_canvas_restored(EffectWidget())

    def test_export_without_parent(self):
        from kivy.uix.widget import Widget
        widget = Widget()
        widget.export_as_image()
        self.assertIsNone(widget.canvas.parent_group)
