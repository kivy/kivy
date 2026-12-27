from kivy.uix.scatterlayout import ScatterPlaneLayout
from kivy.uix.widget import Widget


def test_scatter_plane_layout_sizes_and_manages_children():
    layout = ScatterPlaneLayout(size=(320, 180))
    child = Widget(size_hint=(0.5, 1), pos_hint={"right": 1})
    layout.add_widget(child)

    assert child.parent is layout.content
    layout.content.do_layout()
    assert child.size == [160, 180]
    assert child.pos == [160, 0]
    layout.size = (240, 160)
    layout.content.do_layout()
    assert child.size == [120, 160]
    assert child.pos == [120, 0]

    layout.remove_widget(child)
    assert child.parent is None
    layout.add_widget(child)
    layout.clear_widgets()
    assert layout.content.children == []
    assert layout.children == [layout.content]


def test_scatter_plane_layout_remains_unbounded():
    layout = ScatterPlaneLayout(size=(100, 100))
    assert layout.collide_point(-200, -200)
    assert not layout.auto_bring_to_front
