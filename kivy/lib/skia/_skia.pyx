# cython: language_level=3
# distutils: language = c++
'''
Cython wrapper around the parts of Skia that Kivy uses. The C++ code is in
``skia_glue.cpp``.
'''

from cpython.buffer cimport PyBuffer_FillInfo
from cpython.mem cimport PyMem_Calloc, PyMem_Free
from libc.stdint cimport int32_t, uint32_t
from libc.string cimport memset

cdef extern from "skia_glue.h" nogil:
    ctypedef struct kivy_skia_target:
        void* pixels
        int32_t width, height
        int32_t is_mask
    int kivy_skia_milestone()
    int kivy_skia_init_icu()
    void kivy_skia_fill(const kivy_skia_target*, uint32_t color)
    int kivy_skia_draw_text(
        const kivy_skia_target*, const void* font, size_t font_size,
        const char* text, size_t text_size, float size, float x, float y,
        uint32_t color)
    void kivy_skia_expand(
        const kivy_skia_target* mask, const kivy_skia_target* rgba,
        uint32_t color)
    int kivy_skia_count_system_families()


MILESTONE = kivy_skia_milestone()


def init_icu():
    '''Load the ICU data that Skia needs to lay out text. Raises
    :class:`RuntimeError` if it's missing.

    On Windows the data is in ``icudtl.dat``, next to this extension. On other
    platforms it's inside the extension.
    '''
    cdef int found
    with nogil:
        found = kivy_skia_init_icu()
    if not found:
        raise RuntimeError(
            'Skia could not load its ICU data, so it cannot lay out text. On '
            'Windows, icudtl.dat must be in the same folder as '
            '{}'.format(__file__))


# So that a row of pixels fits in 31 bits
cdef int _MAX_SIDE = 0x1FFFFFFF


cdef uint32_t _argb(color) except? 0:
    # From Kivy's colors: red, green, blue and maybe alpha, from 0 to 1
    r, g, b, a = color if len(color) == 4 else (*color, 1)
    r, g, b, a = [int(min(max(c, 0), 1) * 255 + 0.5) for c in (r, g, b, a)]
    return <uint32_t>a << 24 | <uint32_t>r << 16 | <uint32_t>g << 8 | \
        <uint32_t>b


cdef class _Pixels:
    '''Memory that Skia draws into, rows from the top. It has the buffer
    protocol.

    Only one thread can use it at a time. Drawing releases the GIL, and until
    it's done, any other call raises :class:`RuntimeError`.
    '''
    cdef kivy_skia_target target
    cdef Py_ssize_t size
    cdef int exports
    cdef bint busy

    @property
    def width(self):
        return self.target.width

    @property
    def height(self):
        return self.target.height

    cdef int check_not_busy(self) except -1:
        if self.busy:
            raise RuntimeError(
                '{} is in use by another thread'.format(type(self).__name__))
        return 0

    cdef int allocate(self, int width, int height) except -1:
        cdef int pixel = 1 if self.target.is_mask else 4
        cdef void* pixels
        if not (0 < width <= _MAX_SIDE and 0 < height <= _MAX_SIDE):
            raise ValueError(
                'invalid size: {} x {} pixels'.format(width, height))
        pixels = PyMem_Calloc(height, <size_t>width * pixel)
        if pixels == NULL:
            raise MemoryError()
        PyMem_Free(self.target.pixels)
        self.target.pixels = pixels
        self.target.width = width
        self.target.height = height
        self.size = <Py_ssize_t>width * height * pixel
        return 0

    def resize(self, int width, int height):
        '''Change the size, and clear all pixels. Raises
        :class:`BufferError` while something uses the buffer, such as a
        :class:`memoryview`.
        '''
        self.check_not_busy()
        if self.exports:
            raise BufferError(
                'cannot resize {} while its buffer is in use'.format(
                    type(self).__name__))
        self.allocate(width, height)

    def draw_text(self, bytes font, float size, str text, float x, float y,
                  color):
        '''Draw one line of text. `font` is the content of a font file, and
        `x`, `y` is where the baseline starts, from the top left.

        It only puts one glyph after the other: no kerning, no ligatures, no
        scripts that need shaping, and no other fonts for missing glyphs.
        '''
        cdef bytes data = text.encode('utf-8')
        cdef const char* font_data = font
        cdef const char* text_data = data
        cdef size_t font_size = len(font), text_size = len(data)
        cdef uint32_t argb = _argb(color)
        cdef int result
        self.check_not_busy()
        self.busy = True
        with nogil:
            result = kivy_skia_draw_text(
                &self.target, font_data, font_size, text_data, text_size,
                size, x, y, argb)
        self.busy = False
        if result == 0:
            raise ValueError('Skia could not load the font')
        if result < 0:
            raise RuntimeError('Skia cannot draw into {} x {} pixels'.format(
                self.width, self.height))

    def __getbuffer__(self, Py_buffer* view, int flags):
        self.check_not_busy()
        PyBuffer_FillInfo(view, self, self.target.pixels, self.size, 0, flags)
        self.exports += 1

    def __releasebuffer__(self, Py_buffer* view):
        self.exports -= 1

    def __dealloc__(self):
        PyMem_Free(self.target.pixels)


cdef class SkiaSurface(_Pixels):
    '''RGBA pixels, one byte per channel, with straight alpha. That's what
    :meth:`~kivy.graphics.texture.Texture.blit_buffer` expects, and it reads
    them without a copy. A new surface is transparent.
    '''

    def __cinit__(self, int width, int height):
        self.allocate(width, height)

    def clear(self, color=(0, 0, 0, 0)):
        '''Give all pixels one color.'''
        cdef uint32_t argb = _argb(color)
        self.check_not_busy()
        kivy_skia_fill(&self.target, argb)


cdef class SkiaMask(_Pixels):
    '''How much of each pixel is covered, in one byte. A new mask is empty.

    Text in one color is drawn faster into a mask than into a
    :class:`SkiaSurface`. :meth:`expand` then makes RGBA pixels of it. Skia
    chooses the weight of text by its color, so each color needs its own mask.
    '''

    def __cinit__(self, int width, int height):
        self.target.is_mask = 1
        self.allocate(width, height)

    def clear(self):
        '''Empty the mask.'''
        self.check_not_busy()
        memset(self.target.pixels, 0, self.size)

    def expand(self, SkiaSurface surface not None, color):
        '''Replace all pixels of a surface of the same size. They get the
        color, and the mask times the color's alpha as their alpha.

        That includes the pixels that end up transparent. If they were black,
        the text would get a dark edge when its texture is scaled.
        '''
        cdef uint32_t argb = _argb(color)
        self.check_not_busy()
        surface.check_not_busy()
        if (self.target.width != surface.target.width or
                self.target.height != surface.target.height):
            raise ValueError(
                'the mask has {} x {} pixels, but the surface {} x {}'.format(
                    self.width, self.height, surface.width, surface.height))
        self.busy = surface.busy = True
        with nogil:
            kivy_skia_expand(&self.target, &surface.target, argb)
        self.busy = surface.busy = False


def count_system_families():
    '''How many of the system's font families Skia can use. 0 on Linux if
    fontconfig isn't installed. Fonts from files work without it.
    '''
    cdef int count
    with nogil:
        count = kivy_skia_count_system_families()
    return count
