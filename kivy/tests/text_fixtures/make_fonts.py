'''
Make the fonts of the text tests
================================

The fonts in ``fonts`` are subsets of the Noto fonts. They only contain the
characters of the texts in ``corpus.json`` and :data:`EXTRA`, so they stay
small. After adding a text with other characters, download the original fonts
(see ``README.md``) to one folder and run::

    pip install fonttools==4.69.1
    python make_fonts.py path/to/the/original/fonts

This also checks that every font in the corpus has all characters of its
texts.
'''

import json
import re
import sys
from os.path import dirname, exists, getsize, join

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

HERE = dirname(__file__)
KIVY_FONTS = join(HERE, '..', '..', 'data', 'fonts')

#: In every subset: digits and punctuation occur in text of any script.
EXTRA = ' .,:;!?()-0123456789'


def make_subset(source, target, characters):
    options = Options()
    options.layout_features = ['*']
    options.name_IDs = ['*']
    options.notdef_outline = True
    options.hinting = False
    font = TTFont(source, recalcTimestamp=False)
    subsetter = Subsetter(options)
    subsetter.populate(text=characters)
    subsetter.subset(font)
    font.save(target)
    print(f'{target}: {getsize(target)} bytes')


def main(folder):
    with open(join(HERE, 'corpus.json'), encoding='utf-8') as f:
        texts = json.load(f)['texts']
    characters = {}
    for case in texts:
        text = case['text'].replace('\n', '')
        if case.get('markup'):
            text = re.sub(r'\[.*?\]', '', text)
        characters.setdefault(case['font'], set()).update(text)

    for name, needed in characters.items():
        path = join(KIVY_FONTS, name)
        if not exists(path):
            path = join(HERE, 'fonts', name)
            source = join(folder, name.replace('-Subset', ''))
            make_subset(source, path, ''.join(sorted(needed | set(EXTRA))))
        missing = needed - set(map(chr, TTFont(path).getBestCmap()))
        # asks for the color version of an emoji, needs no glyph
        missing.discard('\ufe0f')
        if missing:
            sys.exit(f'{name} does not have {sorted(missing)}')


if __name__ == '__main__':
    main(sys.argv[1])
