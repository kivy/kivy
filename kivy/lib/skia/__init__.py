'''
Skia
====

Internal binding to the parts of `Skia <https://skia.org>`_ that Kivy uses to
lay out and draw text. Apps shouldn't import it: it can change in any release.

It's only built when Skia's static libraries are found. See
``tools/fetch_skia.sh``.
'''

from kivy.lib.skia._skia import (
    MILESTONE, SkiaMask, SkiaSurface, count_system_families, init_icu)

__all__ = (
    'MILESTONE', 'SkiaMask', 'SkiaSurface', 'count_system_families', 'init_icu')
