# cython: language_level=3
# distutils: language = c++
'''
Cython wrapper around the parts of Skia that Kivy uses. The C++ code is in
``skia_glue.cpp``.
'''

cdef extern from "skia_glue.h" nogil:
    int kivy_skia_milestone()
    int kivy_skia_init_icu()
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


def count_system_families():
    '''How many of the system's font families Skia can use. 0 on Linux if
    fontconfig isn't installed. Fonts from files work without it.
    '''
    cdef int count
    with nogil:
        count = kivy_skia_count_system_families()
    return count
