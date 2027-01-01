'''
FocusBehavior tests
===================
'''

import gc
import weakref

import pytest

from kivy.clock import Clock
from kivy.tests.common import GraphicUnitTest
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget


@pytest.mark.parametrize('link, reverse', [
    ('focus_next', 'focus_previous'),
    ('focus_previous', 'focus_next'),
])
def test_replace_collected_focus_target(link, reverse):
    class Field(FocusBehavior, Widget):
        pass

    field = Field()
    old = Field()
    old_ref = weakref.ref(old)
    # A widget obtained through a KV id is a weak proxy.
    setattr(field, link, old.proxy_ref)
    del old
    gc.collect()
    assert old_ref() is None

    new = Field()
    setattr(field, link, new)
    assert getattr(field, link) is new
    assert getattr(new, reverse) is field


class MoveFocusFromHandlerTest(GraphicUnitTest):
    '''Moving the focus from an on_focus handler, see issue #9192.'''

    framecount = 0

    def setUp(self):
        super().setUp()
        self.widgets = [TextInput(), TextInput(), TextInput()]
        for widget in self.widgets:
            self.Window.add_widget(widget)
        self.advance_frames(1)

    def tearDown(self, fake=False):
        # the error leaves the keyboard half released, so reset it by hand
        keyboard = self.Window._system_keyboard
        for widget in self.widgets:
            keyboard.unbind(
                on_key_down=widget.keyboard_on_key_down,
                on_key_up=widget.keyboard_on_key_up,
                on_textinput=widget.keyboard_on_textinput)
            self.Window.unbind(on_textedit=widget.window_on_textedit)
        keyboard.callback = None
        self.Window.release_keyboard()
        FocusBehavior._keyboards.pop(keyboard, None)
        super().tearDown(fake)

    def test_direct_move_explains_the_error(self):
        one, two, three = self.widgets

        def on_focus(instance, value):
            if not value:
                two.focus = True

        one.bind(focus=on_focus)
        one.focus = True
        with pytest.raises(RuntimeError, match='on_focus handler'):
            three.focus = True

    def test_scheduled_move(self):
        one, two, three = self.widgets

        def move_focus(dt):
            two.focus = True

        def on_focus(instance, value):
            if not value:
                Clock.schedule_once(move_focus)

        one.bind(focus=on_focus)
        one.focus = True
        three.focus = True
        assert [w.focus for w in self.widgets] == [False, False, True]
        self.advance_frames(1)
        assert [w.focus for w in self.widgets] == [False, True, False]

        self.Window.dispatch('on_textinput', 'a')
        assert [w.text for w in self.widgets] == ['', 'a', '']
