'''
Code Input
==========

.. versionadded:: 1.5.0

.. image:: images/codeinput.jpg

.. note::

    This widget requires ``pygments`` package to run. Install it with ``pip``.

The :class:`CodeInput` provides a box of editable highlighted text like the one
shown in the image.

It supports all the features provided by the :class:`~kivy.uix.textinput` as
well as code highlighting for `languages supported by pygments
<http://pygments.org/docs/lexers/>`_ along with `KivyLexer` for
:mod:`kivy.lang` highlighting.

Usage example
-------------

To create a CodeInput with highlighting for `KV language`::

    from kivy.uix.codeinput import CodeInput
    from kivy.extras.highlight import KivyLexer
    codeinput = CodeInput(lexer=KivyLexer())

To create a CodeInput with highlighting for `Cython`::

    from kivy.uix.codeinput import CodeInput
    from pygments.lexers import CythonLexer
    codeinput = CodeInput(lexer=CythonLexer())

'''

__all__ = ('CodeInput', )

from bisect import bisect_right
from itertools import accumulate, groupby

from pygments import format as format_tokens
from pygments import lexers
from pygments import styles
from pygments.formatters import BBCodeFormatter

from kivy.uix.textinput import (
    TextInput, FL_IS_LINEBREAK, FL_IS_WORDBREAK)
from kivy.core.text.markup import MarkupLabel as Label
from kivy.cache import Cache
from kivy.properties import ObjectProperty, OptionProperty
from kivy.utils import get_hex_from_color, get_color_from_hex
from kivy.uix.behaviors import CodeNavigationBehavior

Cache_get = Cache.get
Cache_append = Cache.append

# TODO: color chooser for keywords/strings/...


def _cut_pieces(pieces, ends, start, end):
    # Get the pieces between two positions of a line. See
    # `CodeInput._get_pieces`.
    index = bisect_right(ends, start)
    while start < end:
        token_type, text = pieces[index]
        piece_start = ends[index] - len(text)
        text = text[start - piece_start:end - piece_start]
        yield token_type, text
        start += len(text)
        index += 1


class CodeInput(CodeNavigationBehavior, TextInput):
    '''CodeInput class, used for displaying highlighted code.
    '''

    lexer = ObjectProperty(None)
    '''This holds the selected Lexer used by pygments to highlight the code.


    :attr:`lexer` is an :class:`~kivy.properties.ObjectProperty` and
    defaults to `PythonLexer`.
    '''

    style_name = OptionProperty(
        'default', options=list(styles.get_all_styles())
    )
    '''Name of the pygments style to use for formatting.

    :attr:`style_name` is an :class:`~kivy.properties.OptionProperty`
    and defaults to ``'default'``.

    '''

    style = ObjectProperty(None)
    '''The pygments style object to use for formatting.

    When ``style_name`` is set, this will be changed to the
    corresponding style object.

    :attr:`style` is a :class:`~kivy.properties.ObjectProperty` and
    defaults to ``None``

    '''

    def __init__(self, **kwargs):
        stylename = kwargs.get('style_name', 'default')
        style = kwargs['style'] if 'style' in kwargs \
            else styles.get_style_by_name(stylename)
        self.formatter = BBCodeFormatter(style=style)
        self.lexer = lexers.PythonLexer()
        self.text_color = '#000000'
        self._label_cached = Label()
        self._lines_pieces = {}
        self.use_text_color = True

        super(CodeInput, self).__init__(**kwargs)

        self._line_options = kw = self._get_line_options()
        self._label_cached = Label(**kw)
        # use text_color as foreground color
        text_color = kwargs.get('foreground_color')
        if text_color:
            self.text_color = get_hex_from_color(text_color)
        # set foreground to white to allow text colors to show
        # use text_color as the default color in bbcodes
        self.use_text_color = False
        self.foreground_color = [1, 1, 1, .999]
        if not kwargs.get('background_color'):
            self.background_color = [.9, .92, .92, 1]

    def on_style_name(self, *args):
        self.style = styles.get_style_by_name(self.style_name)
        self.background_color = get_color_from_hex(self.style.background_color)
        self._trigger_refresh_text()

    def on_style(self, *args):
        self.formatter = BBCodeFormatter(style=self.style)
        self._trigger_refresh_text()

    def _create_lines_labels(self, lines, lines_flags, hint=False):
        # A wrapped line is shown in several rows. Highlight them together, or
        # the rows after the first one lose the start of a string or comment.
        if self.password and not hint:
            return super(CodeInput, self)._create_lines_labels(
                lines, lines_flags)
        labels = []
        start = 0
        while start < len(lines):
            end = start + 1
            while end < len(lines) and not lines_flags[end] & FL_IS_LINEBREAK:
                end += 1
            rows = lines[start:end]
            labels.extend(
                self._create_line_label(row, bbcode=bbcode)
                for row, bbcode in zip(rows, self._get_rows_bbcode(rows)))
            start = end
        return labels

    def _get_wrapped_line(self, row, lines_flags=None):
        # get the first and last + 1 rows of the line that the row is a part of
        flags = self._lines_flags if lines_flags is None else lines_flags
        start, end = row, row + 1
        while start > 0 and not flags[start] & FL_IS_LINEBREAK:
            start -= 1
        while end < len(flags) and not flags[end] & FL_IS_LINEBREAK:
            end += 1
        return start, end

    # An edit can change the highlighting, and with it the width, of all the
    # rows of a wrapped line. So all of them are highlighted and wrapped again.

    def _set_line_text(self, line_num, text):
        start, end = self._get_wrapped_line(line_num)
        rows = self._lines[start:end]
        rows[line_num - start] = text
        self._lines_labels[start:end] = self._create_lines_labels(
            rows, self._lines_flags[start:end])
        self._lines[line_num] = text

    def _is_wrap_needed(self, row, text):
        # an on_text handler can have removed the row
        if row < len(self._lines_flags):
            start, end = self._get_wrapped_line(row)
            if end - start > 1:
                return True
        return super(CodeInput, self)._is_wrap_needed(row, text)

    def _get_line_from_cursor(self, start, new_text, lines=None,
                              lines_flags=None):
        if lines is None:
            lines = self._lines
        if lines_flags is None:
            lines_flags = self._lines_flags
        # join the rows above with the changed one
        first = self._get_wrapped_line(start, lines_flags)[0]
        _, finish, new_lines, new_lines_flags, len_lines = super(
            CodeInput, self)._get_line_from_cursor(
                first, u''.join(lines[first:start]) + new_text,
                lines=lines[:first + 1] + lines[start + 1:],
                lines_flags=lines_flags[:first + 1] + lines_flags[start + 1:])
        finish += start - first
        return first, finish, new_lines, new_lines_flags, len_lines

    def _split_smart(self, text):
        # don't keep the pieces of lines that are gone
        self._lines_pieces = {}
        if (self.password or not text or not self.multiline or
                not self.do_wrap):
            return super(CodeInput, self)._split_smart(text)
        lines = []
        lines_flags = []
        for line in text.split(u'\n'):
            rows, rows_flags = self._wrap_line(line)
            if lines:
                rows_flags[0] |= FL_IS_LINEBREAK
            lines.extend(rows)
            lines_flags.extend(rows_flags)
        return lines, lines_flags

    def _wrap_line(self, line):
        # Split a line into rows in the same way as TextInput, but measure the
        # rows with the highlighting they are drawn with.
        max_width = self.width - self.padding[0] - self.padding[2]
        get_width = self._get_width_getter(line)

        # Measuring takes longer for longer text. So don't measure all of a
        # long word, and look for the place to split it near the length of the
        # row above.
        length = 64

        def fits(start, end, checked):
            # whether the text fits in a row, it's known to fit up to `checked`
            step = length + 1
            while checked < end:
                checked = min(checked + step, end)
                if get_width(start, checked) > max_width:
                    return False
                step *= 2
            return True

        def get_split(start, end):
            # get the end of the longest text that fits in a row, for a word
            # that is too long
            def is_split(split):
                return split < end and get_width(start, split) <= max_width

            split = start + length
            step = 1
            if is_split(split):
                while is_split(split + step):
                    split += step
                    step *= 2
            else:
                while split > start and not is_split(split):
                    split = max(start, split - step)
                    step *= 2
                step //= 2
            while step > 1:
                step //= 2
                if is_split(split + step):
                    split += step
            return split

        rows = []
        rows_flags = []
        start = end = flags = 0
        for word in self._tokenize(line):
            word_start = end
            end += len(word)
            if start < word_start and not fits(start, end, word_start):
                # move the word to a new row
                rows.append(line[start:word_start])
                rows_flags.append(flags)
                start = word_start
                flags = 0
            while max_width >= 1 and not fits(
                    start, end, max(start, word_start)):
                # the word is too long for a row, split it
                split = get_split(start, end)
                if split == start:
                    # can't fit the word in, give up
                    break
                rows.append(line[start:split])
                rows_flags.append(flags)
                length = split - start
                start = split
                flags = FL_IS_WORDBREAK
        rows.append(line[start:])
        rows_flags.append(flags)
        return rows, rows_flags

    def _create_line_label(self, text, hint=False, bbcode=None):
        # Create a label from a text, using line options
        ntext = bbcode
        if ntext is None:
            ntext = self._expand_tabs(text.replace(u'\n', u''))
            if self.password and not hint:  # Don't replace hint_text with *
                ntext = u'*' * len(ntext)
            ntext = self._get_bbcode(ntext)
        kw = self._get_line_options()
        # the same text can be highlighted in more than one way
        cid = u'{}\0{}\0{}'.format(text, ntext, kw)
        texture = Cache_get('textinput.label', cid)

        if texture is None:
            # FIXME right now, we can't render very long line...
            # if we move on "VBO" version as fallback, we won't need to
            # do this.
            # try to find the maximum text we can handle
            label = Label(text=ntext, **kw)
            if text.find(u'\n') > 0:
                label.text = u''
            else:
                label.text = ntext
            label.refresh()

            # ok, we found it.
            texture = label.texture
            Cache_append('textinput.label', cid, texture)
            label.text = ''
        return texture

    def _get_line_options(self):
        kw = super(CodeInput, self)._get_line_options()
        kw['markup'] = True
        kw['valign'] = 'top'
        kw['codeinput'] = repr((self.lexer, self.formatter.style))
        return kw

    def _get_text_width(self, text, tab_width, _label_cached):
        # Return the width of a text, according to the current line options.
        cid = u'{}\0{}\0{}'.format(text, self.password,
                                   self._get_line_options())
        width = Cache_get('textinput.width', cid)
        if width is not None:
            return width
        lbl = self._create_line_label(text)
        width = lbl.width
        Cache_append('textinput.width', cid, width)
        return width

    def _get_col_offset(self, row, col):
        if self.password:
            return super(CodeInput, self)._get_col_offset(row, col)
        start, get_width = self._get_row_width_getter(row)
        return get_width(start, start + col)

    def _get_col_offsets(self, row):
        if self.password:
            return super(CodeInput, self)._get_col_offsets(row)
        start, get_width = self._get_row_width_getter(row)
        return (get_width(start, start + col + 1)
                for col in range(len(self._lines[row])))

    def _get_row_width_getter(self, row):
        # Get where the row starts in its line, and the function that measures
        # the line
        first, end = self._get_wrapped_line(row)
        start = sum(len(line) for line in self._lines[first:row])
        return start, self._get_width_getter(
            u''.join(self._lines[first:end]))

    def _get_width_getter(self, line):
        # Get a function that returns the width of a part of the line, given
        # its start and end. The highlighting can change the width of the text,
        # so the part is measured with the highlighting it has in the line.
        pieces, ends = self._get_pieces(line)
        if pieces is None:
            return lambda start, end: self._get_text_width(
                line[start:end], self.tab_width, self._label_cached)

        options = str(self._get_line_options())
        extra_tab_width = self.tab_width - 1
        has_tabs = u'\t' in line
        # the pieces before the index are already in the width, so that it's
        # fast to get the widths of longer and longer parts
        last_start = index = width = 0

        def get_width(start, end):
            nonlocal last_start, index, width
            if has_tabs:
                start += line.count(u'\t', 0, start) * extra_tab_width
                end += line.count(u'\t', 0, end) * extra_tab_width
            if start != last_start or index and end < ends[index - 1]:
                last_start = start
                index = bisect_right(ends, start)
                width = 0
            while index < len(ends):
                token_type, text = pieces[index]
                piece_start = ends[index] - len(text)
                text = text[max(0, start - piece_start):end - piece_start]
                if not text:
                    break
                piece_width = self._get_piece_width(token_type, text, options)
                if end < ends[index]:
                    return width + piece_width
                width += piece_width
                index += 1
            return width

        return get_width

    def _get_piece_width(self, token_type, text, options):
        tags = self.formatter.styles[token_type][0]
        cid = (options, tags, text)
        width = Cache_get('textinput.width', cid)
        if width is None:
            label = Label(**self._get_line_options())
            label.options['bold'] = u'[b]' in tags
            label.options['italic'] = u'[i]' in tags
            label.resolve_font_name()
            width = label.get_extents(text.replace(u'\n', u''))[0]
            Cache_append('textinput.width', cid, width)
        return width

    def _expand_tabs(self, text):
        return text.replace(u'\t', u' ' * self.tab_width)

    def _get_tokens(self, ntext):
        # replace brackets with special chars that aren't highlighted
        # by pygment
        ntext = ntext.replace(u'[', u'\x01').replace(u']', u'\x02')
        for token_type, value in self.lexer.get_tokens(ntext):
            yield token_type, value.replace(
                u'\x01', u'[').replace(u'\x02', u']')

    def _get_pieces(self, line):
        # Split a line into the pieces that are drawn with a single style.
        # Returns them as (token type, text) tuples, and where each one ends.
        cid = (line, self.tab_width, self.lexer, self.formatter)
        if cid in self._lines_pieces:
            return self._lines_pieces[cid]

        styles = self.formatter.styles
        ntext = self._expand_tabs(line)
        tokens = []
        for token_type, value in self._get_tokens(ntext):
            # a token type without a style is drawn like its parent
            while token_type not in styles:
                token_type = token_type.parent
            if value:
                tokens.append((token_type, value))

        def get_style(token):
            # text without tags is always drawn as one piece
            tags = styles[token[0]][0].replace(u'[u]', '')
            return token[0] if tags else None

        text = u''.join(value for _, value in tokens)
        # lexers replace \r with \n, and can add a \n at the end
        if (len(text) < len(ntext) or
                len(text.rstrip(u'\n')) != len(ntext.rstrip(u'\r'))):
            # the lexer changed the text, so there's no telling where a row
            # ends
            result = None, None
        else:
            pieces = []
            for _, group in groupby(tokens, get_style):
                token_types, values = zip(*group)
                pieces.append((token_types[0], u''.join(values)))
            result = pieces, list(accumulate(len(text) for _, text in pieces))
        self._lines_pieces[cid] = result
        return result

    def _get_bbcode(self, ntext):
        # get bbcoded text for python
        if not ntext:
            return ''
        return self._format_tokens(self._get_tokens(ntext))

    def _get_rows_bbcode(self, rows):
        # get the bbcoded text of each row of a line
        pieces, ends = self._get_pieces(u''.join(rows))
        rows = [self._expand_tabs(row) for row in rows]
        if pieces is None:
            return [self._get_bbcode(row) for row in rows]

        rows_bbcode = []
        start = 0
        for row in rows:
            end = start + len(row)
            rows_bbcode.append(self._format_tokens(
                _cut_pieces(pieces, ends, start, end)) if row else '')
            start = end
        return rows_bbcode

    def _format_tokens(self, tokens):
        # escape the special chars of the markup, after the text was
        # highlighted because & is highlighted too
        tokens = [
            (token_type, value.replace(u'&', u'&amp;').replace(
                u'[', u'&bl;').replace(u']', u'&br;'))
            for token_type, value in tokens]
        ntext = format_tokens(tokens, self.formatter)
        ntext = ''.join((u'[color=', str(self.text_color), u']',
                         ntext, u'[/color]'))
        ntext = ntext.replace(u'\n', u'')
        # remove possible extra highlight options
        ntext = ntext.replace(u'[u]', '').replace(u'[/u]', '')
        return ntext

    # overridden to prevent cursor position off screen
    def _cursor_offset(self):
        '''Get the cursor x offset on the current line
        '''
        offset = 0
        try:
            if self.cursor_col:
                offset = self._get_text_width(
                    self._lines[self.cursor_row][:self.cursor_col])
                return offset
        except Exception:
            pass
        return offset

    def on_lexer(self, instance, value):
        self._trigger_refresh_text()

    def on_foreground_color(self, instance, text_color):
        if not self.use_text_color:
            self.use_text_color = True
            return
        self.text_color = get_hex_from_color(text_color)
        self.use_text_color = False
        self.foreground_color = (1, 1, 1, .999)
        self._trigger_refresh_text()


if __name__ == '__main__':
    from kivy.extras.highlight import KivyLexer
    from kivy.app import App

    class CodeInputTest(App):
        def build(self):
            return CodeInput(lexer=KivyLexer(),
                             font_size=12,
                             text='''
#:kivy 1.0

<YourWidget>:
    canvas:
        Color:
            rgb: .5, .5, .5
        Rectangle:
            pos: self.pos
            size: self.size''')

    CodeInputTest().run()
