"""
Button tests
============
"""

import pytest

from kivy.graphics import BorderImage, Rectangle
from kivy.lang import Builder
from kivy.tests.common import GraphicUnitTest
from kivy.uix.actionbar import ActionButton, ActionToggleButton
from kivy.uix.bubble import BubbleButton
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.tabbedpanel import TabbedPanelHeader
from kivy.uix.togglebutton import ToggleButton


class ButtonCanvasTest(GraphicUnitTest):
    framecount = 0

    widget_classes = (
        Button,
        ToggleButton,
        ActionButton,
        ActionToggleButton,
        BubbleButton,
        Spinner,
        SpinnerOption,
        TabbedPanelHeader,
    )

    def test_text_drawn_once_above_background(self):
        """The canvas of the Label rule is not added to the Button canvas."""
        for cls in self.widget_classes:
            with self.subTest(cls=cls.__name__):
                btn = cls(text="text")
                btn.texture_update()
                Builder.sync()
                assert btn.texture is not None

                drawn = [
                    "text" if instruction.texture is btn.texture else "image"
                    for instruction in btn.canvas.children
                    if isinstance(instruction, (BorderImage, Rectangle))
                ]
                assert drawn == ["image", "text"]


if __name__ == "__main__":
    pytest.main([__file__])
