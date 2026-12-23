import pytest


@pytest.fixture
def panel():
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem

    panel = TabbedPanel(do_default_tab=False)
    for text in ("first", "second"):
        item = TabbedPanelItem(text=text)
        item.add_widget(Label(text=text))
        panel.add_widget(item)
    first = panel.tab_list[-1]
    panel.switch_to(first)
    assert _shown(panel) == ["first"]
    return panel


def _shown(panel):
    return [widget.text for widget in panel.content.children]


def _set_content(tab, widget):
    tab.content = widget


def _replace_child(tab, widget):
    tab.clear_widgets()
    tab.add_widget(widget)


@pytest.mark.parametrize("change", [_set_content, _replace_child])
def test_content_changed_in_on_current_tab(panel, change):
    """https://github.com/kivy/kivy/issues/7221"""
    from kivy.uix.label import Label

    panel.bind(current_tab=lambda _, tab: change(tab, Label(text="new")))

    panel.switch_to(panel.tab_list[0])

    assert _shown(panel) == ["new"]


def test_content_removed_in_on_current_tab(panel):
    panel.bind(current_tab=lambda _, tab: _set_content(tab, None))

    panel.switch_to(panel.tab_list[0])

    assert _shown(panel) == []
