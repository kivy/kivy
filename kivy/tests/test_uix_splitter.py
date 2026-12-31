'''
Splitter tests
==============
'''

import pytest

from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.splitter import Splitter
from kivy.uix.widget import Widget


@pytest.fixture
def make_splitter(kivy_clock):
    def make(sizable_from, size):
        parent = BoxLayout(
            orientation='horizontal' if sizable_from in ('left', 'right')
            else 'vertical')
        hint = {'size_hint': (None, None), 'size': (size, size)}
        splitter = Splitter(
            sizable_from=sizable_from, rescale_with_parent=True,
            min_size=100, max_size=700, **hint)
        splitter.add_widget(Widget())
        parent.add_widget(splitter)
        parent.add_widget(Widget())
        parent.size = 1000, 1000
        Clock.tick()
        Clock.tick()
        return parent, splitter

    return make


@pytest.mark.parametrize('sizable_from', ['left', 'right', 'top', 'bottom'])
def test_rescale_keeps_initial_size(make_splitter, sizable_from):
    parent, splitter = make_splitter(sizable_from, 400)
    index = 0 if sizable_from in ('left', 'right') else 1
    assert splitter.size[index] == 400

    parent.size = 500, 500
    Clock.tick()
    assert splitter.size[index] == 200


def test_rescale_after_size_was_set(make_splitter):
    parent, splitter = make_splitter('left', 400)
    splitter.width = 600
    Clock.tick()
    parent.width = 500
    Clock.tick()
    assert splitter.width == 300


def test_rescale_back_from_limits(make_splitter):
    parent, splitter = make_splitter('left', 400)
    for parent_size, width in ((200, 100), (1000, 400), (5000, 700),
                               (1000, 400)):
        parent.size = parent_size, parent_size
        Clock.tick()
        Clock.tick()
        assert splitter.width == width
