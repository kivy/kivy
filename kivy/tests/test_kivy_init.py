from kivy import (
    kivy_configure, kivy_register_post_configuration, get_includes,
    kivy_usage)
from unittest.mock import Mock, patch
from os import environ, pathsep
from os.path import dirname, exists, isdir, join
import subprocess
import sys

import pytest


def test_kivy_configure():
    """Test the kivy_configure calls the post_configuration callbacks."""
    mock_callback = Mock()
    kivy_register_post_configuration(mock_callback)
    kivy_configure()

    mock_callback.assert_called()


def test_kivy_get_includes():
    """Test that the `get_includes` function return a list of valid paths."""
    paths = get_includes()
    assert len(paths) > 2, "get_includes does not return a full path list."
    for path in paths:
        assert exists(path) and isdir(path), \
            "get_includes returns invalid paths."


def test_kivy_usage():
    """Test the kivy_usage command."""
    with patch('kivy.print') as mock_print:
        kivy_usage()
        mock_print.assert_called()


@pytest.mark.parametrize('regular_package', (True, False))
def test_kivy_deps_not_imported(tmp_path, regular_package):
    """Kivy 2's kivy_deps packages would put old libraries on the DLL search
    path (and GStreamer 1.18 plugins into a newer GStreamer), so a leftover
    one is reported at startup, never imported."""
    names = ('sdl2', 'gstreamer', 'private')
    body = "raise RuntimeError('imported')\n"
    deps = tmp_path / 'kivy_deps'
    for name in names:
        (deps / name).mkdir(parents=True)
        (deps / name / '__init__.py').write_text(body)
    if regular_package:
        (deps / '__init__.py').write_text(body)

    root = dirname(dirname(dirname(__file__)))
    env = dict(
        environ, KIVY_NO_ARGS='1', KIVY_NO_FILELOG='1',
        KIVY_HOME=str(tmp_path / 'home'),
        PYTHONPATH=pathsep.join([str(tmp_path), root]))
    env.pop('KIVY_NO_CONSOLELOG', None)
    result = subprocess.run(
        [sys.executable, '-c',
         "import sys, kivy; print('IMPORTED', "
         "[m for m in sys.modules if m.startswith('kivy_deps')])"],
        env=env, capture_output=True, text=True, timeout=120)

    assert result.returncode == 0, result.stderr
    assert 'IMPORTED []' in result.stdout
    log = result.stdout + result.stderr
    for name in names:
        assert f'Not importing "kivy_deps.{name}"' in log


def test_setup_py_accepts_global_options(tmp_path):
    """setup.py imports kivy, which must leave the setuptools options alone."""
    pytest.importorskip('Cython')
    root = dirname(dirname(dirname(__file__)))
    if not exists(join(root, 'setup.py')):
        pytest.skip('setup.py is only available in a source checkout')

    env = dict(environ, KIVY_HOME=str(tmp_path))
    # any of these would disable the argument parsing and hide a regression
    for name in (
            'KIVY_NO_ARGS', 'KIVY_UNITTEST', 'KIVY_PACKAGING',
            'KIVY_DOC_INCLUDE'):
        env.pop(name, None)

    result = subprocess.run(
        [sys.executable, 'setup.py', '--verbose', '--name'],
        cwd=root, env=env, capture_output=True, text=True, timeout=120)

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines()[-1] == 'Kivy'


@pytest.mark.skipif(
    sys.platform != 'win32', reason='Only Windows needs KIVY_DEPS_ROOT')
@pytest.mark.parametrize('options, missing, not_needed', [
    ({}, ['SDL3.dll', 'libEGL.dll', 'thorvg.lib'], []),
    ({'USE_SDL3': '0'}, ['thorvg.lib'], ['SDL3.dll', 'libEGL.dll']),
    ({'USE_THORVG': '0'}, ['SDL3.dll', 'libEGL.dll'], ['thorvg.lib']),
])
def test_setup_py_stops_without_windows_deps(
        tmp_path, options, missing, not_needed):
    """build_ext names what KIVY_DEPS_ROOT lacks, before compiling."""
    pytest.importorskip('Cython')
    root = dirname(dirname(dirname(__file__)))
    if not exists(join(root, 'setup.py')):
        pytest.skip('setup.py is only available in a source checkout')

    env = dict(environ, KIVY_HOME=str(tmp_path), KIVY_DEPS_ROOT=str(tmp_path))
    # these would change what the build needs
    for name in (
            'READTHEDOCS', 'KIVY_FAKE_BUILDEXT', 'KIVY_CROSS_PLATFORM',
            'KIVY_SDL3_PATH', 'KIVY_THORVG_INCLUDE_DIR',
            'KIVY_THORVG_LIB_DIR', 'USE_SDL3', 'USE_THORVG'):
        env.pop(name, None)
    env.update(options)

    result = subprocess.run(
        [sys.executable, 'setup.py', 'build_ext',
         '--build-lib', str(tmp_path / 'lib'),
         '--build-temp', str(tmp_path / 'temp')],
        cwd=root, env=env, capture_output=True, text=True, timeout=120)

    assert result.returncode != 0
    assert str(tmp_path) in result.stderr
    assert not (tmp_path / 'temp').exists()
    for name in missing:
        assert name in result.stderr
    for name in not_needed:
        assert name not in result.stderr
