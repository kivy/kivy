import re

import pytest


@pytest.fixture
def code_colors(kivy_init, monkeypatch):
    """Return a function that lists the characters a CodeInput shows, each with
    its color.
    """
    from kivy.cache import Cache
    from kivy.uix import codeinput

    markups = {}

    class Label(codeinput.Label):

        def refresh(self):
            super().refresh()
            markups[self.texture] = self.text

    monkeypatch.setattr(codeinput, 'Label', Label)
    # so that every label is created here
    Cache.remove('textinput.label')

    def get_colors(widget):
        result = []
        for texture in widget._lines_labels:
            colors = []
            for part in re.split(r'(\[.*?\])', markups[texture]):
                if part.startswith('[color='):
                    colors.append(part[len('[color='):-1])
                elif part == '[/color]':
                    colors.pop()
                elif not part.startswith('['):
                    result.extend((char, colors[-1]) for char in part)
        return result

    return get_colors


def create_code_input(**kwargs):
    from kivy.uix.codeinput import CodeInput

    widget = CodeInput(size=(200, 200), size_hint=(None, None), **kwargs)
    widget._refresh_text_from_property()
    return widget


def assert_colors_ignore_wrapping(widget, code_colors):
    """The rows of a wrapped line have the colors of the line in one row."""
    lines = widget.text.split('\n')
    assert len(widget._lines) > len(lines)
    unwrapped = create_code_input(text=widget.text, do_wrap=False)
    assert unwrapped._lines == lines
    assert code_colors(widget) == code_colors(unwrapped)


@pytest.mark.parametrize('text', [
    # https://github.com/kivy/kivy/issues/6115
    'x = "This is a very long literal string."',
    # https://github.com/kivy/kivy/issues/6577
    '# a comment that is not in a single row, for sure',
    'def f():\n\treturn ["one string", "for the list"]  # if it is\n\tpass',
])
def test_colors_of_wrapped_lines(code_colors, text):
    assert_colors_ignore_wrapping(create_code_input(text=text), code_colors)


def test_colors_of_wrapped_lines_after_edits(code_colors):
    widget = create_code_input(text='x = this is not a string for now')
    assert_colors_ignore_wrapping(widget, code_colors)

    # the rows after the quote become a string
    widget.cursor = widget.get_cursor_from_index(len('x = '))
    widget.insert_text('"')
    assert_colors_ignore_wrapping(widget, code_colors)

    # type in the last row
    widget.cursor = widget.get_cursor_from_index(len(widget.text))
    for char in 'if"':
        widget.insert_text(char)
        assert_colors_ignore_wrapping(widget, code_colors)

    # and back to no string
    widget.cursor = widget.get_cursor_from_index(len('x = "'))
    widget.do_backspace()
    assert_colors_ignore_wrapping(widget, code_colors)


def test_colors_change_with_style_name(code_colors):
    widget = create_code_input(text='x = "text"')
    old_colors = code_colors(widget)

    widget.style_name = 'monokai'
    widget._refresh_text_from_property()

    new_colors = code_colors(widget)
    assert [char for char, _ in new_colors] == list(widget.text)
    assert new_colors != old_colors
