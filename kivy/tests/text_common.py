'''
Helpers for the text tests
==========================

The contract tests describe what every text provider has to do, so they
compare a label with another label of the same provider, or with its own
:meth:`~kivy.core.text.LabelBase.get_extents`. They never contain pixel
values measured with one provider.

To run them with another provider, add its name to :data:`PROVIDERS`.

The fonts are always loaded by their full path. A font name would be looked
up in the font folders of the system first, so the result could depend on
the machine.

.. warning::

    Internal to Kivy's tests.
'''

import json
from os.path import abspath, dirname, exists, join

import pytest

from kivy import kivy_data_dir

__all__ = ('PROVIDERS', 'FIXTURES', 'MONO', 'font_path', 'load_corpus',
           'known_bug', 'create_label', 'line_height', 'columns', 'image',
           'ink_box', 'ink_amount', 'shifted', 'assert_close')

#: The text providers that the contract tests run with.
PROVIDERS = ('sdl3', )

#: Folder with the fonts and the corpus of the text tests.
FIXTURES = join(dirname(abspath(__file__)), 'text_fixtures')


def font_path(filename):
    '''The full path of a font of the text tests, or of a font that comes
    with Kivy.'''
    for folder in (join(FIXTURES, 'fonts'), join(kivy_data_dir, 'fonts')):
        path = join(folder, filename)
        if exists(path):
            return path
    raise FileNotFoundError(filename)


#: All characters of this font have the same width. This makes it possible to
#: say how many of them fit in a line without knowing the text provider.
MONO = font_path('RobotoMono-Regular.ttf')


def load_corpus():
    '''The strings and sizes in ``corpus.json``.'''
    with open(join(FIXTURES, 'corpus.json'), encoding='utf-8') as f:
        return json.load(f)


def known_bug(request, provider, affected, reason):
    '''Expect the current test to fail if ``provider`` is in ``affected``.

    The mark is strict: the test fails when the bug is fixed, as a reminder
    to remove the provider from ``affected``.
    '''
    if provider in affected:
        request.node.add_marker(
            pytest.mark.xfail(reason=reason, strict=True))


def create_label(provider, text, markup=False, max_lines=0, **options):
    '''A core label of ``provider`` that is refreshed, but not painted.'''
    from kivy.core.text import LabelBase
    from kivy.core.text.markup import get_markup_label_class

    if markup:
        cls = get_markup_label_class(provider)
    else:
        cls = LabelBase.get_provider_class(provider)
    if cls is None:
        pytest.skip(f'{provider} text provider is not available')

    options.setdefault('font_name', MONO)
    options.setdefault('font_size', 20)
    label = cls(text=text, **options)
    # not an argument of the core label, the Label widget sets it like this
    label.options['max_lines'] = max_lines
    label.refresh()
    return label


def line_height(provider, **options):
    '''The height of a line of text.'''
    return create_label(provider, 'm', **options).get_extents('m')[1]


def columns(provider, count, **options):
    '''A width in which ``count`` characters of :data:`MONO` fit, but not one
    more.

    Half a character is left over, so it doesn't matter how a provider rounds
    the width of a text.
    '''
    label = create_label(provider, 'm', **options)
    return int(label.get_extents('m' * count)[0] +
               label.get_extents('m')[0] / 2)


def image(label):
    '''The size and the pixels of a label, to compare it with another one.'''
    return label.texture.size, label.texture.pixels


def ink_box(label, channel=3):
    '''The box (x1, y1, x2, y2) around everything that is drawn in the texture
    of a label, relative to its top left corner. None if nothing is drawn.

    With ``channel`` 0, 1 or 2 only the pixels that contain red, green or blue
    count.
    '''
    width, height = label.texture.size
    pixels = label.texture.pixels
    alpha = pixels[3::4]
    if channel != 3:
        # a transparent pixel can have a color too
        alpha = bytes(map(min, alpha, pixels[channel::4]))
    empty = b'\x00'
    rows = [y for y in range(height)
            if alpha[y * width:(y + 1) * width].strip(empty)]
    cols = [x for x in range(width) if alpha[x::width].strip(empty)]
    if not rows:
        return None
    return cols[0], rows[0], cols[-1] + 1, rows[-1] + 1


def ink_amount(label):
    '''How much is drawn in the texture of a label. Less than in another label
    with the same text means that something is cut off.'''
    return sum(label.texture.pixels[3::4])


def shifted(box, x, y):
    '''The box moved by x and y.'''
    return box[0] + x, box[1] + y, box[2] + x, box[3] + y


def assert_close(actual, expected, tolerance=1):
    '''Compare numbers one by one. Providers may round to a whole pixel in a
    different way, so they can be off by ``tolerance``.'''
    assert len(actual) == len(expected)
    assert all(abs(a - b) <= tolerance for a, b in zip(actual, expected)), (
        f'{tuple(actual)} is not within {tolerance} of {tuple(expected)}')
