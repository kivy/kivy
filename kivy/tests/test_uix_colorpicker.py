"""
Color Wheel and Color Picker Tests
==================================
"""

from textwrap import dedent

from kivy.lang import Builder
from kivy.tests.common import GraphicUnitTest, UTMotionEvent
from kivy.uix.colorpicker import ColorWheel, ColorPicker


class ColorWheelTest(GraphicUnitTest):
    def test_render(self):
        color_wheel = ColorWheel()
        self.render(color_wheel)

    def test_clicks(self):
        color_wheel = ColorWheel()

        # ColorPicker has a stated default colour (opaque white).
        # ColorWheel has a different default Color (transparent black).
        self.assertEqual(color_wheel.color, [0, 0, 0, 0])

        # Click on corner of widget
        pos = (color_wheel.pos[0], color_wheel.pos[1])
        touch = UTMotionEvent(
            "unittest",
            1,
            {
                "x": pos[0],
                "y": pos[1],
            },
        )
        touch.grab_current = color_wheel
        touch.pos = pos

        color_wheel.on_touch_down(touch)
        color_wheel.on_touch_up(touch)

        # Too far from the center. No effect.
        self.assertEqual(color_wheel.color, [0, 0, 0, 0])

        pos = (
            color_wheel.pos[0] + color_wheel.size[0] / 2,
            color_wheel.pos[1] + color_wheel.size[1] / 4,
        )
        # Click in middle, half-the-radius up.
        touch = UTMotionEvent(
            "unittest",
            1,
            {"x": pos[0], "y": pos[1]},
        )
        touch.grab_current = color_wheel
        touch.pos = pos

        color_wheel.on_touch_down(touch)
        color_wheel.on_touch_up(touch)

        self.assertEqual(color_wheel.color, [0.75, 0.5, 1, 1])


class ColorPickerTest(GraphicUnitTest):
    def test_render(self):
        color_picker = ColorPicker()
        self.render(color_picker)

    def test_set_colour(self):
        color_picker = ColorPicker()
        # ColorPicker has a stated default colour (opaque white).
        # ColorWheel has a different default Color (transparent black).
        self.assertEqual(color_picker.color, [1, 1, 1, 1])

        # Set without alpha
        color_picker.set_color((0.5, 0.6, 0.7))
        self.assertEqual(color_picker.color, [0.5, 0.6, 0.7, 1])

        # Set with alpha
        color_picker.set_color((0.5, 0.6, 0.7, 0.8))
        self.assertEqual(color_picker.color, [0.5, 0.6, 0.7, 0.8])

    def test_set_hsv(self):
        color_picker = ColorPicker(hsv=(0, 1, 1))
        self.assertEqual(color_picker.color, [1, 0, 0, 1])

        color_picker.hsv = 0.5, 1, 0.5
        self.assertEqual(color_picker.color, [0, 0.5, 0.5, 1])
        self.assertEqual(tuple(color_picker.hsv), (0.5, 1, 0.5))

    def test_set_before_first_frame(self):
        # Building the widgets schedules an update from the input fields.
        for name, value in (('hex_color', '#40302010'),
                            ('hsv', (0.7, 0.6, 0.5))):
            color_picker = ColorPicker()
            setattr(color_picker, name, value)
            color = list(color_picker.color)
            self.assertNotEqual(color, [1, 1, 1, 1])
            self.advance_frames(3)
            self.assertEqual(color_picker.color, color)

    def test_empty_value_in_kv(self):
        # A rule may give no color until another widget has one.
        for name, empty, value, color in (
                ('hex_color', '', '#ff0000ff', [1, 0, 0, 1]),
                ('hsv', [], [0, 1, 1], [1, 0, 0, 1])):
            root = Builder.load_string(dedent('''
                BoxLayout:
                    sel_{0}: {1!r}
                    ColorPicker:
                        {0}: root.sel_{0}
                ''').format(name, empty))
            color_picker = root.children[0]
            self.assertEqual(color_picker.color, [1, 1, 1, 1])
            setattr(root, 'sel_' + name, value)
            self.assertEqual(color_picker.color, color)

    def test_short_hex_color(self):
        color_picker = ColorPicker()
        color_picker.hex_color = '#f80'
        self.assertEqual(color_picker.hex_color, '#ff8800ff')

    def test_malformed_hex_color(self):
        color_picker = ColorPicker()
        with self.assertRaises(ValueError):
            color_picker.hex_color = '#fffff'
        self.assertEqual(color_picker.color, [1, 1, 1, 1])

    def test_set_hsv_in_hsv_handler(self):
        color_picker = ColorPicker()
        color_picker.bind(
            hsv=lambda o, v: setattr(o, 'hsv', (v[0], v[1], 1)))
        color_picker.color = 0.2, 0.4, 0.6, 1
        self.assertAlmostEqual(color_picker.hsv[2], 1)

    def test_linked_hsv(self):
        pickers = ColorPicker(), ColorPicker()
        pickers[0].bind(hsv=pickers[1].setter('hsv'))
        pickers[1].bind(hsv=pickers[0].setter('hsv'))
        pickers[0].color = 0.2, 0.4, 0.6, 1
        for x in range(3):
            self.assertAlmostEqual(pickers[1].color[x], pickers[0].color[x])
