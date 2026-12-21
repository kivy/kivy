'''
Cursor module: the mouse_pos handler must be removed again on stop().
'''

from kivy.event import EventDispatcher
from kivy.properties import ListProperty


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
