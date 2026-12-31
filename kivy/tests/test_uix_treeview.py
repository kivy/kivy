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


def test_remove_node_with_overridden_deselect_node():
    # CompoundSelectionBehavior.deselect_node takes the node
    class SelectableTreeView(TreeView):
        def deselect_node(self, node):
            super().deselect_node()

    tree = SelectableTreeView()
    node = tree.add_node(TreeViewLabel())
    tree.select_node(node)
    tree.remove_node(node)

    assert not node.is_selected
    assert tree.selected_node is None


@pytest.mark.parametrize('removed', ['parent', 'child'])
def test_remove_selected_node_that_is_falsy(removed):
    class EmptyNode(TreeViewLabel):
        def __len__(self):
            return 0

    tree = TreeView()
    nodes = {'parent': tree.add_node(TreeViewLabel())}
    nodes['child'] = tree.add_node(EmptyNode(), nodes['parent'])
    tree.select_node(nodes['child'])
    tree.remove_node(nodes[removed])

    assert not nodes['child'].is_selected
    assert tree.selected_node is None
