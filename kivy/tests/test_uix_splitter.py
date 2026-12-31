'''
Splitter tests
==============
'''

from textwrap import dedent

import pytest

from kivy.base import ExceptionHandler, ExceptionManager
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.splitter import Splitter
from kivy.uix.widget import Widget


def advance_frames(count=5):
    for x in range(count):
        Clock.tick()
        # layouts that change the size of other layouts run in the same frame
        Clock.tick_draw()


def nest(widget, depth):
    '''Put widget into depth layouts and return the outermost one.'''
    for x in range(depth):
        layout = BoxLayout()
        layout.add_widget(widget)
        widget = layout
    return widget


@pytest.fixture
def make_splitter(kivy_clock):
    def make(sizable_from='left', size=400, cls=Splitter, **kwargs):
        parent = BoxLayout(
            orientation='horizontal' if sizable_from in ('left', 'right')
            else 'vertical', size=(1000, 1000))
        kwargs = {'min_size': 100, 'max_size': 700, **kwargs}
        splitter = cls(
            sizable_from=sizable_from, rescale_with_parent=True,
            size_hint=(None, None), size=(size, size), **kwargs)
        splitter.add_widget(Widget())
        parent.add_widget(splitter)
        parent.add_widget(Widget())
        advance_frames()
        return parent, splitter

    return make


@pytest.mark.parametrize('sizable_from', ['left', 'right', 'top', 'bottom'])
def test_rescale_keeps_initial_size(make_splitter, sizable_from):
    parent, splitter = make_splitter(sizable_from)
    index = 0 if sizable_from in ('left', 'right') else 1
    assert splitter.size[index] == 400

    parent.size = 500, 500
    advance_frames()
    assert splitter.size[index] == 200


def test_rescale_after_size_was_set(make_splitter):
    parent, splitter = make_splitter()
    splitter.width = 600
    parent.width = 500
    assert splitter.width == 300


def test_rescale_back_from_limits(make_splitter):
    parent, splitter = make_splitter()
    for parent_size, width in ((200, 100), (1000, 400), (5000, 700),
                               (1000, 400)):
        parent.size = parent_size, parent_size
        advance_frames()
        assert splitter.width == width


@pytest.mark.parametrize('depth', range(1, 9))
def test_rescale_in_nested_layouts(kivy_clock, depth):
    splitter = Builder.load_string(dedent('''
        Splitter:
            size_hint_x: None
            width: 300
            min_size: 100
            max_size: 700
            rescale_with_parent: True
        '''))
    root = BoxLayout()
    root.add_widget(nest(splitter, depth))
    root.size = 800, 600
    advance_frames()
    assert splitter.width == 300

    root.width = 1600
    advance_frames()
    assert splitter.width == 600


def test_rescale_with_parent_sized_after_some_frames(kivy_clock):
    splitter = Splitter(size_hint_x=None, width=300, min_size=100,
                        max_size=700, rescale_with_parent=True)
    root = BoxLayout()
    root.add_widget(nest(splitter, 2))
    advance_frames()
    assert splitter.width == 300

    root.size = 800, 600
    advance_frames()
    assert splitter.width == 300

    root.width = 1600
    advance_frames()
    assert splitter.width == 600


def test_rescale_in_tree_that_is_attached_later(kivy_clock):
    # such as the widgets of a Screen that isn't shown yet
    splitter = Splitter(size_hint_x=None, width=300, min_size=100,
                        max_size=700, rescale_with_parent=True)
    tree = nest(splitter, 3)
    advance_frames()
    assert splitter.width == 300

    root = BoxLayout(size=(800, 600))
    root.add_widget(tree)
    advance_frames()
    assert splitter.width == 300

    root.width = 1600
    advance_frames()
    assert splitter.width == 600


@pytest.mark.parametrize('dimension', ['width', 'size'])
def test_rescale_with_limit_that_depends_on_parent(make_splitter, dimension):
    parent, splitter = make_splitter()

    def update_max_size(*args):
        splitter.max_size = parent.width * 0.5

    parent.bind(**{dimension: update_max_size})
    update_max_size()
    assert splitter.width == 400
    for parent_width, width in ((500, 200), (1000, 400), (200, 100),
                                (1000, 400)):
        parent.size = parent_width, 1000
        advance_frames()
        assert splitter.width == width


@pytest.mark.parametrize('in_class', [False, True])
def test_parent_resized_by_size_handler(make_splitter, in_class):
    def shrink_parent(splitter, width):
        if width == 600:
            splitter.parent.width = 500

    class ShrinkingSplitter(Splitter):
        def on_width(self, instance, width):
            shrink_parent(instance, width)

    if in_class:
        parent, splitter = make_splitter(cls=ShrinkingSplitter)
    else:
        parent, splitter = make_splitter()
        splitter.bind(width=shrink_parent)
    splitter.width = 600
    advance_frames()
    assert (splitter.width, parent.width) == (300, 500)


@pytest.mark.parametrize('size,limited', [(50, 100), (900, 700)])
def test_limits_apply_to_initial_size(make_splitter, size, limited):
    parent, splitter = make_splitter(size=size)
    assert splitter.width == limited

    parent.width = 1001
    assert splitter.width == pytest.approx(limited, abs=1)


def test_size_is_stored_after_error_in_handler(make_splitter,
                                               kivy_exception_manager):
    class IgnoreErrors(ExceptionHandler):
        def handle_exception(self, exception):
            return ExceptionManager.PASS

    def fail(*args):
        raise ValueError()

    kivy_exception_manager.add_handler(IgnoreErrors())
    parent, splitter = make_splitter()
    splitter.bind(width=fail)
    with pytest.raises(ValueError):
        parent.width = 500
    splitter.unbind(width=fail)

    splitter.width = 250
    parent.width = 1000
    assert splitter.width == 500


def test_strip_cls_factory_name():
    splitter = Splitter(strip_cls='Button')
    splitter.add_widget(Widget())
    strip = splitter._strip
    assert type(strip) is Button
    assert strip in splitter.children

    splitter.sizable_from = 'bottom'
    assert splitter._strip is strip
    assert strip in splitter.children
