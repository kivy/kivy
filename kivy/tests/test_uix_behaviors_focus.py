'''
FocusBehavior tests
===================
'''

import unittest

from kivy.tests.common import GraphicUnitTest, UTMotionEvent
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget


class Focusable(FocusBehavior, Widget):
    pass


class RedirectingFocusable(Focusable):
    '''Gives the focus to `redirect_to` when it loses it, from the class
    handler rather than a bound one.'''

    redirect_to = None

    def on_focus(self, instance, value):
        if not value and self.redirect_to:
            self.redirect_to.focus = True


class RedirectingTextInput(RedirectingFocusable, TextInput):
    pass


class FocusRedirectTest(GraphicUnitTest):
    '''A handler of on_focus may move the focus while its widget loses it,
    see issue #9192.'''

    framecount = 0

    def tearDown(self, fake=False):
        for widget in list(FocusBehavior._keyboards.values()):
            if widget:
                widget.focus = False
        super().tearDown(fake)

    def add(self, *widgets):
        from kivy.core.window import Window
        for i, widget in enumerate(widgets):
            widget.size = (50, 50)
            widget.pos = (i * 60, 0)
            Window.add_widget(widget)
        return widgets

    def assert_only_focused(self, focused, widgets):
        self.assertEqual([w for w in widgets if w.focus], [focused])
        self.assertEqual(
            [w for w in FocusBehavior._keyboards.values() if w], [focused])
        self.assertIs(focused.keyboard.target, focused)

    def redirect(self, widget, target):
        def on_focus(instance, value):
            if not value:
                target.focus = True
        widget.bind(focus=on_focus)
        self.addCleanup(widget.unbind, focus=on_focus)
        return on_focus

    def test_bound_handler(self):
        for cls in (Focusable, TextInput):
            with self.subTest(cls=cls.__name__):
                one, two, three = widgets = self.add(cls(), cls(), cls())
                self.redirect(one, two)
                one.focus = True
                three.focus = True
                self.assert_only_focused(two, widgets)
                three.focus = True
                self.assert_only_focused(three, widgets)

    def test_class_handler(self):
        for cls in (RedirectingFocusable, RedirectingTextInput):
            with self.subTest(cls=cls.__name__):
                one, two, three = widgets = self.add(cls(), cls(), cls())
                one.redirect_to = two
                one.focus = True
                three.focus = True
                self.assert_only_focused(two, widgets)

    def test_handler_keeps_the_focus(self):
        # e.g. the text is not valid, so the user has to correct it first
        one, two = widgets = self.add(TextInput(), TextInput())
        handler = self.redirect(one, one)
        one.focus = True
        two.focus = True
        self.assert_only_focused(one, widgets)
        one.unbind(focus=handler)
        two.focus = True
        self.assert_only_focused(two, widgets)

    def test_unfocus_with_redirect(self):
        one, two = widgets = self.add(TextInput(), TextInput())
        self.redirect(one, two)
        one.focus = True
        one.focus = False
        self.assert_only_focused(two, widgets)

    def test_touch(self):
        one, two, three = widgets = self.add(
            TextInput(), TextInput(), TextInput())
        one_handler = self.redirect(one, two)
        two_handler = self.redirect(two, one)
        one.focus = True
        self.advance_frames(1)
        from kivy.base import EventLoop
        win = EventLoop.window
        touch = UTMotionEvent('unittest', 1, {
            'x': three.center_x / float(win.width),
            'y': three.center_y / float(win.height),
        })
        EventLoop.post_dispatch_input('begin', touch)
        EventLoop.post_dispatch_input('end', touch)
        self.assert_only_focused(two, widgets)
        one.unbind(focus=one_handler)
        two.unbind(focus=two_handler)

    def test_shared_keyboard(self):
        # the keyboard is assigned rather than requested by the widgets
        one, two, three = widgets = self.add(
            Focusable(), Focusable(), Focusable())
        from kivy.core.window import Window
        keyboard = Window.request_keyboard(None, None)
        for widget in widgets:
            widget.keyboard = keyboard
        self.redirect(one, two)
        one.focus = True
        three.focus = True
        self.assertEqual([w for w in widgets if w.focus], [two])
        self.assertIs(FocusBehavior._keyboards[keyboard], two)
        two.focus = False
        three.focus = True
        self.assertEqual([w for w in widgets if w.focus], [three])

    def test_only_focused_text_input_gets_ime_text(self):
        from kivy.core.window import Window
        one, two, three = self.add(TextInput(), TextInput(), TextInput())
        self.redirect(one, two)
        one.focus = True
        three.focus = True
        Window.dispatch('on_textedit', 'ㅎ')
        self.assertEqual([one.text, two.text, three.text], ['', 'ㅎ', ''])

    def test_redirected_widget_gets_text(self):
        from kivy.core.window import Window
        one, two, three = self.add(TextInput(), TextInput(), TextInput())
        self.redirect(one, two)
        one.focus = True
        three.focus = True
        self.advance_frames(1)
        Window.dispatch('on_textinput', 'a')
        self.assertEqual([one.text, two.text, three.text], ['', 'a', ''])


if __name__ == '__main__':
    unittest.main()
