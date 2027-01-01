"""
Builds only the ``kivy.lib.skia._skia`` extension, in place, for
``.github/workflows/test_skia.yml``. It uses the same flags as ``setup.py``.

Run ``tools/fetch_skia.sh`` first, then from the repository root::

    python .ci/skia_build.py build_ext --inplace

For Android and iOS, the workflow uses it as the ``setup.py`` of a small wheel,
which has only what the tests need.
"""

import os
import shutil
import sys

# As in setup.py: import kivy without its compiled modules
os.environ['KIVY_DOC_INCLUDE'] = '1'
sys.path.insert(0, os.getcwd())

from Cython.Build import cythonize  # noqa: E402
from setuptools import Extension, setup  # noqa: E402

from kivy.tools.packaging.skia_cfg import (  # noqa: E402
    SOURCES, find_skia, get_skia_flags)

SOURCE_DIR = 'kivy/lib/skia'

skia_dir = find_skia(
    sys.platform, os.environ.get('KIVY_DEPS_ROOT', 'kivy-dependencies'))
if skia_dir is None:
    sys.exit('Skia was not found. Run tools/fetch_skia.sh first.')

extension = Extension(
    'kivy.lib.skia._skia',
    [SOURCE_DIR + '/' + name for name in ['_skia.pyx'] + SOURCES],
    **get_skia_flags(sys.platform, skia_dir, SOURCE_DIR))

setup(
    name='kivy-skia',
    packages=['kivy.lib.skia', 'kivy.data.fonts'],
    package_data={'kivy.data.fonts': ['Roboto-Regular.ttf']},
    ext_modules=cythonize([extension]))

if sys.platform == 'win32':
    shutil.copy(os.path.join(skia_dir, 'lib', 'icudtl.dat'), SOURCE_DIR)
