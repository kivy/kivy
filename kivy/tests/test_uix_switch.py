import time

from kivy.tests.common import GraphicUnitTest, UnitTestTouch


class SwitchTestCase(GraphicUnitTest):

    def make_switch(self, **kwargs):
        from kivy.uix.switch import Switch

        events = []

        class RecordingSwitch(Switch):
            def on_activated(self, instance, value):
                events.append(value)

        switch = RecordingSwitch(
            size_hint=(None, None), size=(200, 100), **kwargs)
        self.render(switch)
        del events[:]
        return switch, events

    def tap(self, switch):
        touch = UnitTestTouch(*switch.to_window(*switch.center))
        touch.touch_down()
        touch.touch_up()

    def drag(self, switch, dx):
        x, y = switch.to_window(*switch.center)
        touch = UnitTestTouch(x, y)
        touch.touch_down()
        touch.touch_move(x + dx, y)
        touch.touch_up()

    def settle(self):
        # let the 0.2 s knob animation finish
        end = time.perf_counter() + .5
        while time.perf_counter() < end:
            self.advance_frames(1)

    def test_active_is_renamed(self):
        from kivy.uix.switch import Switch

        properties = Switch().properties()
        self.assertNotIn('active', properties)
        self.assertIn('activated', properties)

    def test_tap_toggles_activated(self):
        switch, events = self.make_switch()
        self.assertFalse(switch.activated)

        self.tap(switch)
        self.assertTrue(switch.activated)
        self.assertEqual(events, [True])

        self.tap(switch)
        self.assertFalse(switch.activated)
        self.assertEqual(events, [True, False])

    def test_tap_on_disabled_switch_is_ignored(self):
        switch, events = self.make_switch(disabled=True)
        self.tap(switch)
        self.assertFalse(switch.activated)
        self.assertEqual(events, [])

    def test_set_activated_from_code(self):
        switch, events = self.make_switch()

        switch.activated = True
        self.assertEqual(events, [True])
        self.assertEqual(switch.active_norm_pos, 1)

        switch.activated = False
        self.assertEqual(events, [True, False])
        self.assertEqual(switch.active_norm_pos, 0)

    def test_activated_constructor_argument(self):
        switch, events = self.make_switch(activated=True)
        self.assertTrue(switch.activated)
        self.assertEqual(switch.active_norm_pos, 1)

    def test_drag_settles_from_knob_position(self):
        from kivy.metrics import sp

        switch, events = self.make_switch()
        self.drag(switch, sp(41) * .75)
        self.assertTrue(switch.activated)
        self.assertEqual(events, [True])
        self.assertEqual(switch.touch_distance, 0)
        # the knob starts where it was dropped, then animates to the end
        self.assertTrue(.5 < switch.active_norm_pos < 1)
        self.settle()
        self.assertEqual(switch.active_norm_pos, 1)

    def test_set_from_code_after_drag_moves_knob(self):
        # touch_distance was never reset on release, so the kv rule drew
        # the knob almost fully on after setting activated = False
        from kivy.metrics import sp

        switch, events = self.make_switch()
        self.drag(switch, sp(41) * .75)
        self.settle()
        self.assertTrue(switch.activated)

        switch.activated = False
        self.assertEqual(switch.active_norm_pos, 0)
        switch.activated = True
        self.assertEqual(switch.active_norm_pos, 1)

    def test_short_drag_settles_back(self):
        from kivy.metrics import sp

        switch, events = self.make_switch()
        self.drag(switch, sp(41) * .25)
        self.assertFalse(switch.activated)
        self.assertEqual(events, [])
        self.settle()
        self.assertEqual(switch.active_norm_pos, 0)
        self.assertEqual(switch.touch_distance, 0)

    def test_set_from_code_during_settle_animation(self):
        # the settle animation from a release must not override a state
        # set from code before it finishes
        from kivy.metrics import sp

        switch, events = self.make_switch()
        self.drag(switch, sp(41) * .75)
        self.assertTrue(switch.activated)

        switch.activated = False
        self.assertEqual(switch.active_norm_pos, 0)
        self.settle()
        self.assertEqual(switch.active_norm_pos, 0)
        self.assertFalse(switch.activated)
