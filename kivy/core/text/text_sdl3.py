'''
SDL3 text provider
==================

Based on SDL3 + SDL3_ttf
'''

__all__ = ('LabelSDL3', )

from operator import itemgetter

from kivy.core.text import LabelBase
try:
    from kivy.core.text._text_sdl3 import (
        _SurfaceContainer,
        _get_extents,
        _get_tight_extents,
        _get_fontdescent,
        _get_fontascent,
    )
except ImportError:
    from kivy.core import handle_win_lib_import_error
    handle_win_lib_import_error(
        'text', 'sdl3', 'kivy.core.text._text_sdl3')
    raise


# Every option that is set on the font when it is opened. Labels only share a
# font if all of these are the same.
_get_font_options = itemgetter(
    'font_size', 'font_name_r', 'bold', 'italic', 'underline',
    'strikethrough', 'font_hinting', 'font_kerning', 'font_direction',
    'font_script_name')


class LabelSDL3(LabelBase):
    _provider_name = 'sdl3'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._baseline_offset = 0

    def _get_font_id(self):
        return _get_font_options(self.options)

    def get_extents(self, text):
        if self.options['limit_render_to_text_bbox']:
            return _get_tight_extents(self, text)
        else:
            return _get_extents(self, text)

    def get_descent(self):
        return _get_fontdescent(self)

    def get_ascent(self):
        return _get_fontascent(self)

    def _render_begin(self):
        self._surface = _SurfaceContainer(self._size[0], self._size[1])

    def _render_text(self, text, x, y):
        if self.options['limit_render_to_text_bbox']:
            y-= self._baseline_offset

        self._surface.render(self, text, x, y)

    def _render_end(self):
        return self._surface.get_data()


# Register with the text provider system
LabelBase.register_provider(LabelSDL3)
