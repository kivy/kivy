import pytest


@pytest.fixture
def panel(kivy_clock):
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


@pytest.mark.parametrize("do_scroll", [False, True])
@pytest.mark.parametrize("case", ["content", "removed by handler", "empty"])
def test_switch_to_do_scroll(
        panel, kivy_clock, monkeypatch, case, do_scroll):
    """The tab strip scrolls to the tab, also if the tab has no content."""
    panel.size = (400, 300)
    kivy_clock.tick()  # lay out the tab strip
    scrolled = []
    monkeypatch.setattr(
        panel._tab_strip.parent, "scroll_to", scrolled.append)
    second = panel.tab_list[0]
    if case == "empty":
        second.content = None
    elif case == "removed by handler":
        panel.bind(current_tab=lambda _, tab: _set_content(tab, None))

    panel.switch_to(second, do_scroll=do_scroll)

    assert _shown(panel) == (["second"] if case == "content" else [])
    assert scrolled == ([second] if do_scroll else [])


@pytest.mark.parametrize("empty", [False, True])
def test_switch_to_do_scroll_before_layout(panel, empty):
    second = panel.tab_list[0]
    if empty:
        second.content = None

    panel.switch_to(second, do_scroll=True)

    assert panel.current_tab is second
    assert _shown(panel) == ([] if empty else ["second"])


def test_switch_to_another_tab_in_on_current_tab(panel):
    second, first = panel.tab_list

    def go_back(_, tab):
        if tab is second:
            panel.switch_to(first)

    panel.bind(current_tab=go_back)

    panel.switch_to(second)

    assert panel.current_tab is first
    assert _shown(panel) == ["first"]
