"""
:mod:`kivy.lib.thorvg`
======================

Minimal, internal Python binding to the ThorVG C API, used by Kivy's
SVG, SVG-image and Lottie providers.

This is **not** a general-purpose Python binding for ThorVG: it exposes only
the subset of ``thorvg_capi.h`` needed by :mod:`kivy.core.svg`,
:mod:`kivy.core.image.img_thorvg_svg` and :mod:`kivy.core.lottie`.
Applications that want the full ThorVG surface should use
`thorvg-python <https://github.com/thorvg/thorvg-python>`_ (top-level
``import thorvg``); it coexists peacefully with this package because the
import paths do not overlap.

This module is a thin Cython wrapper around ``thorvg_capi.h`` - see
:mod:`kivy.lib.thorvg._thorvg` for the actual binding and
:doc:`../../guide/lottie-svg` for consumer-facing docs.

The ThorVG engine is initialised exactly once, the first time this package
is imported. No explicit ``term()`` is required - OS process teardown handles
that.

ThorVG draws SVG ``<text>`` and Lottie text layers only with fonts
registered through :func:`font_load` / :func:`font_load_data`, except Lottie
fonts embedded in the animation file. At import, Kivy's bundled DejaVu Sans
is registered as the fallback font for SVG and Lottie text, under
:data:`DEFAULT_FONT_NAME`: ThorVG draws any font family that has not been
registered in it. It was chosen for its wide character coverage, and is
separate from Kivy's default font for widgets (Roboto, the ``default_font``
setting). Register the fonts your documents name to draw them in their own
typefaces.

.. note::

    This package is an internal implementation detail of Kivy and its
    public surface is limited to what the built-in SVG / Lottie providers
    need. Users should not rely on the exact shape of this API.
"""

from kivy.lib.thorvg._thorvg import (  # noqa: F401
    Result,
    Paint,
    Picture,
    SwCanvas,
    Accessor,
    LottieAnimation,
    engine_version,
    font_load,
    font_load_data,
    DEFAULT_FONT_NAME,
)

__all__ = (
    'Result',
    'Paint',
    'Picture',
    'SwCanvas',
    'Accessor',
    'LottieAnimation',
    'engine_version',
    'font_load',
    'font_load_data',
    'DEFAULT_FONT_NAME',
)
