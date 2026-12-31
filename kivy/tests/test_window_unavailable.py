"""An application must be able to catch the failure to create a window."""
import sys
from types import ModuleType

import pytest

import kivy
from kivy import core
from kivy.base import EventLoop


@pytest.fixture
def no_window(monkeypatch):
    # load the real window first, so only this test's provider fails below
    import kivy.core.window  # NOQA
    monkeypatch.setattr(EventLoop, 'window', None)
    monkeypatch.setattr(core, '_provider_errors', {}, raising=False)


def test_ensure_window_raises_provider_error(no_window, monkeypatch):
    class BrokenWindow:
        def __init__(self):
            raise RuntimeError('Could not create GL context')

    module = ModuleType('kivy.core.window.window_broken')
    module.BrokenWindow = BrokenWindow
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(
        kivy.core.window, 'window_broken', module, raising=False)
    monkeypatch.setitem(kivy.kivy_options, 'window', ('broken',))

    assert core.core_select_lib(
        'window', [('broken', 'window_broken', 'BrokenWindow')], True) is None
    with pytest.raises(
            core.CoreCriticalException,
            match='broken: Could not create GL context'):
        EventLoop.ensure_window()


def test_ensure_window_raises_without_provider_error(no_window):
    with pytest.raises(
            core.CoreCriticalException, match='^Unable to get a Window$'):
        EventLoop.ensure_window()


def test_kv_set_directive_raises_core_critical(no_window):
    from kivy.lang import Builder
    with pytest.raises(core.CoreCriticalException):
        Builder.load_string(
            '#:import EventLoop kivy.base.EventLoop\n'
            '#:set x EventLoop.ensure_window()\n')
