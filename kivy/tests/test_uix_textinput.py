'''
uix.textinput tests
========================
'''

import unittest
from itertools import count

from kivy.core.window import Window
from kivy.lang import Builder
from kivy.tests.common import GraphicUnitTest, UTMotionEvent
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.textinput import TextInput, TextInputCutCopyPaste
from kivy.uix.widget import Widget
from kivy.clock import Clock

touch_id = count()


class TextInputTest(unittest.TestCase):

    def test_focusable_when_disabled(self):
        ti = TextInput()
        ti.disabled = True
        ti.focused = True
        ti.bind(focus=self.on_focused)

    def on_focused(self, instance, value):
        self.assertTrue(instance.focused, value)

    def test_wordbreak(self):
        self.test_txt = "Firstlongline\n\nSecondveryverylongline"

        ti = TextInput(width='30dp', size_hint_x=None)
        ti.bind(text=self.on_text)
        ti.text = self.test_txt

    def on_text(self, instance, value):
        # Check if text is modified while recreating from lines and lines_flags
        self.assertEqual(instance.text, self.test_txt)

        # Check if wordbreaking is correctly done
        # If so Secondvery... should start from the 7th line
        pos_S = self.test_txt.index('S')
        self.assertEqual(instance.get_cursor_from_index(pos_S), (0, 6))


class TextInputIMETest(unittest.TestCase):

    def test_ime(self):
        empty_ti = TextInput()
        empty_ti.focused = True
        ti = TextInput(text='abc')
        Window.dispatch('on_textedit', 'ㅎ')
        self.assertEqual(empty_ti.text, 'ㅎ')
        self.assertEqual(ti.text, 'abc')
        ti.focused = True
        Window.dispatch('on_textedit', 'ㅎ')
        self.assertEqual(ti.text, 'abcㅎ')
        Window.dispatch('on_textedit', '하')
        self.assertEqual(ti.text, 'abc하')
        Window.dispatch('on_textedit', '핫')
        Window.dispatch('on_textedit', '')
        Window.dispatch('on_textinput', '하')
        Window.dispatch('on_textedit', 'ㅅ')
        Window.dispatch('on_textedit', '세')
        self.assertEqual(ti.text, 'abc하세')

    def test_ime_composition_range(self):
        ti = TextInput(text='abc')
        ti.focused = True
        self.assertEqual(ti.cursor_index(), 3)
        try:
            Window.textedit_start = 1
            Window.textedit_length = 2
            Window.dispatch('on_textedit', 'はなよ')
            self.assertEqual(ti.text, 'abcはなよ')
            self.assertEqual(ti.cursor_index(), 4)
            self.assertEqual(ti._ime_selection, [4, 6])
            self.assertEqual(ti.selection_text, '')
            self.assertFalse(ti._selection)

            # Updating composition replaces full phrase even with inner cursor
            Window.textedit_start = 0
            Window.textedit_length = 1
            Window.dispatch('on_textedit', '花')
            self.assertEqual(ti.text, 'abc花')
            self.assertEqual(ti.cursor_index(), 3)
            self.assertEqual(ti._ime_selection, [3, 4])
            self.assertEqual(ti.selection_text, '')

            # Out-of-bounds start/length are clamped safely
            Window.textedit_start = 99
            Window.textedit_length = 99
            Window.dispatch('on_textedit', '木')
            self.assertEqual(ti.text, 'abc木')
            self.assertEqual(ti.cursor_index(), 4)
            self.assertIsNone(ti._ime_selection)

            # Cancelling composition clears text and IME highlight
            Window.textedit_start = None
            Window.textedit_length = 0
            Window.dispatch('on_textedit', '')
            self.assertEqual(ti.text, 'abc')
            self.assertEqual(ti.cursor_index(), 3)
            self.assertIsNone(ti._ime_selection)

            Window.dispatch('on_textinput', '花')
            self.assertEqual(ti.text, 'abc花')
            self.assertEqual(ti.cursor_index(), 4)
        finally:
            Window.textedit_start = None
            Window.textedit_length = 0
            ti.focused = False

    def test_ime_textinput_before_textedit_clear(self):
        ti = TextInput(text='before after')
        ti.focused = True
        ti.cursor = ti.get_cursor_from_index(6)
        try:
            Window.textedit_start = 1
            Window.textedit_length = 2
            Window.dispatch('on_textedit', 'はなよ')
            self.assertEqual(ti.text, 'beforeはなよ after')
            self.assertEqual(ti._ime_selection, [7, 9])

            # Linux IBus/fcitx order: on_textinput arrives before clear
            Window.dispatch('on_textinput', '花よ')
            Window.textedit_start = None
            Window.textedit_length = 0
            Window.dispatch('on_textedit', '')

            self.assertEqual(ti.text, 'before花よ after')
            self.assertEqual(ti.cursor_index(), 8)
            self.assertIsNone(ti._ime_selection)
            self.assertEqual(ti.selection_text, '')
        finally:
            Window.textedit_start = None
            Window.textedit_length = 0
            ti.focused = False

    def test_ime_non_bmp_utf16_conversion(self):
        from kivy.core.window import _utf16_range_to_chars

        # 'a𠮷b' -> UTF-16 units: 'a' (1), '𠮷' (2), 'b' (1)
        self.assertEqual(_utf16_range_to_chars('a𠮷b', 1, 2), (1, 1))
        self.assertEqual(_utf16_range_to_chars('a𠮷b', 3, 1), (2, 1))
        self.assertEqual(_utf16_range_to_chars('𠮷😀c', 4, 1), (2, 1))
        self.assertEqual(_utf16_range_to_chars('a𠮷b', -1, 0), (None, 0))
        # Offset inside a surrogate pair must not raise UnicodeDecodeError
        self.assertEqual(_utf16_range_to_chars('a\U00020BB7', 2, 0), (1, 0))
        self.assertEqual(_utf16_range_to_chars('a\U00020BB7', 2, 1), (1, 1))

    def test_ime_focus_change_resets_state(self):
        ti_a = TextInput(text='')
        ti_b = TextInput(text='')
        ti_a.focused = True
        try:
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(ti_a.text, 'はな')

            # Focus moves away before composition is cleared -> remove preedit
            ti_b.focused = True
            self.assertEqual(ti_a.text, '')
            self.assertEqual(ti_a._ime_composition, '')
            self.assertIsNone(ti_a._ime_start_index)
            self.assertIsNone(ti_a._ime_selection)

            # Returning to ti_a and typing/backspacing works normally
            ti_a.focused = True
            Window.dispatch('on_textinput', 'x')
            self.assertEqual(ti_a.text, 'x')
            ti_a.do_backspace()
            self.assertEqual(ti_a.text, '')
        finally:
            ti_a.focused = False
            ti_b.focused = False

    def test_ime_insert_text_during_composition(self):
        ti = TextInput(text='abc')
        ti.focused = True
        try:
            Window.textedit_start = 0
            Window.textedit_length = 3
            Window.dispatch('on_textedit', 'はなよ')
            self.assertEqual(ti.text, 'abcはなよ')

            ti.insert_text('!')
            Window.textedit_start = 0
            Window.textedit_length = 2
            Window.dispatch('on_textedit', '花よ')
            self.assertEqual(ti.text, 'abc!花よ')
        finally:
            Window.textedit_start = None
            Window.textedit_length = 0
            ti.focused = False

    def test_ime_wrapped_multiline_composition(self):
        ti = TextInput(text='abcdefghij ', width=120, multiline=True)
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'はなよはなよはなよ')
            self.assertGreater(len(ti._lines), 1)
            Window.dispatch('on_textedit', '花よ')
            self.assertEqual(ti.text, 'abcdefghij 花よ')
            Window.dispatch('on_textedit', '')
            self.assertEqual(ti.text, 'abcdefghij ')
        finally:
            ti.focused = False

    def test_ime_selection_adjusted_on_commit(self):
        ti = TextInput(text='abcdef')
        ti.focused = True
        ti.cursor = ti.get_cursor_from_index(3)
        try:
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(ti.text, 'abcはなdef')

            # Select 'def' (5..8) while composing
            ti.select_text(5, 8)
            self.assertEqual(ti.selection_text, 'def')

            # Committing removes 'はな', shifts selection to 'def', replaces it
            Window.dispatch('on_textinput', 'X')
            self.assertEqual(ti.text, 'abcX')
            self.assertEqual(ti.selection_text, '')
        finally:
            ti.focused = False

    def test_ime_insert_text_filter_preserves_composition(self):
        ti = TextInput(text='', input_filter='int')
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(ti.text, 'はな')

            # Rejected input must not remove the active composition
            ti.insert_text('abc')
            self.assertEqual(ti.text, 'はな')
            self.assertEqual(ti._ime_composition, 'はな')
        finally:
            ti.focused = False

    def test_textedit_range(self):
        from kivy.core.window import _textedit_range

        # No position from SDL
        self.assertEqual(_textedit_range('', 0, 0, 'win', 3004002), (None, 0))
        self.assertEqual(
            _textedit_range('はな', -1, -1, 'linux', 3004000), (None, 0)
        )

        # Windows before SDL 3.4.22: UTF-16 offsets ('𠮷' is two units)
        self.assertEqual(_textedit_range('𠮷野家', 2, 2, 'win', 3004002), (1, 2))

        # Windows from SDL 3.4.22, and macOS: already codepoints
        self.assertEqual(_textedit_range('𠮷野家', 1, 2, 'win', 3004022), (1, 2))
        self.assertEqual(
            _textedit_range('𠮷野家', 1, 2, 'macosx', 3004020), (1, 2)
        )

        # IBus sends length -1 with a cursor position
        self.assertEqual(_textedit_range('はな', 1, -1, 'linux', 3004000), (1, 0))

    def test_ime_int_filter_ignores_composition(self):
        ti = TextInput(text='12', input_filter='int')
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'あ')
            self.assertEqual(ti.text, '12あ')
            ti.insert_text('3')
            self.assertEqual(ti.text, '123')
        finally:
            ti.focused = False

    def test_ime_undo_during_composition(self):
        ti = TextInput(text='ab')
        ti.focused = True
        try:
            ti.insert_text('cd')  # undo entry: insert 2..4
            ti.cursor = ti.get_cursor_from_index(0)
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(ti.text, 'はなabcd')
            ti.do_undo()
            self.assertEqual(ti.text, 'ab')
        finally:
            ti.focused = False

    def test_ime_insert_text_cursor_outside_composition(self):
        ti = TextInput(text='5', input_filter='int')
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'あ')
            self.assertEqual(ti.text, '5あ')
            # Cursor moved before the composition (click or tap)
            ti.cursor = ti.get_cursor_from_index(0)
            ti.insert_text('-')
            self.assertEqual(ti.text, '-5')
            self.assertEqual(ti.cursor_index(), 1)
        finally:
            ti.focused = False

    def test_ime_insert_text_lands_at_cursor(self):
        ti = TextInput(text='abc')
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'はな')
            ti.cursor = ti.get_cursor_from_index(0)
            ti.insert_text('X')
            self.assertEqual(ti.text, 'Xabc')
        finally:
            ti.focused = False

    def test_ime_delete_selection_without_selection(self):
        ti = TextInput(text='abc')
        ti.focused = True
        try:
            Window.dispatch('on_textedit', 'はな')
            # Tab key, or cut() with nothing selected
            ti.delete_selection()
            self.assertEqual(ti.text, 'abcはな')
            self.assertEqual(ti._ime_composition, 'はな')
        finally:
            ti.focused = False

    def test_ime_readonly_ignores_composition(self):
        ti = TextInput(text='abc', readonly=True)
        ti.focused = True
        try:
            self.assertTrue(ti.focused)
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(ti.text, 'abc')
            self.assertEqual(ti._ime_composition, '')
        finally:
            ti.focused = False

    def test_ime_listener_signature_unchanged(self):
        received = []

        def listener(win, text):
            received.append((text, win.textedit_start, win.textedit_length))

        Window.bind(on_textedit=listener)
        try:
            Window.textedit_start = 1
            Window.textedit_length = 1
            Window.dispatch('on_textedit', 'はな')
            self.assertEqual(received, [('はな', 1, 1)])
        finally:
            Window.unbind(on_textedit=listener)
            Window.textedit_start = None
            Window.textedit_length = 0


class TextInputGraphicTest(GraphicUnitTest):
    def test_text_validate(self):
        ti = TextInput(multiline=False)
        ti.focus = True

        self.render(ti)
        self.assertFalse(ti.multiline)
        self.assertTrue(ti.focus)
        self.assertTrue(ti.text_validate_unfocus)

        ti.validate_test = None

        ti.bind(on_text_validate=lambda *_: setattr(
            ti, 'validate_test', True
        ))
        ti._key_down(
            (
                None,     # displayed_str
                None,     # internal_str
                'enter',  # internal_action
                1         # scale
            ),
            repeat=False
        )
        self.assertTrue(ti.validate_test)
        self.assertFalse(ti.focus)

        ti.validate_test = None
        ti.text_validate_unfocus = False
        ti.focus = True
        self.assertTrue(ti.focus)

        ti._key_down(
            (None, None, 'enter', 1),
            repeat=False
        )
        self.assertTrue(ti.validate_test)
        self.assertTrue(ti.focus)

    def check_typing(self, ti):
        self.addCleanup(setattr, ti, 'focus', False)
        text = ti.text
        self.render(ti)
        self.advance_frames(1)
        Window.dispatch('on_textinput', 'a')
        self.assertEqual(ti.text, text + 'a')

    def test_focus_in_constructor(self):
        self.check_typing(TextInput(focus=True))

    def test_focus_and_text_in_constructor(self):
        for kwargs in (
            {'focus': True, 'text': 'text'},
            {'text': 'text', 'focus': True},
        ):
            ti = TextInput(**kwargs)
            # the cursor starts to blink
            self.assertTrue(ti._trigger_cursor_reset.is_triggered)
            self.check_typing(ti)

    def test_focus_in_class_rule(self):
        class FocusedTextInput(TextInput):
            pass

        filename = 'test_focus_in_class_rule.kv'
        self.addCleanup(Builder.unload_file, filename)
        Builder.load_string(
            '<FocusedTextInput>:\n    focus: True', filename=filename)
        self.check_typing(FocusedTextInput())

    def test_focus_and_selection_in_class_rule(self):
        class RenameTextInput(TextInput):
            pass

        filename = 'test_focus_and_selection_in_class_rule.kv'
        self.addCleanup(Builder.unload_file, filename)
        Builder.load_string(
            '<RenameTextInput>:\n    text: "name"\n    focus: True\n'
            '    use_handles: True\n    on_kv_post: self.select_all()',
            filename=filename)
        ti = RenameTextInput()
        self.addCleanup(setattr, ti, 'focus', False)
        self.assertEqual(ti.selection_text, 'name')

    def test_focus_in_constructor_when_disabled(self):
        ti = TextInput(focus=True)
        for kwargs in (
            {'disabled': True},
            {'is_focusable': False},
            {'readonly': True, 'allow_copy': False},
        ):
            unfocused = TextInput(focus=True, text='text', **kwargs)
            self.assertFalse(unfocused.focus)
            # the other widget keeps the keyboard
            self.assertTrue(ti.focus)
            self.advance_frames(1)
            self.assertFalse(unfocused._do_blink_cursor_ev.is_triggered)
        self.check_typing(ti)

    def test_focus_behavior_in_constructor(self):
        class FocusableWidget(FocusBehavior, Widget):
            pass

        widget = FocusableWidget(focus=True, is_focusable=True)
        self.addCleanup(setattr, widget, 'focus', False)
        self.assertIsNotNone(widget.keyboard)

    def test_two_inputs_with_focus_in_constructor(self):
        first = TextInput(focus=True)
        second = TextInput(focus=True)
        self.assertFalse(first.focus)
        self.check_typing(second)
        self.assertEqual(first.text, '')
        # only the cursor of the second one blinks
        self.assertFalse(first._do_blink_cursor_ev.is_triggered)
        self.assertTrue(second._do_blink_cursor_ev.is_triggered)

    def test_disabled_input_leaves_assigned_keyboard_alone(self):
        keyboard = Window.request_keyboard(lambda: None, None)
        self.addCleanup(keyboard.release)
        first = TextInput(keyboard=keyboard, focus=True)
        self.assertFalse(
            TextInput(keyboard=keyboard, focus=True, disabled=True).focus)
        # the first input still loses the focus to another one
        second = TextInput(keyboard=keyboard, focus=True)
        self.assertFalse(first.focus)
        self.check_typing(second)
        self.assertEqual(first.text, '')

    def test_selection_enter_multiline(self):
        text = 'multiline\ntext'
        ti = TextInput(multiline=True, text=text)
        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        # assert cursor is here:
        # multiline
        # text$
        self.assertEqual(
            ti.cursor, (
                len(text.split('\n')[-1]),
                len(text.split('\n')) - 1
            )
        )

        # move and check position
        # mult$iline
        # text
        ti._key_down(     # push selection
            (
                None,     # displayed_str
                None,     # internal_str
                'shift',  # internal_action
                1         # scale
            ),
            repeat=False
        )
        ti._key_down(
            (None, None, 'cursor_up', 1),
            repeat=False
        )
        # pop selection
        ti._key_up(
            (None, None, 'shift', 1),
            repeat=False
        )
        self.assertEqual(
            ti.cursor, (
                len(text.split('\n')[-1]),
                len(text.split('\n')) - 2
            )
        )
        self.assertEqual(ti.text, text)

        # overwrite selection with \n
        ti._key_down(
            (None, None, 'enter', 1),
            repeat=False
        )
        self.assertEqual(ti.text, text[:4] + '\n')

    def test_selection_enter_singleline(self):
        text = 'singleline'
        ti = TextInput(multiline=False, text=text)
        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        # assert cursor is here:
        # singleline$
        self.assertEqual(ti.cursor, (len(text), 0))

        # move and check position
        # single$line
        steps = 4
        options = ((
            'enter',
            text
        ), (
            'backspace',
            text[:len(text) - steps]
        ))
        for key, txt in options:
            # push selection
            ti._key_down((None, None, 'shift', 1), repeat=False)
            for _ in range(steps):
                ti._key_down(
                    (None, None, 'cursor_left', 1),
                    repeat=False
                )

            # pop selection
            ti._key_up((None, None, 'shift', 1), repeat=False)
            self.assertEqual(
                ti.cursor, (len(text[:-steps]), 0)
            )
            self.assertEqual(ti.text, text)

            # try to overwrite selection with \n
            # (shouldn't work because single line)
            ti._key_down(
                (None, None, key, 1),
                repeat=False
            )
            self.assertEqual(ti.text, txt)
            ti._key_down((None, None, 'cursor_end', 1), repeat=False)

    def test_del(self):
        text = 'some_random_text'
        ti = TextInput(multiline=False, text=text)
        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        # assert cursor is here:
        self.assertEqual(ti.cursor, (len(text), 0))

        steps_skip = 2
        steps_select = 4
        del_key = 'del'

        for _ in range(steps_skip):
            ti._key_down(
                (None, None, 'cursor_left', 1),
                repeat=False
            )
        # cursor at the place of ^
        # some_random_te^xt

        # push selection
        ti._key_down((None, None, 'shift', 1), repeat=False)
        for _ in range(steps_select):
            ti._key_down(
                (None, None, 'cursor_left', 1),
                repeat=False
            )

        # pop selection
        ti._key_up((None, None, 'shift', 1), repeat=False)

        # cursor at the place of ^, selection between * chars
        # some_rando*^m_te*xt

        self.assertEqual(
            ti.cursor, (len(text[:-steps_select - steps_skip]), 0)
        )
        self.assertEqual(ti.text, text)

        ti._key_down(
            (None, None, del_key, 1),
            repeat=False
        )
        # cursor now at: some_rando^xt
        self.assertEqual(ti.text, 'some_randoxt')

        ti._key_down(
            (None, None, del_key, 1),
            repeat=False
        )
        self.assertEqual(ti.text, 'some_randot')

    def test_escape(self):
        text = 'some_random_text'
        escape_key = 'escape'
        ti = TextInput(multiline=False, text=text)
        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        ti._key_down(
            (None, None, escape_key, 1),
            repeat=False
        )
        self.assertFalse(ti.focus)
        self.assertEqual(ti.text, text)

    def test_no_shift_cursor_arrow_on_selection(self):
        text = 'some_random_text'
        ti = TextInput(multiline=False, text=text)
        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        # assert cursor is here:
        self.assertEqual(ti.cursor, (len(text), 0))

        steps_skip = 2
        steps_select = 4

        for _ in range(steps_skip):
            ti._key_down(
                (None, None, 'cursor_left', 1),
                repeat=False
            )
        # cursor at the place of ^
        # some_random_te^xt

        # push selection
        ti._key_down((None, None, 'shift', 1), repeat=False)
        for _ in range(steps_select):
            ti._key_down(
                (None, None, 'cursor_left', 1),
                repeat=False
            )

        # pop selection
        ti._key_up((None, None, 'shift', 1), repeat=False)

        # cursor at the place of ^, selection between * chars
        # some_rando*^m_te*xt

        ti._key_down(
            (None, None, 'cursor_right', 1),
            repeat=False
        )
        self.assertEqual(ti.cursor, (len(text) - steps_skip, 0))

    def test_cursor_movement_control(self):
        text = "these are\nmany words"
        ti = TextInput(multiline=True, text=text)

        ti.focus = True

        self.render(ti)
        self.assertTrue(ti.focus)

        # assert cursor is here:
        self.assertEqual(
            ti.cursor, (
                len(text.split('\n')[-1]),
                len(text.split('\n')) - 1
            )
        )

        options = (
                ('cursor_left', (5, 1)),
                ('cursor_left', (0, 1)),
                ('cursor_left', (6, 0)),
                ('cursor_right', (9, 0)),
                ('cursor_right', (4, 1)))

        for key, pos in options:
            ti._key_down((None, None, 'ctrl_L', 1), repeat=False)
            ti._key_down((None, None, key, 1), repeat=False)

            self.assertEqual(ti.cursor, pos)

            ti._key_up((None, None, 'ctrl_L', 1), repeat=False)

    def shift_lines(self, ti, direction):
        ti._key_down((None, None, 'alt_L', 1))
        ti._key_down((None, None, 'cursor_' + direction, 1))
        ti._key_up((None, None, 'alt_L', 1))
        self.advance_frames(1)

    def test_shift_lines(self):
        ti = TextInput(text='one\ntwo\nthree\nfour')
        self.render(ti)
        # 'fo|ur'
        ti.cursor = 2, 3
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'one\ntwo\nfour\nthree')
        self.assertEqual(ti.cursor, (2, 2))
        self.assertEqual(ti.selection_text, 'four\n')

        self.shift_lines(ti, 'up')
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'four\none\ntwo\nthree')
        # already the first line
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'four\none\ntwo\nthree')

        for _ in range(3):
            self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'one\ntwo\nthree\nfour')
        self.assertEqual(ti.cursor, (2, 3))
        self.assertEqual(ti.selection_text, 'four')
        # already the last line
        self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'one\ntwo\nthree\nfour')

    def test_shift_selected_lines(self):
        ti = TextInput(text='one\ntwo\nthree\nfour')
        self.render(ti)
        # from 'o|ne' to 't|wo'
        ti.cursor = 1, 1
        ti.select_text(1, 5)
        self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'three\none\ntwo\nfour')
        self.assertEqual(ti.selection_text, 'one\ntwo\n')
        self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'three\nfour\none\ntwo')
        self.assertEqual(ti.selection_text, 'one\ntwo')

    def test_shift_wrapped_lines(self):
        text = 'one\nsome words that need several rows\ntwo'
        ti = TextInput(text=text, size_hint=(None, None), width='100dp')
        self.render(ti)
        self.assertGreater(len(ti._lines), 4)
        # cursor in a row in the middle of the wrapped line
        ti.cursor = 1, 2
        self.shift_lines(ti, 'up')
        self.assertEqual(
            ti.text, 'some words that need several rows\none\ntwo')
        self.assertEqual(ti.cursor, (1, 1))
        self.assertEqual(
            (list(ti._lines), ti._lines_flags), ti._split_smart(ti.text))
        self.shift_lines(ti, 'down')
        self.shift_lines(ti, 'down')
        self.assertEqual(
            ti.text, 'one\ntwo\nsome words that need several rows')

    def test_undo_shift_lines(self):
        ti = TextInput(text='one\ntwo\nthree')
        self.render(ti)
        ti.cursor = 1, 2
        self.shift_lines(ti, 'up')
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'three\none\ntwo')
        ti.do_undo()
        self.assertEqual(ti.text, 'one\nthree\ntwo')
        ti.do_undo()
        self.assertEqual(ti.text, 'one\ntwo\nthree')
        self.assertEqual(ti.cursor, (1, 2))
        ti.do_redo()
        ti.do_redo()
        self.assertEqual(ti.text, 'three\none\ntwo')
        self.assertEqual(ti.cursor, (1, 0))

    def test_shift_lines_with_stale_selection(self):
        ti = TextInput(text='one\ntwo\nthree\nfour')
        self.render(ti)
        ti.select_all()
        # setting the text doesn't clear the selection
        ti.text = 'a\nb'
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'a\nb')

        # the text can also change before the moved lines are selected
        ti.text = 'one\ntwo\nthree\nfour'
        ti.cancel_selection()
        ti.cursor = 0, 3
        ti.do_cursor_movement('cursor_up', alt=True)
        ti.text = 'a\nb'
        self.advance_frames(1)
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'b\na')

    def test_shift_lines_with_blank_last_line(self):
        ti = TextInput(text='a\n\nb')
        self.render(ti)
        ti.select_text(0, 3)
        self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'b\na\n')
        # already the last lines
        self.shift_lines(ti, 'down')
        self.assertEqual(ti.text, 'b\na\n')
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'a\n\nb')

        # a new selection of the same text doesn't include the blank line
        self.shift_lines(ti, 'down')
        start, end = ti.selection_from, ti.selection_to
        ti.cancel_selection()
        ti.select_text(start, end)
        self.shift_lines(ti, 'up')
        self.assertEqual(ti.text, 'a\nb\n')

    def test_shift_lines_waits_for_ime_composition(self):
        for direction in 'up', 'down':
            for committed in 'HA', '':
                with self.subTest(direction=direction, committed=committed):
                    ti = TextInput(text='one\ntwo\nthree')
                    self.render(ti)
                    ti.cursor = 3, 1
                    ti.window_on_textedit(None, 'ha')
                    self.shift_lines(ti, direction)
                    self.assertEqual(ti.text, 'one\ntwoha\nthree')
                    self.assertEqual(ti.selection_text, '')

                    # The IME commits or cancels the composition
                    ti.window_on_textedit(None, '')
                    if committed:
                        ti.keyboard_on_textinput(None, committed)
                    self.assertEqual(ti.text, f'one\ntwo{committed}\nthree')

                    self.shift_lines(ti, 'up')
                    self.assertEqual(ti.text, f'two{committed}\none\nthree')

    def test_undo_and_redo_when_readonly(self):
        ti = TextInput(text='one\ntwo')
        self.render(ti)
        ti.cursor = 0, 1
        self.shift_lines(ti, 'up')
        ti.readonly = True
        ti.do_undo()
        self.assertEqual(ti.text, 'two\none')
        ti.readonly = False
        ti.do_redo()
        self.assertEqual(ti.text, 'two\none')
        ti.do_undo()
        self.assertEqual(ti.text, 'one\ntwo')
        ti.readonly = True
        ti.do_redo()
        self.assertEqual(ti.text, 'one\ntwo')

    def test_shift_lines_after_failed_undo(self):
        ti = TextInput(text='1\n2\n3\n4')
        self.render(ti)
        ti.cursor = 0, 3
        for _ in range(3):
            self.shift_lines(ti, 'up')
        ti.text = 'x\ny'
        for _ in range(3):
            ti.do_undo()
        self.advance_frames(1)
        ti.cancel_selection()
        ti.cursor = 0, 1
        text = ti.text
        self.shift_lines(ti, 'up')
        self.assertNotEqual(ti.text, text)

    def test_triple_tap_selects_line(self):
        text = 'one\nsome words that need several rows\ntwo'
        ti = TextInput(text=text, size_hint=(None, None), width='100dp')
        self.render(ti)
        for cursor, line in (
            ((1, 0), 'one\n'),
            ((1, 2), 'some words that need several rows\n'),
            ((1, len(ti._lines) - 1), 'two'),
        ):
            ti.cursor = cursor
            ti.dispatch('on_triple_tap')
            self.advance_frames(1)
            self.assertEqual(ti.selection_text, line)

    def test_cursor_blink(self):
        ti = TextInput(cursor_blink=True)
        ti.focus = True

        # overwrite blinking event, because too long delay
        ti._do_blink_cursor_ev = Clock.create_trigger(
            ti._do_blink_cursor, 0.01, interval=True
        )

        self.render(ti)

        # from kwargs cursor_blink == True
        self.assertTrue(ti.cursor_blink)
        self.assertTrue(ti._do_blink_cursor_ev.is_triggered)

        # set whether to blink & check if resets
        ti.cursor_blink = False
        for i in range(30):
            self.advance_frames(int(0.01 * Clock._max_fps) + 1)
            self.assertFalse(ti._do_blink_cursor_ev.is_triggered)

            # no blinking, cursor visible
            self.assertFalse(ti._cursor_blink)

        ti.cursor_blink = True
        self.assertTrue(ti.cursor_blink)
        for i in range(30):
            self.advance_frames(int(0.01 * Clock._max_fps) + 1)
            self.assertTrue(ti._do_blink_cursor_ev.is_triggered)

    def test_visible_lines_range(self):
        ti = self.make_scrollable_text_input()
        assert ti._visible_lines_range == (20, 30)

        ti.height = ti_height_for_x_lines(ti, 2.5)
        ti.do_cursor_movement('cursor_home', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 3)

        ti.height = ti_height_for_x_lines(ti, 0)
        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 0)

    def test_keyboard_scroll(self):
        ti = self.make_scrollable_text_input()

        prev_cursor = ti.cursor
        ti.do_cursor_movement('cursor_home', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 10)
        assert prev_cursor != ti.cursor

        prev_cursor = ti.cursor
        ti.do_cursor_movement('cursor_down', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (1, 11)
        # cursor position (col and row) should not be
        # changed by "ctrl + cursor_down" and "ctrl + cursor_up"
        assert prev_cursor == ti.cursor

        prev_cursor = ti.cursor
        ti.do_cursor_movement('cursor_up', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 10)
        assert prev_cursor == ti.cursor

        prev_cursor = ti.cursor
        ti.do_cursor_movement('cursor_end', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (20, 30)
        assert prev_cursor != ti.cursor

    def test_scroll_doesnt_move_cursor(self):
        ti = self.make_scrollable_text_input()

        from kivy.base import EventLoop
        win = EventLoop.window
        touch = UTMotionEvent("unittest", next(touch_id), {
            "x": ti.center_x / float(win.width),
            "y": ti.center_y / float(win.height),
        })
        touch.profile.append('button')
        touch.button = 'scrolldown'

        prev_cursor = ti.cursor
        assert ti._visible_lines_range == (20, 30)
        EventLoop.post_dispatch_input("begin", touch)
        EventLoop.post_dispatch_input("end", touch)
        self.advance_frames(1)
        assert ti._visible_lines_range == (
            20 - ti.lines_to_scroll, 30 - ti.lines_to_scroll
        )
        assert ti.cursor == prev_cursor

    def test_vertical_scroll_doesnt_depend_on_lines_rendering(self):
        # TextInput.on_touch_down was checking the possibility to scroll_up
        # using the positions of the rendered lines' rects. These positions
        # don't change when the lines are skipped (e.g. during fast scroll
        # or ctrl+cursor_home) which lead to scroll freeze
        ti = self.make_scrollable_text_input()

        # move viewport to the first line
        ti.do_cursor_movement('cursor_home', control=True)
        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 10)

        from kivy.base import EventLoop
        win = EventLoop.window

        # slowly scroll to the last line to render all lines at least once
        # little overscroll is important for detection
        # lines scrolled at once will follow the lines_to_scroll property
        for _ in range(0, 30, ti.lines_to_scroll):
            touch = UTMotionEvent("unittest", next(touch_id), {
                "x": ti.center_x / float(win.width),
                "y": ti.center_y / float(win.height),
            })
            touch.profile.append('button')
            touch.button = 'scrollup'

            EventLoop.post_dispatch_input("begin", touch)
            EventLoop.post_dispatch_input("end", touch)
            self.advance_frames(1)
        assert ti._visible_lines_range == (20, 30)

        # jump to the first line again
        ti.do_cursor_movement('cursor_home', control=True)

        # temp fix: only change of cursor position triggers update as for now
        ti._trigger_update_graphics()

        self.advance_frames(1)
        assert ti._visible_lines_range == (0, 10)

        # scrolling up should work now
        touch = UTMotionEvent("unittest", next(touch_id), {
            "x": ti.center_x / float(win.width),
            "y": ti.center_y / float(win.height),
        })
        touch.profile.append('button')
        touch.button = 'scrollup'
        EventLoop.post_dispatch_input("begin", touch)
        EventLoop.post_dispatch_input("end", touch)
        self.advance_frames(1)
        assert ti._visible_lines_range == (
            ti.lines_to_scroll, 10 + ti.lines_to_scroll
        )

    def test_selectall_copy_paste(self):
        text = 'test'
        ti = TextInput(multiline=False, text=text)
        ti.focus = True
        self.render(ti)

        from kivy.base import EventLoop
        win = EventLoop.window

        # select all
        # win.dispatch(event_name, key, scancode, kstr, modifiers)
        win.dispatch('on_key_down', 97, 4, 'a', ['capslock', 'ctrl'])
        win.dispatch('on_key_up', 97, 4)
        self.advance_frames(1)

        # copy
        win.dispatch('on_key_down', 99, 6, 'c',
                     ['capslock', 'numlock', 'ctrl'])
        win.dispatch('on_key_up', 99, 6)
        self.advance_frames(1)

        # home
        win.dispatch('on_key_down', 278, 74, None, ['capslock'])
        win.dispatch('on_key_up', 278, 74)
        self.advance_frames(1)

        # paste
        win.dispatch('on_key_down', 118, 25, 'v', ['numlock', 'ctrl'])
        win.dispatch('on_key_up', 118, 25)
        self.advance_frames(1)

        assert ti.text == 'testtest'

    def make_scrollable_text_input(self, num_of_lines=30, n_lines_to_show=10):
        """Prepare and start rendering the scrollable text input.

           num_of_lines -- amount of dummy lines used as contents
           n_lines_to_show -- amount of lines to fit in viewport
        """
        # create TextInput instance with dummy contents
        text = '\n'.join(map(str, range(num_of_lines)))
        ti = TextInput(text=text)
        ti.focus = True

        # use container to have flexible TextInput size
        container = Widget()
        container.add_widget(ti)
        self.render(container)

        # change TextInput's size to contain the needed amount of lines
        ti.height = ti_height_for_x_lines(ti, n_lines_to_show)
        self.advance_frames(1)
        return ti

    def test_cutcopypastebubble_content(self):
        tibubble = TextInputCutCopyPaste(textinput=TextInput())
        assert tibubble.but_copy.parent == tibubble.content
        assert tibubble.but_cut.parent == tibubble.content
        assert tibubble.but_paste.parent == tibubble.content
        assert tibubble.but_selectall.parent == tibubble.content

    def test_multiline_false_text_shortened_resets_scroll_x(self):
        ti = TextInput(
            multiline=False, size_hint=(None, None), size=(100, 40)
        )
        self.render(ti)

        ti.text = 'a' * 100
        self.advance_frames(1)
        self.assertGreater(ti.scroll_x, 0)

        ti.text = 'hello'
        self.advance_frames(1)
        self.assertEqual(ti.scroll_x, 0)

    def test_multiline_false_text_shortened_clamps_scroll_x(self):
        ti = TextInput(
            multiline=False, size_hint=(None, None), size=(100, 40)
        )
        self.render(ti)

        ti.text = 'a' * 100
        self.advance_frames(1)
        long_scroll = ti.scroll_x
        self.assertGreater(long_scroll, 0)

        ti.text = 'b' * 30
        self.advance_frames(1)
        self.assertEqual(ti.scroll_x, ti.get_max_scroll_x())
        self.assertLess(ti.scroll_x, long_scroll)


def ti_height_for_x_lines(ti, x):
    """Calculate TextInput height required to display x lines in viewport.

    ti -- TextInput object being used
    x -- number of lines to display
    """
    padding_top = ti.padding[1]
    padding_bottom = ti.padding[3]
    return int((ti.line_height + ti.line_spacing) * x
               + padding_top + padding_bottom)


class VKeyboardTabTest(GraphicUnitTest):

    def setUp(self):
        super().setUp()
        win = self.Window
        self._orig_allow_vkeyboard = win.allow_vkeyboard
        self._orig_docked_vkeyboard = win.docked_vkeyboard
        self._orig_use_syskeyboard = win.use_syskeyboard
        self._orig_keyboards = dict(win._keyboards)
        win.allow_vkeyboard = True
        win.docked_vkeyboard = True
        win.use_syskeyboard = False

    def tearDown(self):
        win = self.Window
        # Release while allow_vkeyboard is still True so the docked
        # vkeyboard is let go, then drop the cached 'single' vkeyboard:
        # later tests expect the window's keyboards as they were.
        win.release_all_keyboards()
        win._keyboards.clear()
        win._keyboards.update(self._orig_keyboards)
        win.allow_vkeyboard = self._orig_allow_vkeyboard
        win.docked_vkeyboard = self._orig_docked_vkeyboard
        win.use_syskeyboard = self._orig_use_syskeyboard
        super().tearDown()

    def _press_vkeyboard_tab(self, vkeyboard):
        orig_get_key = vkeyboard.get_key_at_pos
        vkeyboard.get_key_at_pos = (
            lambda x, y: (['\u21B9', '\t', 'tab', 1.5], (2, 0))
        )
        try:
            class _FakeTouch:
                uid = 1
                pos = vkeyboard.to_window(
                    vkeyboard.width / 2, vkeyboard.height / 2
                )
                ud = {}

            touch = _FakeTouch()
            vkeyboard.process_key_on(touch)
            vkeyboard.process_key_up(touch)
        finally:
            vkeyboard.get_key_at_pos = orig_get_key

    def test_vkeyboard_write_tab_false_moves_focus(self):
        from kivy.uix.boxlayout import BoxLayout

        box = BoxLayout(orientation='vertical')
        ti1 = TextInput(text='first', write_tab=False)
        ti2 = TextInput(text='second', write_tab=False)
        box.add_widget(ti1)
        box.add_widget(ti2)
        self.render(box)

        ti1.focus = True
        self.advance_frames(1)
        self.assertTrue(ti1.focus)
        self.assertIsNotNone(ti1._keyboard)

        self._press_vkeyboard_tab(ti1._keyboard.widget)
        self.advance_frames(1)

        self.assertFalse(ti1.focus)
        self.assertTrue(ti2.focus)
        self.assertEqual(ti1.text, 'first')

    def test_vkeyboard_write_tab_true_inserts_tab(self):
        from kivy.uix.boxlayout import BoxLayout

        box = BoxLayout(orientation='vertical')
        ti1 = TextInput(text='first', write_tab=True)
        ti2 = TextInput(text='second', write_tab=True)
        box.add_widget(ti1)
        box.add_widget(ti2)
        self.render(box)

        ti1.focus = True
        self.advance_frames(1)
        self.assertTrue(ti1.focus)
        self.assertIsNotNone(ti1._keyboard)

        self._press_vkeyboard_tab(ti1._keyboard.widget)
        self.advance_frames(1)

        self.assertTrue(ti1.focus)
        self.assertFalse(ti2.focus)
        self.assertNotEqual(ti1.text, 'first')


if __name__ == '__main__':
    import unittest
    unittest.main()
