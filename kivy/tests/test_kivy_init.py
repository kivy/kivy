from kivy import (
    kivy_configure, kivy_register_post_configuration, get_includes,
    kivy_usage)
from unittest.mock import Mock, patch
from os import environ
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
