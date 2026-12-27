import pytest


# all characters have the same width, which is a whole number for this size
FONT = {'font_name': 'RobotoMono-Regular', 'font_size': 20}


def layout(text, columns, height=None, **kwargs):
    """Lay out the markup text in lines of the given number of characters."""
    from kivy.core.text.markup import MarkupLabel

    label = MarkupLabel(text=text, **FONT, **kwargs)
    label.options['max_lines'] = kwargs.get('max_lines', 0)
    label.resolve_font_name()
    label.text_size = label.get_extents('m' * columns)[0], height
    label.render()
    return label


def get_lines(label):
    return [''.join(word.text for word in line.words)
            for line in label._cached_lines]


@pytest.mark.parametrize('text, columns, lines', [
    # https://github.com/kivy/kivy/issues/7323
    ('dolor sit [color=ff0000]amet[/color], consectetur [i]eli[/i]t.', 16,
     ['dolor sit amet,', 'consectetur', 'elit.']),
    ('dolor sit [color=ff0000]amet[/color], consectetur [i]eli[/i]t.', 14,
     ['dolor sit', 'amet,', 'consectetur', 'elit.']),
    # https://github.com/kivy/kivy/issues/7496
    ('[u]w[/u][u]o[/u][u]r[/u][u]d[/u] ' * 3, 12, ['word word', 'word']),
    # https://github.com/kivy/kivy/issues/8380
    ('test test H[color=ff0000]ello[/color]world', 14,
     ['test test', 'Helloworld']),
    ('one  [b] [/b]t[b]w[/b]o', 7, ['one', 'two']),
    ('one\nt[b]wo[/b] t[b]hree[/b]', 7, ['one', 'two', 'three']),
])
def test_wrap_words_with_markup(text, columns, lines):
    assert get_lines(layout(text, columns)) == lines


@pytest.mark.parametrize('text, lines', [
    ('aaaa [b]bbbb[/b] cc', ['aaaa', 'bbbb cc']),
    ('[b]aaaa [/b]bbbb cc', ['aaaa', 'bbbb cc']),
    ('[b]aaaa[/b]\nbbbb cc', ['aaaa', 'bbbb cc']),
    # too long for any line
    ('aa b[b]bbbbbbbbb[/b]', ['aa', 'bbbbbbbb', 'bb']),
    # spaces that don't fit at the end of the line
    ('aaaaaa   [b]b[/b] cc', ['aaaaaa', 'b cc']),
])
def test_wrap_around_words_with_markup(text, lines):
    assert get_lines(layout(text, 8)) == lines


@pytest.mark.parametrize('text', [
    'aaaa [b]\u200b[/b]bbbb', 'aaaa [size=0]x[/size]bbbb'])
def test_wrap_after_text_without_width(text):
    # the font size 0 still has a width with some text providers
    lines = [line.lstrip('\u200bx') for line in get_lines(layout(text, 6))]
    assert lines == ['aaaa', 'bbbb']


@pytest.mark.parametrize('text', [
    ' aaaab[b]a[/b]', ' a[b]aaaaaa[/b]a b', ' [b]aaaaaa[/b]',
    'a\n aaaab[b]a[/b]', '  aaaa[b]a[/b]', '[b]  [/b]aaaaa',
    '   aaa[b]a[/b]', '   [b] a[/b]aaa b'])
def test_wrap_lines_that_start_with_spaces(text):
    plain_text = text.replace('[b]', '').replace('[/b]', '')
    assert get_lines(layout(text, 6)) == get_lines(layout(plain_text, 6))


def test_wrap_line_that_starts_with_a_space():
    text = ' aaaab[color=ff0000]a[/color]'
    assert get_lines(layout(text, 6)) == [' aaaab', 'a']


@pytest.mark.parametrize('halign', ['left', 'justify'])
def test_markup_does_not_change_wrapping(halign):
    text = ('The [b]qu[/b]ick, [i]brown[/i] [ref=a]fox[/ref]. J[u]ump[/u]s '
            'o[s]v[/s]er [b]t[/b]he [color=ff0000]la[/color][b]zy[/b] dog!')
    plain_text = ''.join(part for part in layout(text, 80).markup
                         if not part.startswith('['))
    for columns in range(1, 60):
        label = layout(text, columns, halign=halign)
        plain = layout(plain_text, columns, halign=halign)
        assert get_lines(label) == get_lines(plain)
        assert label._internal_size[1] == plain._internal_size[1]


def test_wrap_words_with_markup_max_lines():
    label = layout('aaaa b[b]bbb[/b] cc', 8, max_lines=1)
    assert get_lines(label) == ['aaaa']


def test_clip_long_word_with_markup_max_lines():
    label = layout('aaaa b[b]bbbbbbbbbbb[/b] cc', 8, max_lines=1)
    assert get_lines(label) == ['aaaa']


def test_clip_long_word_with_markup_height():
    height = layout('aaaa', 8)._internal_size[1]
    label = layout(
        'aaaa b[b]bbbbbbbbbbb[/b] cc', 8, height=height, valign='top')
    assert get_lines(label) == ['aaaa']


def test_wrap_words_with_markup_height():
    label = layout('aaaa b[size=40]b[/size]bbb', 8)
    assert get_lines(label) == ['aaaa', 'bbbbb']
    first, second = label._cached_lines
    assert first.h == layout('aaaa', 8)._internal_size[1]
    assert second.h == layout('[size=40]b[/size]', 8)._internal_size[1]
    assert label._internal_size[1] == first.h + second.h


def test_wrap_words_with_markup_ref(kivy_init):
    from kivy.uix.label import Label

    char_width, height = layout('b', 1).get_extents('b')
    label = Label(text='aaaa b[ref=link]bb[/ref]b', markup=True,
                  text_size=(7 * char_width, None), **FONT)
    label.texture_update()

    box, = label.refs['link']
    assert box == (char_width, height, 3 * char_width, 2 * height)
