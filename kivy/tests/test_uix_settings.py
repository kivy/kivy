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
        # without a config, the value of the setting is None
        config = None
        if value is not None:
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


def _bind_property(config, **kwargs):
    """Return an object with a ConfigParserProperty for the setting."""
    from kivy.event import EventDispatcher
    from kivy.properties import ConfigParserProperty

    class Bound(EventDispatcher):
        prop = ConfigParserProperty(None, "section", "key", config, **kwargs)

    bound = Bound()
    # the property is linked to the config when it is first used
    assert bound.prop is not None
    return bound


@pytest.mark.parametrize("stored", ["100", "200"])
@pytest.mark.parametrize("setting_type", ["string", "numeric"])
def test_setting_shows_errorvalue_of_property(
        open_setting_popup, setting_type, stored):
    """The setting shows the value of the config, not a rejected one.

    https://github.com/kivy/kivy/issues/5683
    """
    setting, config, buttons = open_setting_popup(setting_type, stored)
    bound = _bind_property(
        config, val_type=int, verify=lambda x: x >= 100, errorvalue=100)
    setting.textinput.text = "5"

    _tap(buttons["Ok"])

    assert bound.prop == 100
    assert setting.value == config.get("section", "key") == "100"
    texts = [getattr(w, "text", None) for w in setting.walk(restrict=True)]
    assert "100" in texts and "5" not in texts


@pytest.mark.parametrize("verify, activated, stored", [
    (lambda x: True, True, "True"), (lambda x: not x, False, "0"),
])
def test_setting_boolean_with_property(verify, activated, stored):
    from kivy.uix.switch import Switch

    config = ConfigParser()
    config.setdefaults("section", {"key": "0"})
    bound = _bind_property(
        config, val_type=lambda x: x in ("1", "True", True), verify=verify,
        errorvalue=0)
    config.set("section", "key", "0")
    panel = Settings().create_json_panel(
        "Demo", config, data=json.dumps([{
            "type": "bool", "title": "Title",
            "section": "section", "key": "key",
        }]))
    switch = next(
        w for w in panel.walk(restrict=True) if isinstance(w, Switch))

    switch.activated = True

    assert switch.activated is activated
    assert bool(bound.prop) is activated
    assert config.get("section", "key") == stored


def _create_boolean(config, **options):
    """Return the settings and the switch of a new panel."""
    from kivy.uix.switch import Switch

    settings = Settings()
    changes = []
    settings.bind(
        on_config_change=lambda settings, config, *args: changes.append(args))
    panel = settings.create_json_panel(
        "Demo", config, data=json.dumps([{
            "type": "bool", "title": "Title",
            "section": "section", "key": "key", **options,
        }]))
    switch = next(
        w for w in panel.walk(restrict=True) if isinstance(w, Switch))
    return settings, switch, changes


@pytest.mark.parametrize("stored, values, activated", [
    ("True", ["0", "1"], True),
    ("False", ["0", "1"], False),
    ("1", ["False", "True"], True),
    ("0", ["False", "True"], False),
    ("1", ["no", "yes"], True),
    ("True", ["1", "0"], False),
    ("False", ["1", "0"], True),
    # no value has the same meaning
    ("1", ["0", "auto"], False),
    ("other", ["0", "1"], False),
])
def test_setting_boolean_shows_same_meaning(stored, values, activated):
    config = ConfigParser()
    config.setdefaults("section", {"key": stored})

    settings, switch, changes = _create_boolean(config, values=values)

    assert switch.activated is activated
    # the config is only changed by the user
    assert config.get("section", "key") == stored
    assert changes == []

    switch.activated = not activated

    assert config.get("section", "key") == values[not activated]
    assert changes == [("section", "key", values[not activated])]


@pytest.mark.parametrize("values", [["0", "1"], ["False", "True"]])
def test_setting_boolean_with_bool_property(values):
    config = ConfigParser()
    config.setdefaults("section", {"key": ""})
    bound = _bind_property(config, val_type=bool)
    assert bound.prop is False
    settings, switch, changes = _create_boolean(config, values=values)

    switch.activated = True

    assert bound.prop is True
    assert switch.activated is True
    assert config.get("section", "key") == "1"
    assert changes == [("section", "key", values[1])]
    # a new panel shows the same state
    assert _create_boolean(config, values=values)[1].activated is True


def test_setting_options_keeps_an_option(open_setting_popup):
    """The property stores 'True', which is not one of the options."""
    setting, config, buttons = open_setting_popup(
        "options", "No", options=["No", "Yes"])
    bound = _bind_property(
        config, val_type=lambda x: x in ("Yes", "True", True))

    _tap(buttons["Yes"])

    assert bound.prop is True
    assert config.get("section", "key") == "True"
    assert setting.value == "Yes"


@pytest.mark.parametrize("errorvalue, shown", [
    ("white", "#ff0000ff"), ("#fff", "#ff0000ff"), ("#00ff00", "#00ff00"),
    ("#00ff00ff", "#00ff00ff"),
])
def test_setting_color_shows_only_hex_colors(
        open_setting_popup, errorvalue, shown):
    from kivy.base import EventLoop

    setting, config, _ = open_setting_popup("color", "#ffffffff")
    bound = _bind_property(
        config, val_type=str, verify=lambda x: x in ("#ffffffff", errorvalue),
        errorvalue=errorvalue)

    setting.value = "#ff0000ff"
    # the color of the row is updated in the next frame
    EventLoop.idle()

    assert bound.prop == config.get("section", "key") == errorvalue
    assert setting.value == shown


@pytest.mark.parametrize("value, val_type, errorvalue, entered, stored", [
    ("200", int, 100.0, "150", "150"),
    ("200.0", float, 100, "150.5", "150.5"),
])
def test_setting_numeric_keeps_its_type(
        open_setting_popup, value, val_type, errorvalue, entered, stored):
    setting, config, buttons = open_setting_popup("numeric", value)
    bound = _bind_property(
        config, val_type=val_type, verify=lambda x: x >= 100,
        errorvalue=errorvalue)
    setting.textinput.text = "5"
    _tap(buttons["Ok"])
    assert setting.value == str(errorvalue)

    # the errorvalue has another type, but valid values are still accepted
    _tap(setting)
    setting.textinput.text = entered
    setting.textinput.dispatch("on_text_validate")

    assert bound.prop == val_type(entered)
    assert setting.value == config.get("section", "key") == stored


def test_setting_of_panel_with_own_storage():
    """A panel without a config can save the value later."""
    from kivy.uix.settings import SettingsPanel, SettingString

    class SlowPanel(SettingsPanel):
        saved = []

        def get_value(self, section, key):
            return "old"

        def set_value(self, section, key, value):
            self.saved.append(value)

    panel = SlowPanel()
    setting = SettingString(panel=panel, section="section", key="key")
    panel.saved.clear()

    setting.value = "new"

    assert setting.value == "new"
    assert panel.saved == ["new"]


@pytest.mark.parametrize("remove", [
    lambda config: config.remove_option("section", "key"),
    lambda config: config.remove_section("section"),
])
def test_setting_removed_in_on_config_change(remove):
    from kivy.uix.settings import SettingString

    config = ConfigParser()
    config.setdefaults("section", {"key": "old"})
    settings = Settings()
    settings.bind(
        on_config_change=lambda settings, config, *args: remove(config))
    panel = settings.create_json_panel(
        "Demo", config, data=json.dumps([{
            "type": "string", "title": "Title",
            "section": "section", "key": "key",
        }]))
    setting = next(
        w for w in panel.walk(restrict=True) if isinstance(w, SettingString))

    setting.value = "new"

    assert setting.value == "new"


@pytest.mark.parametrize("action", ["Ok", "Cancel"])
def test_setting_path_popup(open_setting_popup, action, tmp_path):
    old, new = str(tmp_path), str(tmp_path / "file.txt")
    setting, config, buttons = open_setting_popup("path", old)
    setting.textinput.selection = [new]

    _tap(buttons[action])

    stored = os.path.realpath(new) if action == "Ok" else old
    assert setting.popup is None
    assert setting.value == config.get("section", "key") == stored


def _missing_drive():
    return next(
        drive for drive in map("{}:\\".format, "ZYXWVUTSRQPONMLKJIHGFEDCBA")
        if not os.path.exists(drive))


@pytest.mark.parametrize("case", [
    "existing file", "missing folder", "missing relative path",
    "missing folder in home", "empty", "no value",
    pytest.param("missing drive", marks=pytest.mark.skipif(
        sys.platform != "win32", reason="only Windows has drives")),
])
def test_setting_path_popup_initial_path(
        open_setting_popup, tmp_path, monkeypatch, case):
    """The filechooser starts at a path which exists.

    https://github.com/kivy/kivy/issues/6663
    """
    file = tmp_path / "file.txt"
    file.touch()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    if case == "existing file":
        value, expected = str(file), str(file)
    elif case == "missing folder":
        value = str(tmp_path / "missing" / "missing.txt")
        expected = str(tmp_path)
    elif case == "missing relative path":
        value, expected = os.path.join("missing", "a.txt"), os.getcwd()
    elif case == "missing folder in home":
        value, expected = os.path.join("~", "missing"), str(tmp_path)
    elif case == "empty":
        value, expected = "", os.getcwd()
    elif case == "no value":
        value, expected = None, os.getcwd()
    else:
        value, expected = _missing_drive() + "folder", os.getcwd()

    setting, config, buttons = open_setting_popup("path", value)
    # the setting is only changed if another path is selected
    _tap(buttons["Ok"])

    assert setting.textinput.path == expected
    assert setting.popup is None
    assert setting.value == value
    if config is not None:
        assert config.get("section", "key") == value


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
