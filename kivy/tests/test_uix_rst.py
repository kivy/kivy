from textwrap import dedent

import pytest


@pytest.fixture
def bullets(kivy_init):
    """Render a document and return the bullets of its lists in order."""
    from kivy.uix.rst import RstDocument, RstListBullet

    def get_bullets(text):
        doc = RstDocument()
        color = doc.colors['bullet']
        doc.text = dedent(text)
        doc.render()
        # walk() goes from the top of the document to the bottom
        texts = [w.text for w in doc.walk(restrict=True)
                 if isinstance(w, RstListBullet)]
        prefix, suffix = '[color=%s]' % color, '[/color]'
        assert all(t.startswith(prefix) and t.endswith(suffix) for t in texts)
        return [t[len(prefix):-len(suffix)] for t in texts]

    return get_bullets


def test_numbered_list_split_by_quoted_lists(bullets):
    """https://github.com/kivy/kivy/issues/6983"""
    assert bullets('''
        (1) Expected 1

          - Here

        (2) Expected 2

          - Here

        (3) Expected 3
    ''') == ['(1)', '-', '(2)', '-', '(3)']


def test_numbered_list_continues_after_nested_lists(bullets):
    assert bullets('''
        1. one

           - nested

        2. two

           1. nested one
           2. nested two

        3. three
    ''') == ['1.', '-', '2.', '1.', '2.', '3.']


def test_bullet_list_continues_after_nested_numbered_list(bullets):
    assert bullets('''
        - one

          1. nested one
          2. nested two

        - two
    ''') == ['-', '1.', '2.', '-']


@pytest.mark.parametrize('first, expected', [
    ('1.', ['1.', '2.', '3.']),
    ('#.', ['1.', '2.', '3.']),
    ('0.', ['0.', '1.', '2.']),
    ('9)', ['9)', '10)', '11)']),
    ('a.', ['a.', 'b.', 'c.']),
    ('(Y)', ['(Y)', '(Z)', '(AA)']),
    ('i.', ['i.', 'ii.', 'iii.']),
    ('(XXXIX)', ['(XXXIX)', '(XL)', '(XLI)']),
])
def test_numbered_list_styles(bullets, first, expected):
    """The first item sets the style, "#" continues it."""
    rest = first.replace(first.strip('().'), '#')
    text = '%s one\n%s two\n%s three\n' % (first, rest, rest)
    assert bullets(text) == expected


def test_definition_with_several_paragraphs(kivy_init):
    """https://github.com/kivy/kivy/issues/6261"""
    from kivy.clock import Clock
    from kivy.uix.rst import RstDocument, RstParagraph, RstTerm

    doc = RstDocument(size=(800, 600))
    doc.text = dedent('''
        first term
          one

          two

          three

        second term
          four
    ''')
    doc.render()
    for _ in range(10):
        Clock.tick()

    widgets = [w for w in doc.walk(restrict=True)
               if isinstance(w, (RstTerm, RstParagraph))]
    first, one, two, three, second, four = widgets
    # every paragraph of a definition is indented like the first one
    assert first.x < one.x == two.x == three.x == four.x
    # and everything is stacked from top to bottom
    for above, below in zip(widgets, widgets[1:]):
        assert below.top <= above.y
