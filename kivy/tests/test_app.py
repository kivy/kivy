from os import name
import os.path
import sys
from math import isclose
from textwrap import dedent
from types import ModuleType

from kivy.app import App
from kivy.base import stopTouchApp
from kivy.clock import Clock
from kivy import lang
from kivy.tests import GraphicUnitTest, async_run, UnitKivyApp
from kivy.uix.widget import Widget


class AppTest(GraphicUnitTest):
    def test_start_raw_app(self):
        lang._delayed_start = None
        a = App()
        Clock.schedule_once(a.stop, .1)
        a.run()

    def test_start_app_with_kv(self):
        class TestKvApp(App):
            pass

        lang._delayed_start = None
        a = TestKvApp()
        Clock.schedule_once(a.stop, .1)
        a.run()

    def _run_and_record_on_stop(self, callback, runs=1):
        # Run an app that calls `callback(app)`, and return whether the root
        # widget was still in the window for each `on_stop`.
        calls = []
        callbacks = []

        class StopApp(App):
            def build(self):
                return Widget()

            def on_start(self):
                # GraphicUnitTest stops the event loop after the first drawn
                # frame, so this must run before anything is drawn
                Clock.schedule_once(self.run_callback, 0)

            def run_callback(self, dt):
                callbacks.append(dt)
                callback(self)

            def on_stop(self):
                calls.append(self.root.parent is not None)

        app = StopApp()
        for _ in range(runs):
            try:
                app.run()
            except SystemExit:
                pass
        assert len(callbacks) == runs
        return calls

    def test_stop_dispatches_on_stop_once(self):
        assert self._run_and_record_on_stop(lambda app: app.stop()) == [True]

    def test_stop_event_loop_dispatches_on_stop_once(self):
        calls = self._run_and_record_on_stop(lambda app: stopTouchApp())
        assert calls == [True]

    def test_stop_then_exit_dispatches_on_stop(self):
        def stop_and_exit(app):
            app.stop()
            sys.exit()

        assert self._run_and_record_on_stop(stop_and_exit) == [True]

    def test_on_stop_dispatched_for_each_run(self):
        calls = self._run_and_record_on_stop(lambda app: app.stop(), runs=2)
        assert calls == [True, True]

    def test_user_data_dir(self):
        a = App()
        data_dir = a.user_data_dir
        assert os.path.exists(data_dir)

    def test_user_cache_dir(self):
        a = App()
        cache_dir = a.user_cache_dir
        assert os.path.exists(cache_dir)

    def test_directory(self):
        a = App()
        assert os.path.exists(a.directory)

    def test_name(self):
        class NameTest(App):
            pass

        a = NameTest()
        assert a.name == 'nametest'


def test_app_defined_in_interactive_console(monkeypatch, tmp_path):
    # in e.g. Jupyter, the __main__ module has no file
    monkeypatch.setitem(sys.modules, '__main__', ModuleType('__main__'))
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'interactive.kv').write_text('#:kivy 1.0\n')

    class InteractiveApp(App):
        __module__ = '__main__'

    a = InteractiveApp()
    assert a.directory == '.'
    assert a.load_kv()


def basic_app():
    from kivy.app import App
    from kivy.uix.label import Label

    class TestApp(UnitKivyApp, App):
        def build(self):
            return Label(text='Hello, World!')

    return TestApp()


@async_run(app_cls_func=basic_app)
async def test_basic_app(kivy_app):
    assert kivy_app.root.text == 'Hello, World!'


def button_app():
    from kivy.app import App
    from kivy.uix.togglebutton import ToggleButton

    class TestApp(UnitKivyApp, App):
        def build(self):
            return ToggleButton(text='Hello, World!')

    return TestApp()


@async_run(app_cls_func=button_app)
async def test_button_app(kivy_app):
    assert kivy_app.root.text == 'Hello, World!'
    assert not kivy_app.root.activated

    async for state, touch_pos in kivy_app.do_touch_down_up(
            widget=kivy_app.root, widget_jitter=True):
        pass

    assert kivy_app.root.activated


def scatter_app():
    from kivy.app import App
    from kivy.uix.label import Label
    from kivy.uix.scatter import Scatter

    class TestApp(UnitKivyApp, App):
        def build(self):
            label = Label(text='Hello, World!', size=('200dp', '200dp'))
            scatter = Scatter(do_scale=False, do_rotation=False)
            scatter.add_widget(label)
            return scatter

    return TestApp()


@async_run(app_cls_func=scatter_app)
async def test_drag_app(kivy_app):
    scatter = kivy_app.root
    assert tuple(scatter.pos) == (0, 0)

    async for state, touch_pos in kivy_app.do_touch_drag(
            pos=(100, 100), target_pos=(200, 200)):
        pass

    assert isclose(scatter.x, 100)
    assert isclose(scatter.y, 100)


def text_app():
    from kivy.app import App
    from kivy.uix.textinput import TextInput

    class TestApp(UnitKivyApp, App):
        def build(self):
            return TextInput()

    return TestApp()


@async_run(app_cls_func=text_app)
async def test_text_app(kivy_app):
    text = kivy_app.root
    assert text.text == ''

    # activate widget
    async for state, touch_pos in kivy_app.do_touch_down_up(widget=text):
        pass

    async for state, value in kivy_app.do_keyboard_key(key='A', num_press=4):
        pass
    async for state, value in kivy_app.do_keyboard_key(key='q', num_press=3):
        pass

    assert text.text == 'AAAAqqq'


def graphics_app():
    from kivy.app import App
    from kivy.uix.widget import Widget
    from kivy.graphics import Color, Rectangle

    class TestApp(UnitKivyApp, App):
        def build(self):
            widget = Widget()
            with widget.canvas:
                Color(1, 0, 0, 1)
                Rectangle(pos=(0, 0), size=(100, 100))
                Color(0, 1, 0, 1)
                Rectangle(pos=(100, 0), size=(100, 100))
            return widget

    return TestApp()


@async_run(app_cls_func=graphics_app)
async def test_graphics_app(kivy_app):
    widget = kivy_app.root
    (r1, g1, b1, a1), (r2, g2, b2, a2) = kivy_app.get_widget_pos_pixel(
        widget, [(50, 50), (150, 50)])

    assert not g1 and not b1 and not r2 and not b2
    assert r1 > 50 and a1 > 50 and g2 > 50 and a2 > 50


def kv_app_ref_app():
    from kivy.app import App
    from kivy.lang import Builder
    from kivy.properties import ObjectProperty
    from kivy.uix.widget import Widget

    class MyWidget(Widget):

        obj = ObjectProperty(None)

    Builder.load_string(dedent(
        """
        <MyWidget>:
            obj: app.__self__
        """))

    class TestApp(UnitKivyApp, App):
        def build(self):
            return MyWidget()

    return TestApp()


@async_run(app_cls_func=kv_app_ref_app)
async def test_leak_app_kv_property(kivy_app):
    # just tests whether the app is gc'd after the test is complete
    pass


def kv_app_default_ref_app():
    from kivy.app import App
    from kivy.lang import Builder

    class TestApp(UnitKivyApp, App):
        def build(self):
            # create property in kv and set app to it
            return Builder.load_string(dedent(
                """
                Widget:
                    obj: app.__self__
                """))

    return TestApp()


@async_run(app_cls_func=kv_app_default_ref_app)
async def test_leak_app_default_kv_property(kivy_app):
    # just tests whether the app is gc'd after the test is complete
    pass
