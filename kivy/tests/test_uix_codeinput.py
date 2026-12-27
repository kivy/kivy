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
    from kivy.clock import Clock
    from kivy.uix.codeinput import CodeInput

    kwargs.setdefault('size', (200, 200))
    widget = CodeInput(size_hint=(None, None), **kwargs)
    widget._refresh_text_from_property()
    # run what was scheduled when it was created
    Clock.tick()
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


def test_text_handler_removes_the_edited_row(kivy_init):
    widget = create_code_input(text='a = 1\nb = 2\nc = 3')
    widget.cursor = (5, 2)

    def keep_two_lines(widget, text):
        if text.count('\n') > 1:
            widget.text = text.split('\n', 1)[1]

    widget.bind(text=keep_two_lines)
    widget.insert_text('4')
    assert widget._lines == ['b = 2', 'c = 34']


def get_style(name):
    from pygments.styles import get_style_by_name

    return get_style_by_name(name)


@pytest.mark.parametrize('name, value', [
    ('style_name', 'monokai'), ('style', get_style('monokai'))])
def test_colors_change_with_style(code_colors, name, value):
    from kivy.clock import Clock

    widget = create_code_input(text='x = "text"')
    old_colors = code_colors(widget)

    setattr(widget, name, value)
    Clock.tick()

    new_colors = code_colors(widget)
    assert [char for char, _ in new_colors] == list(widget.text)
    assert new_colors != old_colors


# bold characters have another width in this font
PROPORTIONAL_FONT = {'font_name': 'Roboto', 'font_size': 30}


def assert_offsets_match_rows(widget):
    """The cursor, a selection and a touch at the end of a row are where the
    text of the row ends.
    """
    for row, line in enumerate(widget._lines):
        width = widget._lines_labels[row].width
        widget.cursor = len(line), row
        assert widget.cursor_offset() == width

        end = widget.cursor_index()
        widget.select_text(end - len(line), end)
        widget._update_graphics()
        rect = widget.canvas.get_group('selection')[-1]
        assert rect.size[0] == width

        x, y = widget.cursor_pos
        assert widget.get_cursor_from_xy(
            x, y - widget.line_height / 2) == (len(line), row)


@pytest.mark.parametrize('text', [
    '# import class while return for import class while return False None',
    'x = "import class while return for import class while return False None"',
    'import class while return for import class while return False None True',
    # these aren't markup
    'x = "[b]import[/b] &amp; &bl;while&br; return" # &amp; [class]',
])
def test_offsets_in_wrapped_lines(kivy_init, text):
    widget = create_code_input(text=text, size=(400, 300), **PROPORTIONAL_FONT)
    assert len(widget._lines) > 1
    assert_offsets_match_rows(widget)


@pytest.mark.parametrize('name, value', [
    ('style_name', 'monokai'), ('style', get_style('monokai'))])
def test_offsets_change_with_style(kivy_init, name, value):
    from kivy.clock import Clock

    widget = create_code_input(
        text='import class while return for None True False',
        size=(1400, 300), **PROPORTIONAL_FONT)
    assert_offsets_match_rows(widget)
    old_width = widget._lines_labels[0].width

    setattr(widget, name, value)
    Clock.tick()

    assert widget._lines_labels[0].width != old_width
    assert_offsets_match_rows(widget)


# The names are bold here, but not when they are highlighted on their own
LONG_IMPORT = 'import ' + ', '.join((
    'os sys json random string socket logging datetime itertools functools '
    'collections threading subprocess').split() * 5)


def assert_labels_fit(widget, labels):
    space = widget.width - widget.padding[0] - widget.padding[2]
    assert len(labels) > 1
    assert max(label.width for label in labels) <= space


@pytest.mark.parametrize('width', range(200, 1601, 100))
def test_wrapped_rows_fit(kivy_init, width):
    widget = create_code_input(
        text=LONG_IMPORT, hint_text=LONG_IMPORT, size=(width, 300),
        **PROPORTIONAL_FONT)
    assert_labels_fit(widget, widget._lines_labels)
    assert_labels_fit(widget, widget._hint_text_labels)


def test_wrapped_rows_fit_after_edit(kivy_init):
    kwargs = dict(size=(400, 300), **PROPORTIONAL_FONT)
    widget = create_code_input(text='#' + LONG_IMPORT, **kwargs)

    # the names in the rows below become bold
    widget.cursor = 1, 0
    widget.do_backspace()

    assert widget.text == LONG_IMPORT
    assert_labels_fit(widget, widget._lines_labels)
    new_widget = create_code_input(text=LONG_IMPORT, **kwargs)
    assert widget._lines == new_widget._lines
    assert widget._lines_labels == new_widget._lines_labels


def test_wrap_row_that_becomes_bold(kivy_init):
    text = 'import class while return for import class while return for'
    kwargs = dict(padding=0, **PROPORTIONAL_FONT)
    widget = create_code_input(text='#' + text, size=(2000, 300), **kwargs)
    width = widget._lines_labels[0].width
    widget = create_code_input(text='#' + text, size=(width, 300), **kwargs)
    assert len(widget._lines) == 1

    widget.cursor = 1, 0
    widget.do_backspace()

    assert widget.text == text
    assert_labels_fit(widget, widget._lines_labels)


def test_click_highlights_line_once(kivy_init):
    from kivy.cache import Cache
    from pygments.lexers import PythonLexer

    texts = []

    class Lexer(PythonLexer):

        def get_tokens(self, text, *args, **kwargs):
            texts.append(text)
            return super().get_tokens(text, *args, **kwargs)

    widget = create_code_input(
        text='x = 1\n' + LONG_IMPORT, lexer=Lexer(), size=(600, 300),
        **PROPORTIONAL_FONT)
    # edit another line
    widget.cursor = 0, 0
    widget.insert_text('xy')
    Cache.remove('textinput.width')
    texts.clear()

    row = 2
    col = len(widget._lines[row])
    x = widget.x + widget.padding[0] + widget._lines_labels[row].width
    y = widget.top - widget.padding[1] - (row + 0.5) * widget.line_height
    assert widget.get_cursor_from_xy(x, y) == (col, row)
    assert texts == [LONG_IMPORT]


@pytest.mark.parametrize('font', [{}, PROPORTIONAL_FONT])
def test_wrap_long_word_measures_little_text(kivy_init, monkeypatch, font):
    from string import ascii_letters
    from kivy.uix.codeinput import CodeInput

    lengths = []
    get_piece_width = CodeInput._get_piece_width

    def count(self, token_type, text, options):
        lengths.append(len(text))
        return get_piece_width(self, token_type, text, options)

    monkeypatch.setattr(CodeInput, '_get_piece_width', count)
    text = 'x = "%s"' % (ascii_letters * 40)
    widget = create_code_input(text=text, size=(730, 300), **font)

    assert_labels_fit(widget, widget._lines_labels)
    assert ''.join(widget._lines) == text
    # without measuring the text again for each character
    assert sum(lengths) < 60 * len(text)
