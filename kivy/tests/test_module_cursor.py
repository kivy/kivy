'''
Cursor module: start() must be undone by stop(), on the handler and on the
canvas.
'''

from kivy.event import EventDispatcher
from kivy.properties import ListProperty
from kivy.tests.common import GraphicUnitTest
from kivy.uix.widget import Widget


class FakeTexture(object):
    size = (40, 40)


class FakeImage(object):
    def __init__(self, *args, **kwargs):
        self.texture = FakeTexture()


class FakeWin(EventDispatcher):
    mouse_pos = ListProperty([0, 0])


class FakeCtx(object):
    config = {}


def test_cursor_unbinds_mouse_pos():
    # no Window here on purpose: the module only needs a mouse_pos property
    from kivy.modules import cursor
    original_image = cursor.Image
    cursor.Image = FakeImage
    try:
        win = FakeWin()
        ctx = FakeCtx()
        cursor.start(win, ctx)
        assert win.get_property_observers('mouse_pos') != []
        cursor.stop(win, ctx)
        assert win.get_property_observers('mouse_pos') == []
    finally:
        cursor.Image = original_image


class CursorCanvasTestCase(GraphicUnitTest):
    '''The canvas side of the module, on a real window.'''

    def setUp(self):
        super().setUp()
        from kivy.base import EventLoop
        EventLoop.ensure_window()
        self.win = EventLoop.window
        for child in self.win.children[:]:
            self.win.remove_widget(child)
        self.render(Widget())

    def tearDown(self, *args, **kwargs):
        for attribute in ('_cursor', '_cursor_color'):
            if hasattr(self.win, attribute):
                delattr(self.win, attribute)
        super().tearDown(*args, **kwargs)

    def start_cursor(self):
        from kivy.modules import cursor
        ctx = FakeCtx()
        cursor.start(self.win, ctx)
        return ctx

    def draw_cursor(self):
        # what the first mouse move does: add a Color and a Rectangle
        from kivy.graphics.texture import Texture
        from kivy.modules import cursor
        texture = Texture.create(size=(40, 40))
        cursor._mouse_move(texture, (40, 40), (0, 0), self.win, (10, 10))

    def test_cycles_leave_nothing_on_the_canvas(self):
        from kivy.modules import cursor
        before = len(self.win.canvas.after.children)
        for _ in range(3):
            ctx = self.start_cursor()
            self.draw_cursor()
            cursor.stop(self.win, ctx)
        self.assertEqual(len(self.win.canvas.after.children), before)
        self.assertFalse(hasattr(self.win, '_cursor'))
        self.assertFalse(hasattr(self.win, '_cursor_color'))

    def test_stop_after_canvas_cleared(self):
        from kivy.modules import cursor
        ctx = self.start_cursor()
        self.draw_cursor()
        # the application clears the canvas under the module's feet
        self.win.canvas.after.clear()
        cursor.stop(self.win, ctx)
        self.assertFalse(hasattr(self.win, '_cursor'))
        self.assertFalse(hasattr(self.win, '_cursor_color'))
        self.assertEqual(self.win.get_property_observers('mouse_pos'), [])
