"""
Contract tests for the core labels
==================================

What a text provider has to do for :class:`~kivy.uix.label.Label`, whatever
library it uses. See :mod:`kivy.tests.text_common` for how to run these tests
with another provider.

A test that fails because of a bug in a provider calls ``known_bug``.
"""

import pytest

from kivy.tests.common import requires_graphics
from kivy.tests.text_common import (
    PROVIDERS, assert_close, columns, create_label, font_path, image,
    ink_amount, ink_box, known_bug, line_height, load_corpus, shifted)

CORPUS = load_corpus()

# Bugs in the code that the current providers share
OLD_PROVIDERS = ('sdl3', 'pil')

PADDING = [3, 5, 17, 11]  # left, top, right, bottom

RED = (1, 0, 0, 1)


@pytest.fixture(params=PROVIDERS)
def provider(request, kivy_init):
    return request.param


@pytest.fixture(params=[False, True], ids=['plain', 'markup'])
def markup(request):
    return request.param


@pytest.fixture
def make(provider):
    """Create a label that is refreshed, but not painted."""
    def make(text, markup=False, **options):
        return create_label(provider, text, markup, **options)
    return make


class TestSize:

    def test_size_of_one_line(self, make, markup):
        label = make('Hello world', markup)
        assert label.texture.size == label.size
        assert label.content_size == label.size
        assert_close(label.size, label.get_extents('Hello world'))

    def test_width_is_the_width_of_the_longest_line(self, make, markup):
        label = make('a\nlonger line\nbb', markup)
        assert_close(
            label.size[:1], label.get_extents('longer line')[:1])

    @pytest.mark.parametrize('text, lines', [
        ('a', 1), ('a\nb', 2), ('a\nb\nc\nd\ne', 5),
        # empty lines
        ('a\n\nb', 3), ('\na', 2), ('a\n', 2), ('\n', 2),
    ])
    def test_height_is_the_height_of_all_lines(
            self, provider, make, markup, text, lines):
        height = make(text, markup).size[1]
        assert_close([height], [lines * line_height(provider)], lines)

    def test_size_follows_the_font_size(self, make, markup):
        small = make('Hello', markup, font_size=20)
        large = make('Hello', markup, font_size=40)
        assert_close(
            large.size, [2 * value for value in small.size], tolerance=4)

    @pytest.mark.parametrize('padding', [None, PADDING])
    def test_empty_text(self, request, provider, make, markup, padding):
        label = make('', markup, padding=padding or [0, 0, 0, 0])
        assert label.texture.size == (1, 1)
        if padding:
            known_bug(request, provider, OLD_PROVIDERS,
                      'the padding is subtracted from the 1x1 texture')
        assert min(label.content_size) >= 0

    @pytest.mark.parametrize('padding, expected', [
        (4, [4, 4, 4, 4]),
        ([4], [4, 4, 4, 4]),
        ([3, 5], [3, 5, 3, 5]),
        (PADDING, PADDING),
    ])
    def test_padding_is_added_to_the_content(
            self, make, markup, padding, expected):
        content = make('Hello\nworld', markup).size
        label = make('Hello\nworld', markup, padding=padding)
        left, top, right, bottom = expected
        assert label.content_size == content
        assert label.texture.size == (
            content[0] + left + right, content[1] + top + bottom)

    def test_padding_with_three_values(self, make, markup):
        with pytest.raises(ValueError, match='padding'):
            make('Hello', markup, padding=[1, 2, 3])

    @pytest.mark.parametrize('text_size', [(300, 200), (20, 10)],
                             ids=['larger', 'smaller'])
    @pytest.mark.parametrize('padding', [[0, 0, 0, 0], PADDING],
                             ids=['no padding', 'padding'])
    def test_text_size_is_the_size_of_the_texture(
            self, make, markup, text_size, padding):
        label = make('Hello world', markup, text_size=text_size,
                     padding=padding)
        assert label.texture.size == text_size
        assert label.content_size == (
            text_size[0] - padding[0] - padding[2],
            text_size[1] - padding[1] - padding[3])

    def test_text_size_with_only_a_width_or_a_height(self, make, markup):
        width, height = make('Hello', markup).size
        assert make('Hello', markup, text_size=(300, None)).size == (
            300, height)
        assert make('Hello', markup, text_size=(None, 200)).size == (
            width, 200)

    @pytest.mark.parametrize('factor', [0.5, 1.5, 2])
    def test_line_height(self, provider, make, markup, factor):
        # the distance between two lines, whatever is above the first line and
        # below the last line
        heights = [make('\n'.join('a' * count), markup,
                        line_height=factor).size[1] for count in (3, 7)]
        assert_close([heights[1] - heights[0]],
                     [4 * factor * line_height(provider)], tolerance=4)

    def test_text_size_does_not_change_the_height(
            self, request, provider, make, markup):
        known_bug(request, provider, OLD_PROVIDERS,
                  'line_height is added below the last line, but only with a '
                  'text_size')
        options = {'text': 'a\nb', 'markup': markup, 'line_height': 2}
        assert_close([make(**options, text_size=(300, None)).size[1]],
                     [make(**options).size[1]])


class TestExtents:

    def test_empty_text_has_a_height_but_no_width(self, provider, make):
        width, height = make('m').get_extents('')
        assert width == 0
        assert_close([height], [line_height(provider)])

    def test_height_does_not_depend_on_the_text(self, make):
        label = make('m')
        heights = {label.get_extents(text)[1]
                   for text in ('a', 'g', 'H', 'Hg', '.', ' ')}
        assert len(heights) == 1

    def test_width_grows_with_the_text(self, make):
        label = make('m', font_name=font_path('Roboto-Regular.ttf'))
        text = 'The quick brown fox'
        widths = [label.get_extents(text[:end])[0]
                  for end in range(len(text) + 1)]
        assert widths == sorted(set(widths))

    def test_spaces_have_a_width(self, make):
        label = make('m')
        assert_close(label.get_extents('a   b'), label.get_extents('axxxb'))
        assert_close(label.get_extents('  a  '), label.get_extents('xxaxx'))

    def test_cached_extents(self, make):
        label = make('m')
        for text in ('', 'Hello', 'Hello world'):
            assert label.get_cached_extents()(text) == label.get_extents(text)

    def test_measuring_does_not_change_the_label(self, make, markup):
        label = make('Hello', markup)
        size = label.size
        label.get_extents('something much longer')
        assert label.size == size

    def test_font_files_of_a_family(self, provider, make):
        from kivy.core.text import LabelBase

        LabelBase.register('TextContract', *(
            font_path(f'Roboto-{style}.ttf')
            for style in ('Regular', 'Italic', 'Bold', 'BoldItalic')))
        try:
            for style in ({'bold': True}, {'italic': True},
                          {'bold': True, 'italic': True}):
                name = ''.join(key.title() for key in style)
                alias = make('Hello world', font_name='TextContract', **style)
                font = make('Hello world',
                            font_name=font_path(f'Roboto-{name}.ttf'))
                assert alias.size == font.size
        finally:
            del LabelBase._fonts['TextContract']


class TestWrap:
    """text_size with only a width"""

    # the widths are given as a number of characters of a monospace font
    LINES = [
        ('aaaa bbbb cccc', 14, 'aaaa bbbb cccc'),
        ('aaaa bbbb cccc', 13, 'aaaa bbbb\ncccc'),
        ('aaaa bbbb cccc', 9, 'aaaa bbbb\ncccc'),
        ('aaaa bbbb cccc', 8, 'aaaa\nbbbb\ncccc'),
        ('aaaa\nbbbb cccc dd', 9, 'aaaa\nbbbb cccc\ndd'),
        ('aaaa\n\nbbbb cccc', 5, 'aaaa\n\nbbbb\ncccc'),
        # longer than a line
        ('aaaaaaaaaa', 4, 'aaaa\naaaa\naa'),
        ('bb aaaaaaaaaa', 4, 'bb\naaaa\naaaa\naa'),
    ]

    @pytest.mark.parametrize('text, count, expected', LINES)
    def test_line_count(
            self, provider, make, markup, text, count, expected):
        label = make(text, markup, text_size=(columns(provider, count), None))
        assert_close(label.size[1:], make(expected, markup).size[1:])

    @requires_graphics
    @pytest.mark.parametrize('text, count, expected', LINES)
    @pytest.mark.parametrize('halign', ['left', 'center', 'right'])
    def test_same_image_as_with_newlines(
            self, provider, make, markup, text, count, expected, halign):
        options = {'text_size': (columns(provider, count), None),
                   'halign': halign}
        assert image(make(text, markup, **options)) == image(
            make(expected, markup, **options))

    def test_padding_makes_the_lines_shorter(self, provider, make, markup):
        width = columns(provider, 9)
        text = 'aaaa bbbb'
        one = make(text, markup, text_size=(width, None))
        two = make(text, markup, text_size=(width, None),
                   padding=[width // 4, 0, width // 4, 0])
        assert_close([two.size[1]], [2 * one.size[1]])


@requires_graphics
class TestAlign:

    TEXT_SIZE = 200, 100

    def offset(self, label, halign, valign, padding=PADDING):
        """Where the text should start in a texture of TEXT_SIZE."""
        left, top, right, bottom = padding
        free_x = self.TEXT_SIZE[0] - label.size[0] - left - right
        free_y = self.TEXT_SIZE[1] - label.size[1] - top - bottom
        return (
            left + {'left': 0, 'center': free_x / 2, 'right': free_x}[halign],
            top + {'top': 0, 'middle': free_y / 2, 'center': free_y / 2,
                   'bottom': free_y}[valign])

    def test_padding(self, make, markup):
        assert_close(
            ink_box(make('Hello', markup, padding=PADDING)),
            shifted(ink_box(make('Hello', markup)), PADDING[0], PADDING[1]))

    @pytest.mark.parametrize('halign', ['left', 'center', 'right'])
    @pytest.mark.parametrize('valign', ['top', 'middle', 'center', 'bottom'])
    @pytest.mark.parametrize('padding', [[0, 0, 0, 0], PADDING],
                             ids=['no padding', 'padding'])
    def test_position(self, make, markup, halign, valign, padding):
        text = make('Hello', markup)
        label = make('Hello', markup, text_size=self.TEXT_SIZE,
                     halign=halign, valign=valign, padding=padding)
        assert_close(
            ink_box(label),
            shifted(ink_box(text),
                    *self.offset(text, halign, valign, padding)))

    def test_auto_aligns_latin_text_left(self, make, markup):
        labels = [make('Hello', markup, text_size=self.TEXT_SIZE,
                       halign=halign, padding=PADDING)
                  for halign in ('auto', 'left')]
        assert image(labels[0]) == image(labels[1])

    @pytest.mark.parametrize('halign, side', [
        ('left', 0), ('center', 0.5), ('right', 1)])
    def test_every_line_is_aligned(self, make, markup, halign, side):
        # The longer line decides about the width of the label. Compare the
        # short line with a label that contains only this line.
        label = make('Hello world\nab', markup, halign=halign)
        short = make('\nab', markup)
        free = label.size[0] - short.size[0]
        expected = shifted(ink_box(short), free * side, 0)
        only_short = make(
            'Hello world\n[color=00ff00]ab[/color]', True, halign=halign,
            color=RED)
        assert_close(ink_box(only_short, channel=1), expected)
        assert_close([ink_box(label)[3]], [expected[3]])

    def test_justify(self, provider, make, markup):
        text = 'aa bb cc dddddd ee'
        width = columns(provider, 11) + PADDING[0] + PADDING[2]
        options = {'text_size': (width, None), 'padding': PADDING}
        label = make(text, markup, halign='justify', **options)
        left = make(text, markup, halign='left', **options)
        assert label.size == left.size

        # the first line now ends where a line that is aligned right ends
        right = make('aa bb cc', markup, halign='right', **options)
        assert_close(ink_box(label)[::2],
                     (ink_box(left)[0], ink_box(right)[2]))
        assert ink_box(left)[2] < ink_box(label)[2] - 5

    def test_justify_leaves_the_last_line(self, provider, make, markup):
        options = {'text_size': (columns(provider, 20), None)}
        text = 'aa bb\ncc dd'
        assert image(make(text, markup, halign='justify', **options)) == (
            image(make(text, markup, halign='left', **options)))


class TestClip:
    """text_size with a height, and max_lines"""

    TEXT = 'aaaa\nbbbb\ncccc\ndddd'

    def text_size(self, provider, lines):
        return columns(provider, 10), int(line_height(provider) * lines)

    @requires_graphics
    @pytest.mark.parametrize('valign, expected', [
        ('top', 'aaaa\nbbbb'),
        ('middle', 'bbbb\ncccc'),
        ('bottom', 'cccc\ndddd'),
    ])
    @pytest.mark.parametrize('lines', [2, 2.5])
    @pytest.mark.parametrize('separator', ['\n', ' '],
                             ids=['newlines', 'wrapped'])
    def test_lines_that_do_not_fit(
            self, request, provider, make, markup, valign, expected, lines,
            separator):
        if (valign, lines, separator, markup) == ('middle', 2.5, ' ', False):
            known_bug(request, provider, OLD_PROVIDERS,
                      'lines that only fit in part are drawn if the text has '
                      'no newline')
        height = self.text_size(provider, lines)[1]
        options = {'text_size': (columns(provider, 5), height),
                   'valign': valign}
        label = make(self.TEXT.replace('\n', separator), markup, **options)
        assert image(label) == image(make(expected, markup, **options))

    @requires_graphics
    @pytest.mark.parametrize('valign', ['top', 'bottom'])
    def test_padding_is_not_available_for_lines(
            self, provider, make, markup, valign):
        width, height = self.text_size(provider, 3)
        padding = [0, height // 6, 0, height // 6]
        label = make(self.TEXT, markup, text_size=(width, height),
                     valign=valign, padding=padding)
        expected = {'top': 'aaaa\nbbbb', 'bottom': 'cccc\ndddd'}[valign]
        assert image(label) == image(make(
            expected, markup, text_size=(width, height), valign=valign,
            padding=padding))

    @requires_graphics
    def test_one_line_is_always_drawn(self, provider, make, markup):
        text_size = self.text_size(provider, 0.75)
        label = make(self.TEXT, markup, text_size=text_size, valign='top')
        assert label.texture.size == text_size
        assert image(label) == image(
            make('aaaa', markup, text_size=text_size, valign='top'))

    @pytest.mark.parametrize('max_lines, lines', [
        (0, 4), (1, 1), (3, 3), (4, 4), (9, 4)])
    @pytest.mark.parametrize('separator', ['\n', ' '],
                             ids=['newlines', 'wrapped'])
    @pytest.mark.parametrize('valign', ['top', 'middle', 'bottom'])
    def test_max_lines(self, provider, make, markup, max_lines, lines,
                       separator, valign):
        label = make(self.TEXT.replace('\n', separator), markup,
                     max_lines=max_lines, valign=valign,
                     text_size=(columns(provider, 5), None))
        assert_close([label.size[1]], [lines * line_height(provider)], lines)

    @requires_graphics
    def test_max_lines_keeps_the_first_lines(self, provider, make, markup):
        options = {'text_size': (columns(provider, 5), None), 'valign': 'top'}
        assert image(make(self.TEXT, markup, max_lines=2, **options)) == image(
            make('aaaa\nbbbb', markup, **options))

    @requires_graphics
    @pytest.mark.parametrize('valign', ['middle', 'bottom'])
    def test_max_lines_keeps_the_same_lines_with_markup(
            self, request, provider, make, valign):
        known_bug(request, provider, OLD_PROVIDERS,
                  'keeps the last lines, but the first lines with markup')
        options = {'text_size': (columns(provider, 5), None),
                   'valign': valign, 'max_lines': 2}
        assert image(make(self.TEXT, True, **options)) == image(
            make(self.TEXT, False, **options))


class TestShorten:

    TEXT = 'aaaa bbbb cccc dddd'

    def shorten(self, provider, make, text, markup, count, **options):
        # shorten() leaves two pixels free
        return make(text, markup, shorten=True,
                    text_size=(columns(provider, count) + 2, None), **options)

    def check(self, provider, make, markup, count, expected, **options):
        label = self.shorten(
            provider, make, self.TEXT, markup, count, **options)
        assert label.is_shortened == (expected != self.TEXT)
        assert_close([label.size[1]], [line_height(provider)])
        return label, make(
            expected, markup, text_size=(columns(provider, count) + 2, None))

    @requires_graphics
    @pytest.mark.parametrize('shorten_from, count, expected', [
        ('left', 19, TEXT),
        ('left', 18, '... bbbb cccc dddd'),
        ('left', 7, '...dddd'),
        ('center', 19, TEXT),
        ('center', 18, 'aaaa bbb...cc dddd'),
        ('center', 7, 'aa...dd'),
        ('right', 19, TEXT),
        ('right', 18, 'aaaa bbbb cccc ...'),
        ('right', 7, 'aaaa...'),
    ])
    def test_shorten_from(
            self, provider, make, markup, shorten_from, count, expected):
        label, expected = self.check(
            provider, make, markup, count, expected,
            shorten_from=shorten_from, split_str='')
        assert image(label) == image(expected)

    @requires_graphics
    @pytest.mark.parametrize('shorten_from, count, expected', [
        ('left', 18, 'aaaa...cccc dddd'),
        ('center', 18, 'aaaa bbbb...dddd'),
        ('right', 18, 'aaaa bbbb...dddd'),
        ('center', 12, 'aaaa...dddd'),
        # not even two words fit
        ('left', 9, '...c dddd'),
        ('center', 9, 'aaa...ddd'),
        ('right', 9, 'aaaa b...'),
    ])
    def test_split_str(
            self, provider, make, markup, shorten_from, count, expected):
        label, expected = self.check(
            provider, make, markup, count, expected,
            shorten_from=shorten_from, split_str=' ')
        assert image(label) == image(expected)

    @requires_graphics
    @pytest.mark.parametrize('count', [1, 2, 3])
    def test_only_the_ellipsis_fits(self, provider, make, markup, count):
        label, expected = self.check(
            provider, make, markup, count, '.' * count)
        assert image(label) == image(expected)

    @requires_graphics
    def test_newlines_become_spaces(self, provider, make, markup):
        label = self.shorten(provider, make, 'aa\nbb', markup, 10)
        expected = make('aa bb', markup, text_size=label.text_size)
        assert not label.is_shortened
        assert image(label) == image(expected)

    def test_needs_a_width(self, make, markup):
        label = make(self.TEXT, markup, shorten=True)
        assert not label.is_shortened
        assert label.size == make(self.TEXT, markup).size

    def test_is_shortened_is_updated(self, provider, make, markup):
        label = self.shorten(provider, make, self.TEXT, markup, 9)
        assert label.is_shortened
        label.text = 'aa'
        label.refresh()
        assert not label.is_shortened
        label.text = self.TEXT
        label.refresh()
        assert label.is_shortened
        label.text_size = columns(provider, 30), None
        label.refresh()
        assert not label.is_shortened

    def test_text_is_wrapped_without_shorten(self, provider, make, markup):
        label = make(self.TEXT, markup,
                     text_size=(columns(provider, 9), None))
        assert not label.is_shortened
        assert_close(label.size[1:], [2 * line_height(provider)])


class TestStrip:

    def test_spaces_are_kept(self, make, markup):
        assert_close(make('  aa  ', markup).size, make('xxaaxx').size)

    @requires_graphics
    @pytest.mark.parametrize('text, expected', [
        ('  aa  ', 'aa'),
        ('  aa  \n  bb  cc  ', 'aa\nbb  cc'),
        ('\n aa \n', 'aa'),
    ])
    @pytest.mark.parametrize('halign', ['left', 'center', 'right'])
    def test_strip(self, request, provider, make, markup, text, expected,
                   halign):
        if markup:
            known_bug(request, provider, OLD_PROVIDERS,
                      'the label is as wide as with the spaces at the end of '
                      'its last line, and an empty first or last line is kept')
        assert image(make(text, markup, strip=True, halign=halign)) == image(
            make(expected, markup, halign=halign))

    @requires_graphics
    @pytest.mark.parametrize('halign', ['left', 'center', 'right'])
    def test_strip_with_a_width(self, provider, make, markup, halign):
        options = {'text_size': (columns(provider, 8), None),
                   'halign': halign}
        text = '  aa  \n  bbbb  cccc  '
        assert image(make(text, markup, strip=True, **options)) == image(
            make('aa\nbbbb\ncccc', markup, **options))

    @requires_graphics
    def test_strip_reflow(self, provider, make, markup):
        # only the spaces where the line is wrapped are removed
        options = {'text_size': (columns(provider, 7), None)}
        assert image(make('  aaaa   bbbb', markup, **options)) == image(
            make('  aaaa\nbbbb', markup, **options))


@requires_graphics
class TestTextBbox:
    """limit_render_to_text_bbox"""

    def make(self, make, text, markup=False, limit=True, **options):
        return make(text, markup, font_size=40,
                    limit_render_to_text_bbox=limit, **options)

    def check(self, make, text, markup):
        """A line has the height of its text, and nothing is cut off."""
        label = self.make(make, text, markup)
        lines = [self.make(make, line, limit=False) for line in text.split()]
        boxes = [ink_box(line) for line in lines]
        assert_close([label.size[1]], [sum(box[3] - box[1] for box in boxes)],
                     tolerance=2 * len(lines))
        assert_close(ink_box(label)[1::2], [0, label.size[1]], tolerance=2)
        # text can move by a part of a pixel, which changes its edges a bit
        assert ink_amount(label) == pytest.approx(
            sum(map(ink_amount, lines)), rel=0.03)

    @pytest.mark.parametrize('text', ['aaa', 'ggg', 'HHH', 'Hg', '...'])
    def test_one_line(self, request, provider, make, markup, text):
        if markup:
            known_bug(request, provider, ['sdl3'],
                      'the text is moved by the wrong distance, because '
                      'another text was measured last')
        self.check(make, text, markup)

    def test_width_does_not_change(self, make, markup):
        assert_close(self.make(make, 'Hello', markup).size[:1],
                     self.make(make, 'Hello', markup, limit=False).size[:1])

    @pytest.mark.parametrize('text', ['HHH\nggg', 'ggg\nHHH'])
    def test_more_than_one_line(self, request, provider, make, markup, text):
        known_bug(request, provider, ['sdl3'],
                  'the text is moved by the wrong distance, because another '
                  'text was measured last')
        self.check(make, text, markup)


class TestMarkup:

    def painted(self, make, text, **options):
        """Refs and anchors are only available after the label is painted."""
        label = make(text, True, **options)
        label.texture.bind()
        return label

    @requires_graphics
    @pytest.mark.parametrize('text', [
        '[ref=x][color=00ff00]Hello[/color][/ref]',
        'one [ref=x][color=00ff00]Hello[/color][/ref] two',
        'one\ntwo [ref=x][color=00ff00]Hello[/color][/ref]\nthree',
    ])
    @pytest.mark.parametrize('options', [
        {},
        {'padding': PADDING},
        {'text_size': (300, 200), 'halign': 'left', 'valign': 'top'},
        {'text_size': (300, 200), 'halign': 'center', 'valign': 'middle',
         'padding': PADDING},
        {'text_size': (300, 200), 'halign': 'right', 'valign': 'bottom',
         'padding': PADDING},
    ], ids=['natural size', 'padding', 'top left', 'center', 'bottom right'])
    def test_ref_box_is_around_its_text(self, make, text, options):
        label = self.painted(make, text, color=RED, **options)
        assert list(label.refs) == ['x']
        box, = label.refs['x']
        # the size of the box is the size of the text, the green word is in it
        assert_close([box[2] - box[0], box[3] - box[1]],
                     label.get_extents('Hello'))
        ink = ink_box(label, channel=1)
        word = make('Hello')
        assert_close(ink, shifted(ink_box(word), box[0], box[1]))

    def test_ref_with_more_than_one_line(self, provider, make):
        label = self.painted(
            make, 'aa [ref=x]bb cccc dddd[/ref] ee',
            text_size=(columns(provider, 6), None))
        height = line_height(provider)
        char = label.get_extents('m')[0]
        boxes = sorted(label.refs['x'], key=lambda box: box[1])
        assert len(boxes) == 3
        assert_close(boxes[0], (3 * char, 0, 5 * char, height), 2)
        assert_close(boxes[1], (0, height, 4 * char, 2 * height), 2)
        assert_close(boxes[2], (0, 2 * height, 4 * char, 3 * height), 2)

    def test_ref_of_more_than_one_text(self, make):
        label = self.painted(
            make, '[ref=x]aa[/ref] [ref=y]bb[/ref] [ref=x]cc[/ref]')
        char, height = label.get_extents('m')
        assert set(label.refs) == {'x', 'y'}
        assert [len(label.refs[name]) for name in 'xy'] == [2, 1]
        assert_close(label.refs['x'][0], (0, 0, 2 * char, height), 2)
        assert_close(label.refs['y'][0], (3 * char, 0, 5 * char, height), 2)
        assert_close(label.refs['x'][1], (6 * char, 0, 8 * char, height), 2)

    @requires_graphics
    def test_ref_in_justified_text(self, provider, make):
        label = self.painted(
            make, 'aa bb [ref=x][color=00ff00]cc[/color][/ref] dddddd ee',
            halign='justify', text_size=(columns(provider, 10), None),
            color=RED)
        box, = label.refs['x']
        ink = ink_box(label, channel=1)
        assert_close(ink, shifted(ink_box(make('cc')), box[2] -
                                  label.get_extents('cc')[0], box[1]), 2)
        assert box[0] <= ink[0]

    def test_ref_that_is_clipped(self, provider, make):
        label = self.painted(
            make, 'aa\n[ref=x]bb[/ref]\n[ref=y]cc[/ref]', valign='top',
            text_size=(100, 2 * line_height(provider)))
        assert list(label.refs) == ['x']

    def test_ref_in_shortened_text(self, provider, make):
        label = self.painted(
            make, '[ref=x]aaaa[/ref] bbbb [ref=y]cccc[/ref]', shorten=True,
            split_str=' ', shorten_from='right',
            text_size=(columns(provider, 12) + 2, None))
        assert label.is_shortened
        char, height = label.get_extents('m')
        assert_close(label.refs['x'][0], (0, 0, 4 * char, height), 2)
        assert_close(label.refs['y'][0], (7 * char, 0, 11 * char, height), 2)

    @pytest.mark.parametrize('text, column, line', [
        ('[anchor=x]aa bb', 0, 0),
        ('aa [anchor=x]bb', 3, 0),
        ('aa [anchor=x][b]bb[/b]', 3, 0),
        ('aa\nbb [anchor=x]cc\ndd', 3, 1),
        ('aa\n[anchor=x]bb', 0, 1),
        # only the first one counts
        ('aa [anchor=x]bb [anchor=x]cc', 3, 0),
    ])
    @pytest.mark.parametrize('padding', [[0, 0, 0, 0], PADDING],
                             ids=['no padding', 'padding'])
    def test_anchor(self, make, text, column, line, padding):
        label = self.painted(make, text, padding=padding)
        char, height = label.get_extents('m')
        assert list(label.anchors) == ['x']
        assert_close(
            label.anchors['x'],
            (padding[0] + column * char, padding[1] + line * height), 2)

    @pytest.mark.parametrize('text, names', [
        ('aa [anchor=x]', ['x']),
        ('[anchor=x][anchor=y]aa', ['x', 'y']),
    ], ids=['end of the text', 'two anchors at the same place'])
    def test_anchor_without_text(self, request, provider, make, text, names):
        known_bug(request, provider, OLD_PROVIDERS,
                  'an anchor is lost if no text follows it')
        assert sorted(self.painted(make, text).anchors) == names

    def test_refresh_replaces_refs_and_anchors(self, make):
        label = self.painted(make, '[ref=x]aa[/ref] [anchor=y]bb')
        label.text = '[ref=z]aa[/ref] bb'
        label.refresh()
        label.texture.bind()
        assert list(label.refs) == ['z']
        assert not label.anchors

    @requires_graphics
    def test_tags_that_do_nothing_do_not_change_the_image(self, make):
        text = 'one two\nthree'
        assert image(make(f'[ref=x]{text}[/ref]', True)) == image(
            make(text, True))
        assert image(make(text, True)) == image(make(text))

    def test_escaped_characters(self, make):
        label = make('&bl;b&br; &amp;', True)
        assert_close(label.size, make('[b] &').size)


class TestPaint:

    @pytest.fixture
    def make_counted(self, make):
        """Create a label, and count how often its text is painted."""
        def make_counted(text, markup=False, **options):
            label = make(text, markup, **options)
            painted = []
            render = label.render

            def count(real=False):
                if real:
                    painted.append(label.text)
                return render(real)

            label.render = count
            return label, painted
        return make_counted

    def test_text_is_painted_when_the_texture_is_used(
            self, make_counted, markup):
        label, painted = make_counted('Hello', markup)
        label.texture.bind()
        label.texture.bind()
        assert painted == ['Hello']

        # refresh() only measures the text
        label.text = 'world'
        label.refresh()
        label.refresh()
        assert painted == ['Hello']
        label.texture.bind()
        label.texture.bind()
        assert painted == ['Hello', 'world']

    def test_text_is_not_painted_if_the_texture_is_not_used(
            self, make_counted, markup):
        label, painted = make_counted('Hello', markup)
        for text in ('Hello world', 'a', 'a\nb'):
            label.text = text
            label.refresh()
        assert painted == []
        label.texture.bind()
        assert painted == ['a\nb']

    def test_text_needs_a_refresh(self, make, markup):
        label = make('Hello', markup)
        texture, size = label.texture, label.size
        label.text = 'Hello world'
        assert (label.texture, label.size) == (texture, size)
        label.refresh()
        assert label.size[0] > size[0]

    def test_texture_is_reused_if_the_size_is_the_same(self, make, markup):
        label = make('aa', markup)
        texture = label.texture
        label.text = 'bb'
        label.refresh()
        assert label.texture is texture
        label.text = 'bbb'
        label.refresh()
        assert label.texture is not texture

    @requires_graphics
    def test_reused_texture_shows_the_new_text(self, make, markup):
        label = make('aa', markup)
        old = image(label)
        label.text = 'bb'
        label.refresh()
        assert image(label) != old
        assert image(label) == image(make('bb', markup))

    @requires_graphics
    @pytest.mark.parametrize('was_painted', [True, False])
    def test_text_is_painted_again_after_a_reload(
            self, make_counted, make, markup, was_painted):
        from kivy.graphics.context import get_context
        from kivy.utils import platform

        if platform == 'macosx':
            pytest.skip('get_context().reload() fails on macOS CI')

        text = 'Hello world'
        label, painted = make_counted(text, markup)
        if was_painted:
            label.texture.bind()
        del painted[:]
        size = label.texture.size

        get_context().reload()
        label.texture.bind()
        assert painted
        assert label.texture.size == size
        assert image(label) == image(make(text, markup))

    @requires_graphics
    def test_refs_after_a_reload(self, make):
        from kivy.graphics.context import get_context
        from kivy.utils import platform

        if platform == 'macosx':
            pytest.skip('get_context().reload() fails on macOS CI')

        label = make('aa [ref=x]bb[/ref] [anchor=y]cc', True)
        label.texture.bind()
        refs, anchors = dict(label.refs), dict(label.anchors)
        assert refs and anchors
        get_context().reload()
        label.texture.bind()
        assert (label.refs, label.anchors) == (refs, anchors)


class TestLabelWidget:
    """The properties of the Label widget that come from the core label"""

    def test_texture_size(self, provider, make, markup):
        from kivy.uix.label import Label

        options = {'font_size': 20, 'padding': PADDING}
        core = make('Hello\nworld', markup, **options,
                    font_name=font_path('DejaVuSans.ttf'))
        label = Label(
            text='Hello\nworld', markup=markup, text_provider=provider,
            font_name=font_path('DejaVuSans.ttf'), **options)
        label.texture_update()
        assert label.texture_size == list(core.texture.size)
        assert label.texture.size == core.texture.size

    def test_is_shortened(self, provider, markup):
        from kivy.uix.label import Label

        label = Label(
            text='Hello world', markup=markup, text_provider=provider,
            shorten=True, text_size=(50, None))
        label.texture_update()
        assert label.is_shortened
        label.text_size = 1000, None
        label.texture_update()
        assert not label.is_shortened

    def test_max_lines(self, provider, markup):
        from kivy.uix.label import Label

        label = Label(text='a\nb\nc', markup=markup, text_provider=provider)
        label.texture_update()
        height = label.texture_size[1]
        label.max_lines = 1
        label.texture_update()
        assert_close(label.texture_size[1:], [height / 3])


@pytest.mark.parametrize('case', CORPUS['texts'], ids=lambda case: case['id'])
class TestCorpus:
    """What has to be true for every text in the corpus"""

    def options(self, case, font_size):
        return {'font_name': font_path(case['font']), 'font_size': font_size,
                'markup': case.get('markup', False)}

    def test_size(self, make, case):
        lines = case['text'].count('\n') + 1
        for font_size in CORPUS['font_sizes']:
            options = self.options(case, font_size)
            label = make(case['text'], **options)
            assert label.size[0] > 1
            if not options['markup']:
                # marks above or below a letter can make its line higher
                height = label.get_extents('')[1]
                assert_close([label.size[1]], [lines * height],
                             lines * max(1, height * 0.1))

    def test_height_follows_the_font_size(
            self, request, provider, make, case):
        if case['id'] == 'emoji':
            known_bug(request, provider, ['sdl3'],
                      'bitmaps are not scaled to the font size')
        heights = [make(case['text'], **self.options(case, size)).size[1]
                   for size in CORPUS['font_sizes']]
        assert heights == sorted(heights)
        assert heights[0] < heights[-1]

    def test_wrapped_line_count(self, make, case):
        for font_size in CORPUS['font_sizes'][::2]:
            options = self.options(case, font_size)
            natural = make(case['text'], **options).size
            heights = [
                make(case['text'], text_size=(int(ems * font_size), None),
                     **options).size[1]
                for ems in CORPUS['wrap_ems']]
            # wider lines never lead to more lines
            assert heights == sorted(heights, reverse=True)
            # enough room for the whole text, whatever way it is measured
            wide = make(case['text'], text_size=(2 * natural[0], None),
                        **options)
            assert_close(wide.size[1:], natural[1:])
            assert heights[-1] >= wide.size[1]

    @requires_graphics
    def test_text_is_drawn(self, make, case):
        label = make(case['text'], **self.options(case, 30))
        assert ink_box(label) is not None

    @requires_graphics
    def test_text_is_painted_the_way_it_was_measured(
            self, request, provider, make, case):
        if case['id'] in ('arabic', 'hebrew', 'hindi', 'thai', 'khmer',
                          'myanmar', 'korean'):
            known_bug(request, provider, ['sdl3'],
                      'font_script_name and font_direction are not used to '
                      'measure a text before the first text is painted')
        # No other test uses this size. Providers keep fonts open, and what
        # was painted with a font before must not matter here.
        font_size = 30 + (CORPUS['texts'].index(case) + 1) / 100
        options = self.options(case, font_size)
        first = make(case['text'], **options)
        first.texture.bind()
        assert image(first) == image(make(case['text'], **options))
