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
