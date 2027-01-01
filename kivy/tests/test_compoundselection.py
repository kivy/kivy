import pytest

from kivy.uix.behaviors import CompoundSelectionBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label


class SelectableBox(CompoundSelectionBehavior, BoxLayout):

    def goto_node(self, key, last_node, last_node_idx):
        '''Goes to the first node whose text starts with what was typed.'''
        for i, node in enumerate(self.get_selectable_nodes()):
            if node.text.startswith(key):
                return node, i
        return last_node, last_node_idx


@pytest.fixture
def box():
    box = SelectableBox(keyboard_select=True)
    # typing goes on from the first widget until something is selected
    for text in ('start', '1', '55', '5', '+'):
        box.add_widget(Label(text=text))
    return box


def tap(box, key):
    box.select_with_key_down(None, (0, key), None, [])
    return box.select_with_key_up(None, (0, key))


def selected(box):
    return [node.text for node in box.selected_nodes]


@pytest.mark.parametrize('five', ['5', 'numpad5'])
def test_typing_a_digit_twice(box, five):
    assert tap(box, five) is True
    assert selected(box) == ['5']
    assert tap(box, five) is True
    assert selected(box) == ['55']


@pytest.mark.parametrize('one', ['1', 'numpad1'])
def test_digit_works_again_after_the_timeout(box, one):
    box.text_entry_timeout = -1
    tap(box, one)
    assert selected(box) == ['1']
    tap(box, '5')
    tap(box, one)
    assert selected(box) == ['1']


def test_holding_a_numpad_key_types_it_once(box):
    for _ in range(3):
        box.select_with_key_down(None, (0, 'numpadadd'), None, [])
    assert box._word_filter == '+'
    assert selected(box) == ['+']
    assert box.select_with_key_up(None, (0, 'numpadadd')) is True
    assert box._key_list == []
