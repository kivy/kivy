import gc
from textwrap import dedent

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


@pytest.mark.parametrize("by_id", [False, True])
def test_set_current_tab(panel, by_id):
    """https://github.com/kivy/kivy/issues/7522"""
    second, first = panel.tab_list
    changes = []
    panel.bind(current_tab=lambda _, tab: changes.append(tab))

    panel.current_tab = second.proxy_ref if by_id else second

    assert panel.current_tab is second
    assert _shown(panel) == ["second"]
    assert second.activated and not first.activated
    assert changes == [second]


@pytest.mark.parametrize("do_default_tab", [False, True])
def test_set_current_tab_before_first_frame(kivy_clock, do_default_tab):
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem

    panel = TabbedPanel(do_default_tab=do_default_tab)
    for text in ("first", "second"):
        item = TabbedPanelItem(text=text)
        item.add_widget(Label(text=text))
        panel.add_widget(item)
    second = panel.tab_list[0]
    panel.current_tab = second
    changes = []
    second.bind(activated=lambda _, value: changes.append(value))

    kivy_clock.tick()

    assert panel.current_tab is second
    assert _shown(panel) == ["second"]
    assert changes == []


@pytest.mark.parametrize("do_default_tab", [False, True])
def test_current_tab_in_kv_child_rule(kivy_clock, do_default_tab):
    from kivy.lang import Builder

    root = Builder.load_string(dedent(f"""
        FloatLayout:
            TabbedPanel:
                do_default_tab: {do_default_tab}
                current_tab: second
                TabbedPanelItem:
                    text: "first"
                    Label:
                        text: "first"
                TabbedPanelItem:
                    id: second
                    text: "second"
                    Label:
                        text: "second"
    """))
    panel = root.children[0]

    kivy_clock.tick()

    assert panel.current_tab is root.ids.second.__self__
    assert _shown(panel) == ["second"]


@pytest.mark.parametrize("do_default_tab", [False, True])
def test_current_tab_in_kv_class_rule(kivy_clock, do_default_tab):
    from kivy.lang import Builder
    from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem

    class CurrentTabPanel(TabbedPanel):
        pass

    filename = "test_current_tab_in_kv_class_rule.kv"
    Builder.load_string(dedent("""
        <CurrentTabPanel>:
            current_tab: second
            TabbedPanelItem:
                text: "first"
                Label:
                    text: "first"
            TabbedPanelItem:
                id: second
                text: "second"
                Label:
                    text: "second"
    """), filename=filename)
    try:
        panel = CurrentTabPanel(do_default_tab=do_default_tab,
                                default_tab_cls=TabbedPanelItem)
    finally:
        Builder.unload_file(filename)
    second = panel.ids.second.__self__

    assert panel.current_tab is second
    assert _shown(panel) == ["second"]

    kivy_clock.tick()

    assert panel.current_tab is second
    assert _shown(panel) == ["second"]
    assert [tab for tab in panel.tab_list if tab.activated] == [second]


@pytest.mark.parametrize("target", ["one", "two"])
@pytest.mark.parametrize("do_default_tab", [False, True])
def test_current_tab_in_kv_with_header_content(
        kivy_clock, do_default_tab, target):
    from kivy.lang import Builder

    root = Builder.load_string(dedent(f"""
        #:import Label kivy.uix.label.Label
        FloatLayout:
            TabbedPanel:
                do_default_tab: {do_default_tab}
                current_tab: {target}
                TabbedPanelHeader:
                    id: one
                    content: Label(text="one")
                TabbedPanelHeader:
                    id: two
                    content: Label(text="two")
    """))
    panel = root.children[0]

    kivy_clock.tick()

    assert panel.current_tab is root.ids[target].__self__
    assert _shown(panel) == [target]


@pytest.mark.parametrize("do_default_tab", [False, True])
def test_set_content_after_switch_to_before_first_frame(
        kivy_clock, do_default_tab):
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelHeader

    panel = TabbedPanel(do_default_tab=do_default_tab)
    tab = TabbedPanelHeader()
    panel.add_widget(tab)
    panel.switch_to(tab)
    tab.content = Label(text="content")

    kivy_clock.tick()

    assert panel.current_tab is tab
    assert _shown(panel) == ["content"]


def test_remove_current_tab_before_first_frame(panel, kivy_clock):
    second, first = panel.tab_list
    panel.current_tab = second
    panel.remove_widget(second)

    kivy_clock.tick()

    assert panel.current_tab is first
    assert _shown(panel) == ["first"]


def test_enable_default_tab_before_first_frame(kivy_clock):
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem

    panel = TabbedPanel(do_default_tab=False)
    first = TabbedPanelItem(text="first")
    first.add_widget(Label(text="first"))
    panel.add_widget(first)
    panel.default_tab = first
    panel.do_default_tab = True

    kivy_clock.tick()

    assert panel.current_tab is first
    assert first.activated
    assert _shown(panel) == ["first"]


def test_load_default_tab_content_on_first_frame(kivy_clock):
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanel

    panel = TabbedPanel()
    panel.default_tab_content = Label(text="default")
    assert _shown(panel) == []

    kivy_clock.tick()

    assert panel.current_tab is panel.default_tab
    assert _shown(panel) == ["default"]


def test_set_current_tab_to_same_tab(panel):
    first = panel.current_tab
    parents = []
    first.content.bind(parent=lambda _, parent: parents.append(parent))

    panel.current_tab = first.proxy_ref

    assert _shown(panel) == ["first"]
    assert parents == []


@pytest.mark.parametrize("value", [None, "content"])
def test_set_current_tab_to_invalid_value(panel, value):
    from kivy.uix.tabbedpanel import TabbedPanelException

    first = panel.current_tab
    if value == "content":
        value = panel.tab_list[0].content

    with pytest.raises(TabbedPanelException, match="current_tab"):
        panel.current_tab = value

    assert panel.current_tab is first
    assert first.activated
    assert _shown(panel) == ["first"]


def test_switch_to_another_tab_in_on_current_tab(panel):
    second, first = panel.tab_list

    def go_back(_, tab):
        if tab is second:
            panel.switch_to(first)

    panel.bind(current_tab=go_back)

    panel.switch_to(second)

    assert panel.current_tab is first
    assert _shown(panel) == ["first"]


def test_replace_content_of_tab_selected_by_id(panel):
    """The ids of a kv rule are weak proxies."""
    from kivy.uix.label import Label

    second = panel.tab_list[0]
    panel.switch_to(second.proxy_ref)
    assert _shown(panel) == ["second"]

    _replace_child(second, Label(text="new"))

    assert _shown(panel) == ["new"]


def test_switch_by_id_to_current_tab_with_new_content(panel):
    from kivy.uix.label import Label

    second = panel.tab_list[0]
    panel.switch_to(second)
    second.content = Label(text="new")

    panel.switch_to(second.proxy_ref)

    assert _shown(panel) == ["new"]


def test_remove_tab_selected_by_id_in_on_current_tab(panel):
    def close_second(_, tab):
        if tab.text == "second":
            panel.switch_to(panel.tab_list[-1])
            panel.remove_widget(tab)
            gc.collect()

    panel.bind(current_tab=close_second)

    # nothing but the panel keeps the second tab alive
    panel.switch_to(panel.tab_list[0].proxy_ref)

    assert [tab.text for tab in panel.tab_list] == ["first"]
    assert panel.current_tab.text == "first"
    assert _shown(panel) == ["first"]


def test_remove_other_tab_selected_by_id_in_on_current_tab(panel):
    from kivy.uix.tabbedpanel import TabbedPanelItem

    panel.add_widget(TabbedPanelItem(text="third"))

    def open_and_close_third(_, tab):
        if tab.text == "second":
            panel.switch_to(panel.tab_list[0].proxy_ref)
            panel.remove_widget(panel.tab_list[0])
            gc.collect()

    panel.bind(current_tab=open_and_close_third)

    panel.switch_to(panel.tab_list[1])

    assert [tab.text for tab in panel.tab_list] == ["second", "first"]


def test_switch_after_removing_tab_selected_by_id(panel):
    panel.switch_to(panel.tab_list[0].proxy_ref)
    panel.remove_widget(panel.tab_list[0])
    gc.collect()

    panel.switch_to(panel.tab_list[0])

    assert panel.current_tab.text == "first"
    assert _shown(panel) == ["first"]


def test_remove_default_tab_set_by_id(panel):
    """The panel refuses to remove its default tab."""
    first = panel.tab_list[-1]
    panel.default_tab = first.proxy_ref
    panel.do_default_tab = True
    panel.switch_to(panel.tab_list[0])
    panel.switch_to(first.proxy_ref)

    panel.remove_widget(panel.current_tab)
    panel.remove_widget(first.proxy_ref)

    assert [tab.text for tab in panel.tab_list] == ["second", "first"]


def test_replace_content_of_default_tab_set_by_id(panel):
    from kivy.uix.label import Label
    from kivy.uix.tabbedpanel import TabbedPanelItem

    tab = TabbedPanelItem(text="default")
    tab.add_widget(Label(text="default"))
    panel.default_tab = tab.proxy_ref
    panel.switch_to(panel.tab_list[0])
    # adds the default tab to the panel and selects it
    panel.do_default_tab = True
    assert _shown(panel) == ["default"]

    _replace_child(tab, Label(text="new"))

    assert _shown(panel) == ["new"]
