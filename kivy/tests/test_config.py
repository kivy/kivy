"""This module houses test for the kivy config module."""
import pytest

from kivy.config import ConfigParser
from os.path import join, dirname

SAMPLE_CONFIG = join(dirname(__file__), 'data', 'test.ini')


def test_configparser_callbacks():
    """Test that the ConfigParser handles callbacks."""
    def callback():
        pass

    config = ConfigParser()
    assert len(config._callbacks) == 0

    config.add_callback(callback, 'section', 'key')
    assert len(config._callbacks) == 1

    config.remove_callback(callback, 'section', 'key')
    assert len(config._callbacks) == 0


def test_configparser_read():
    """Test that the ConfigParser can read a config file."""
    config = ConfigParser()
    config.read(SAMPLE_CONFIG)
    assert config.get('section', 'key') == 'value'


def test_configparser_setdefaults():
    """Test the setdefaults method works as expected."""
    config = ConfigParser()
    config.setdefaults('section', {'test': '1'})

    assert config.get('section', 'test') == '1'


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig'])
def test_configparser_update_config_non_ascii(tmp_path, encoding):
    """Test that update_config reads the file as UTF-8."""
    path = tmp_path / 'defaults.ini'
    path.write_text('[section]\ncity = Zürich 名古屋\n', encoding=encoding)

    config = ConfigParser()
    config.update_config(str(path))
    assert config.get('section', 'city') == 'Zürich 名古屋'
