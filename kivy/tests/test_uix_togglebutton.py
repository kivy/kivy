"""
ToggleButton tests
==================
"""

import pytest

from kivy.tests.common import GraphicUnitTest, UnitTestTouch
from kivy.uix.actionbar import ActionToggleButton
from kivy.uix.behaviors import ToggleButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.togglebutton import ToggleButton


class ToggleButtonImagesTest(GraphicUnitTest):
    """The background images follow `activated`, never `pressed`."""

    framecount = 0

    widget_classes = (ToggleButton, ActionToggleButton)

    def setUp(self):
        super().setUp()
        ToggleButtonBehavior._toggle_groups.clear()

    def make_button(self, cls, **kwargs):
        btn = cls(size_hint=(None, None), size=(100, 100), **kwargs)
        # Four different names: some styles use one image for two states.
        btn.background_normal = "normal"
        btn.background_down = "down"
        btn.background_disabled_normal = "disabled_normal"
        btn.background_disabled_down = "disabled_down"
        return btn

    def show(self, *buttons):
        self.clear_window_and_event_loop()
        root = FloatLayout()
        for btn in buttons:
            root.add_widget(btn)
        self.render(root)
        # ActionToggleButton sets its own width
        for i, btn in enumerate(buttons):
            btn.size = (100, 100)
            btn.pos = (i * 100, 0)

    def assert_images(self, btn, activated):
        assert btn.activated is activated
        suffix = "down" if activated else "normal"
        assert btn.state_image == suffix
        assert btn.disabled_image == f"disabled_{suffix}"

    def test_click_on_activated_without_no_selection(self):
        """A click that cannot deactivate the button keeps its images."""
        for cls in self.widget_classes:
            with self.subTest(cls=cls.__name__):
                options = {"group": cls.__name__, "allow_no_selection": False}
                btn1 = self.make_button(cls, activated=True, **options)
                btn2 = self.make_button(cls, **options)
                self.show(btn1, btn2)
                self.assert_images(btn1, True)

                touch = UnitTestTouch(50, 50)
                touch.touch_down()
                assert btn1.pressed
                self.assert_images(btn1, True)
                touch.touch_up()
                assert not btn1.pressed
                self.assert_images(btn1, True)

                # Selecting the other button still updates both
                touch = UnitTestTouch(150, 50)
                touch.touch_down()
                touch.touch_up()
                self.assert_images(btn1, False)
                self.assert_images(btn2, True)

    def test_images_follow_activated_while_pressed(self):
        """`toggle_on` decides when a click changes the images."""
        for cls in self.widget_classes:
            for toggle_on in ("press", "release"):
                with self.subTest(cls=cls.__name__, toggle_on=toggle_on):
                    btn = self.make_button(cls, toggle_on=toggle_on)
                    self.show(btn)
                    for activated in (True, False):
                        touch = UnitTestTouch(50, 50)
                        touch.touch_down()
                        assert btn.pressed
                        self.assert_images(
                            btn, activated == (toggle_on == "press"))
                        touch.touch_up()
                        self.assert_images(btn, activated)

    def test_cancelled_touch_keeps_images(self):
        """Dragging off an activated button does not change its images."""
        btn = self.make_button(ToggleButton, activated=True)
        self.show(btn)
        touch = UnitTestTouch(50, 50)
        touch.touch_down()
        touch.touch_move(250, 250)
        assert not btn.pressed
        self.assert_images(btn, True)
        touch.touch_up()
        self.assert_images(btn, True)


if __name__ == "__main__":
    pytest.main([__file__])
