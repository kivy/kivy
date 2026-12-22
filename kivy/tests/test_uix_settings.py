import gc
import json
import os
import sys

import pytest

from kivy.config import ConfigParser
from kivy.uix.settings import Settings, SettingsWithSidebar


def test_settings_create_json_panel_errors():
    config = ConfigParser()

    with pytest.raises(
        Exception, match="You must specify either the filename or data"
    ):
        Settings().create_json_panel("Demo", config, filename=None, data=None)

    with pytest.raises(
        ValueError, match="The first element must be a list"
    ):
        data = json.dumps({"key": "value"})
        Settings().create_json_panel("Demo", config, filename=None, data=data)

    with pytest.raises(
        ValueError, match="One setting are missing the \"type\" element"
    ):
        data = json.dumps([{"key": "value"}])
        Settings().create_json_panel("Demo", config, filename=None, data=data)

    with pytest.raises(
        ValueError, match="No class registered to handle the <testunknown> type"
    ):
        data = json.dumps([{"type": "testunknown"}])
        Settings().create_json_panel("Demo", config, filename=None, data=data)


@pytest.mark.parametrize("stored, typed, expected", [
    # a float stays a float, also when its text has no "."
    ("0.1", "0.00001", "1e-05"),
    ("1e-05", "2.5", "2.5"),
    ("1e+20", "2.5", "2.5"),
    ("nan", "2.5", "2.5"),
    ("1.5", "2", "2.0"),
    # an integer stays an integer
    ("10", "20", "20"),
    ("10", "3.5", "10"),
    ("", "5", "5"),
    # not a number
    ("1e-05", "abc", "1e-05"),
])
def test_setting_numeric_keeps_type(stored, typed, expected):
    """https://github.com/kivy/kivy/issues/9095"""
    from kivy.core.window import Window
    from kivy.uix.settings import SettingNumeric

    config = ConfigParser()
    config.setdefaults("section", {"key": stored})
    panel = Settings().create_json_panel(
        "Demo",
        config,
        data=json.dumps([{
            "type": "numeric", "title": "Title",
            "section": "section", "key": "key",
        }]),
    )
    setting = next(
        w for w in panel.walk(restrict=True) if isinstance(w, SettingNumeric)
    )
    setting.dispatch("on_release")
    popup = setting.popup
    try:
        setting.textinput.text = typed
        setting.textinput.dispatch("on_text_validate")
    finally:
        popup.dismiss(animation=False)
        Window.remove_widget(popup)

    assert setting.value == config.get("section", "key") == expected


def test_settings_sidebar_destructor_does_not_collide():
    """A sidebar row must not reuse its panel's widget uid.

    https://github.com/kivy/kivy/issues/9381
    """
    config = ConfigParser()
    settings = SettingsWithSidebar()
    settings.add_json_panel(
        "Demo",
        config,
        data=json.dumps([{"type": "title", "title": "Section"}]),
    )

    labels = [
        child for child in settings.interface.menu.buttons_layout.children
        if child.__class__.__name__ == "SettingSidebarLabel"
    ]
    assert len(labels) == 1
    label = labels[0]
    panel = settings.interface.content.panels[label.panel_uid]
    assert label.panel_uid == panel.uid
    assert label.uid != panel.uid
    # KV may already have done this. Touch both so each destructor is registered.
    label.proxy_ref
    panel.proxy_ref

    unraisable = []
    previous_hook = sys.unraisablehook

    def _hook(arg):
        unraisable.append(arg)

    sys.unraisablehook = _hook
    try:
        del settings, labels, label, panel
        gc.collect()
    finally:
        sys.unraisablehook = previous_hook

    key_errors = [
        item.exc_value for item in unraisable
        if isinstance(item.exc_value, KeyError)
    ]
    assert key_errors == []


def test_setting_boolean_switch_follows_and_sets_value():
    from kivy.uix.settings import SettingBoolean
    from kivy.uix.switch import Switch

    config = ConfigParser()
    config.setdefaults("section", {"flag": "1"})
    settings = Settings()
    panel = settings.create_json_panel(
        "Demo",
        config,
        data=json.dumps([{
            "type": "bool", "title": "Flag",
            "section": "section", "key": "flag",
        }]),
    )
    setting = next(
        w for w in panel.walk(restrict=True) if isinstance(w, SettingBoolean)
    )
    switch = next(
        w for w in setting.walk(restrict=True) if isinstance(w, Switch)
    )
    assert switch.activated is True

    switch.activated = False
    assert setting.value == "0"
    assert config.get("section", "flag") == "0"

    setting.value = "1"
    assert switch.activated is True


def _tap(widget):
    from kivy.base import EventLoop
    from kivy.tests.common import UnitTestTouch

    # let the layouts place the widget first
    for _ in range(5):
        EventLoop.idle()
    touch = UnitTestTouch(*widget.to_window(*widget.center))
    touch.touch_down()
    touch.touch_up()


@pytest.fixture
def open_setting_popup():
    """Tap a setting. Return the setting, the config and the popup buttons."""
    from kivy.core.window import Window
    from kivy.uix.button import Button
    from kivy.uix.settings import SettingItem

    def open_popup(setting_type, value, **options):
        config = ConfigParser()
        config.setdefaults("section", {"key": value})
        panel = Settings().create_json_panel(
            "Demo",
            config,
            data=json.dumps([{
                "type": setting_type, "title": "Title",
                "section": "section", "key": "key", **options,
            }]),
        )
        Window.add_widget(panel)
        setting = next(
            w for w in panel.walk(restrict=True) if isinstance(w, SettingItem)
        )
        _tap(setting)
        assert setting.popup.parent is Window
        buttons = {
            w.text: w for w in setting.popup.walk(restrict=True)
            if isinstance(w, Button)
        }
        return setting, config, buttons

    yield open_popup
    for child in Window.children[:]:
        Window.remove_widget(child)


@pytest.mark.parametrize("action, stored", [
    ("Ok", "25"), ("Enter", "25"), ("Cancel", "1"),
])
@pytest.mark.parametrize("setting_type", ["string", "numeric"])
def test_setting_text_popup(
        open_setting_popup, setting_type, action, stored):
    setting, config, buttons = open_setting_popup(setting_type, "1")
    setting.textinput.text = "25"

    if action == "Enter":
        setting.textinput.focus = True
        setting.textinput.keyboard_on_key_down(None, (13, "enter"), None, [])
    else:
        _tap(buttons[action])

    assert setting.popup is None
    assert setting.value == config.get("section", "key") == stored


@pytest.mark.parametrize("action", ["Ok", "Cancel"])
def test_setting_path_popup(open_setting_popup, action, tmp_path):
    old, new = str(tmp_path), str(tmp_path / "file.txt")
    setting, config, buttons = open_setting_popup("path", old)
    setting.textinput.selection = [new]

    _tap(buttons[action])

    stored = os.path.realpath(new) if action == "Ok" else old
    assert setting.popup is None
    assert setting.value == config.get("section", "key") == stored


@pytest.mark.parametrize("action", ["Ok", "Cancel"])
def test_setting_color_popup(open_setting_popup, action):
    setting, config, buttons = open_setting_popup("color", "#ffffffff")
    setting.colorpicker.color = (1, 0, 0, 1)

    _tap(buttons[action])

    stored = "#ff0000ff" if action == "Ok" else "#ffffffff"
    assert setting.popup is None
    assert setting.value == config.get("section", "key") == stored


@pytest.mark.parametrize("button, stored", [("b", "b"), ("Cancel", "a")])
def test_setting_options_popup(open_setting_popup, button, stored):
    setting, config, buttons = open_setting_popup(
        "options", "a", options=["a", "b"])

    _tap(buttons[button])

    assert setting.value == config.get("section", "key") == stored
