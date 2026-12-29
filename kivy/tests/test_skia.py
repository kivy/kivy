'''
Tests for :mod:`kivy.lib.skia`. They're skipped if Kivy was built without Skia.
'''

import os
import shutil
import subprocess
import sys

import pytest

skia = pytest.importorskip('kivy.lib.skia')


def test_milestone_has_thread_safe_font_collection():
    # Skia made FontCollection thread-safe in milestone 158. Kivy lays out text
    # on worker threads, so it can't use an older one.
    assert skia.MILESTONE >= 158


def test_icu_data_is_found():
    skia.init_icu()


@pytest.mark.skipif(
    sys.platform != 'win32', reason='ICU data is a separate file on Windows')
def test_missing_icu_data_is_reported(tmp_path):
    from kivy.lib.skia import _skia
    # A copy of the extension without icudtl.dat next to it.
    shutil.copy(_skia.__file__, tmp_path)
    result = subprocess.run(
        [sys.executable, '-c', 'import _skia; _skia.init_icu()'],
        cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert 'RuntimeError: Skia could not load its ICU data' in result.stderr
    assert 'icudtl.dat' in result.stderr


def test_system_fonts():
    count = skia.count_system_families()
    if sys.platform in ('win32', 'darwin'):
        assert count > 0
    elif shutil.which('fc-list'):
        families = subprocess.run(
            ['fc-list', ':', 'family'], capture_output=True, text=True).stdout
        assert (count > 0) == bool(families.strip())


@pytest.mark.skipif(
    not sys.platform.startswith('linux'),
    reason='only Linux gets the system fonts from fontconfig')
def test_works_without_fontconfig(tmp_path):
    from kivy.lib.skia import _skia
    # The first match in the search path isn't a library, so it can't load.
    (tmp_path / 'libfontconfig.so.1').write_text('not a library')
    shutil.copy(_skia.__file__, tmp_path)
    result = subprocess.run(
        [sys.executable, '-c',
         'import _skia; _skia.init_icu(); '
         'print(_skia.count_system_families())'],
        cwd=tmp_path, env=dict(os.environ, LD_LIBRARY_PATH=str(tmp_path)),
        capture_output=True, text=True)
    assert (result.returncode, result.stdout) == (0, '0\n'), result.stderr
