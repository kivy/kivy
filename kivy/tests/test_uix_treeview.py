'''
TreeView tests
==============
'''

import pytest

from kivy.uix.treeview import TreeView, TreeViewLabel


@pytest.mark.parametrize('selected,removed,keeps_selection', [
    ('child', 'child', False),
    ('child', 'parent', False),
    ('grandchild', 'parent', False),
    ('parent', 'child', True),
    ('child', 'other', True),
])
def test_remove_node_with_selection(selected, removed, keeps_selection):
    tree = TreeView()
    nodes = {'parent': tree.add_node(TreeViewLabel()),
             'other': tree.add_node(TreeViewLabel())}
    nodes['child'] = tree.add_node(TreeViewLabel(), nodes['parent'])
    nodes['grandchild'] = tree.add_node(TreeViewLabel(), nodes['child'])

    tree.select_node(nodes[selected])
    tree.remove_node(nodes[removed])

    assert nodes[selected].is_selected is keeps_selection
    assert tree.selected_node is (nodes[selected] if keeps_selection else None)
