'''
Read the family and PostScript names from a TrueType or OpenType font.

Used by :func:`kivy.core.svg.register_font`, so that every SVG provider
knows a registered font by the family name stored in the font itself, the
name resvg's font database matches.
'''

from struct import error as StructError, unpack_from

_FAMILY = 1
_POSTSCRIPT = 6
_TYPOGRAPHIC_FAMILY = 16

_SFNT_VERSIONS = (b'\x00\x01\x00\x00', b'OTTO', b'true')
_COLLECTION = b'ttcf'


def _decode(platform_id, encoding_id, raw):
    if platform_id in (0, 3):
        # Unicode, and Windows Unicode (BMP or full repertoire).
        return raw.decode('utf-16-be')
    if platform_id == 1 and encoding_id == 0:
        return raw.decode('mac_roman')
    return None


def _rank(platform_id, language_id):
    # Lower is better: Windows US English, other Windows, Unicode, Macintosh.
    if platform_id == 3:
        return 0 if language_id == 0x409 else 1
    return 2 if platform_id == 0 else 3


def read_font_names(data):
    '''Return ``(family, postscript_name)`` for the font in *data*.

    The family is the typographic family (name ID 16) when the font has one,
    otherwise the family (name ID 1), as resvg's font database chooses it.
    *postscript_name* is ``None`` if the font has none.

    :raises ValueError: If *data* is not a single TrueType or OpenType font,
        or it has no family name.
    '''
    data = bytes(data)
    if data[:4] == _COLLECTION:
        raise ValueError('font collections (.ttc, .otc) are not supported')
    if data[:4] not in _SFNT_VERSIONS:
        raise ValueError('not a TrueType or OpenType font')
    try:
        num_tables, = unpack_from('>H', data, 4)
        for i in range(num_tables):
            tag, _, offset, length = unpack_from('>4sIII', data, 12 + 16 * i)
            if tag == b'name':
                break
        else:
            raise ValueError('font has no name table')
        _, count, strings = unpack_from('>HHH', data, offset)
        names = {}
        for i in range(count):
            platform_id, encoding_id, language_id, name_id, size, start = \
                unpack_from('>6H', data, offset + 6 + 12 * i)
            if name_id not in (_FAMILY, _POSTSCRIPT, _TYPOGRAPHIC_FAMILY):
                continue
            begin = offset + strings + start
            raw = data[begin:begin + size]
            if len(raw) != size:
                continue
            try:
                text = _decode(platform_id, encoding_id, raw)
            except UnicodeDecodeError:
                continue
            if not text:
                continue
            rank = _rank(platform_id, language_id)
            if name_id not in names or rank < names[name_id][0]:
                names[name_id] = rank, text
    except StructError:
        raise ValueError('font data is truncated') from None
    family = names.get(_TYPOGRAPHIC_FAMILY) or names.get(_FAMILY)
    if family is None:
        raise ValueError('font has no family name')
    postscript = names.get(_POSTSCRIPT)
    return family[1], postscript[1] if postscript else None
