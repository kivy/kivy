from kivy.tests.common import GraphicUnitTest


class MultitouchSimulatorTestCase(GraphicUnitTest):

    framecount = 3

    def render(self, root, framecount=1):
        pass

    # helper methods
    def correct_y(self, win, y):
        # flip, because the mouse provider uses system's
        # raw one and it's changed to bottom-left origin
        # with Window's system_size[1] for 'mouse_pos'
        return win.height - 1.0 - y

    def mouse_init(self, on_demand=False, disabled=False, scatter=False):
        # prepare MouseMotionEventProvider
        # and widget it interacts with
        from kivy.base import EventLoop
        from kivy.uix.button import Button
        from kivy.uix.scatter import Scatter

        eventloop = EventLoop
        win = eventloop.window
        eventloop.idle()
        wid = Scatter() if scatter else Button()

        if on_demand:
            mode = 'multitouch_on_demand'
        elif disabled:
            mode = 'disable_multitouch'
        else:
            mode = ''
        from kivy.input.providers.mouse import MouseMotionEventProvider
        mouse = MouseMotionEventProvider('unittest', mode)
        mouse.is_touch = True

        # defaults from ME, it's missing because we use
        # the provider directly instead of ME
        mouse.scale_for_screen = lambda *_, **__: None
        mouse.grab_exclusive_class = None
        mouse.grab_list = []

        if on_demand:
            self.assertTrue(mouse.multitouch_on_demand)
        return (eventloop, win, mouse, wid)

    def multitouch_dot_touch(self, button, **kwargs):
        # touch -> dot appears -> touch again -> dot disappears
        eventloop, win, mouse, wid = self.mouse_init(**kwargs)

        # register mouse provider
        mouse.start()
        eventloop.add_input_provider(mouse)

        # no mouse touch anywhere
        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # right button down, red dot should appear
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'right', {}
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)

        if 'on_demand' in kwargs and 'scatter' not in kwargs:
            # doesn't do anything on a pure Button
            self.render(wid)

            # cleanup!
            # remove mouse provider
            mouse.stop()
            eventloop.remove_input_provider(mouse)
            return

        elif 'on_demand' in kwargs and 'scatter' in kwargs:
            self.assertIn(
                'multitouch_sim',
                mouse.touches[event_id].profile
            )
            self.assertTrue(mouse.multitouch_on_demand)

            # multitouch_sim is changed in on_touch_down
            # method of the widget that's able to handle
            # multiple touches, therefore for Scatter we
            # need to dispatch the method and because we
            # triggered only on_mouse_down directly i.e.
            # without ME dispatch, on_touch_down was not
            # called == multitouch_sim is False
            self.advance_frames(1)  # initialize stuff
            wid.on_touch_down(mouse.touches[event_id])
            wid.on_touch_up(mouse.touches[event_id])
            self.assertTrue(mouse.touches[event_id].multitouch_sim)

        elif 'disabled' in kwargs:
            self.assertIsNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot isn't present

        else:
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        # XXX right button up
        # first release the touch then check, so that we
        # have the red dot drawn in on_demand and in the
        # default (multitouch everywhere) because in the
        # multitouch_on_demand is the circle drawn after
        # the touch is released (in on_mouse_release)
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'right', {}
        )

        self.assertEqual(mouse.counter, 1)

        # because the red dot is removed by the left button
        if 'disabled' not in kwargs:
            self.assertIn(event_id, mouse.touches)
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        # button is down on the previous dot's position
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            button, {}
        )
        # if the multitouch is disabled, the touch event
        # increments the counter
        self.assertEqual(
            mouse.counter,
            1 + int('disabled' in kwargs)
        )
        if 'disabled' in kwargs:
            # the right click is ignored, test ends here
            self.assertNotIn(
                event_id, mouse.touches
            )
            # cleanup!
            # remove mouse provider
            mouse.stop()
            eventloop.remove_input_provider(mouse)
            return
        else:
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        # ellipse proxy (<3 #1318 Instruction.proxy_ref)
        dot_proxy = mouse.touches[
            event_id
        ].ud.get('_drawelement')[1].proxy_ref

        # the dot is removed after the touch is released
        # when right - touch is preserved -> dot remains
        # when left  - touch is destroyed -> dot removed
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            button, {}
        )  # no matter where

        # the touch, which holds the only ref to the dot
        # instance (Ellipse) is collected, therefore the
        # proxy can confirm the dot is removed
        # (indirect ref at least + it would be nasty for
        # checking if the ellipse remained on visible on
        # the Canvas after being GC-ed if not impossible
        # without the Instruction object trick ._. )
        if button == 'left':
            with self.assertRaises(ReferenceError):
                print(dot_proxy)

            self.assertEqual(mouse.counter, 1)
            self.assertNotIn(event_id, mouse.touches)
            self.assertEqual(mouse.touches, {})

        elif button == 'right':
            self.assertEqual(mouse.counter, 1)
            self.assertIn(event_id, mouse.touches)
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        self.render(wid)

        # cleanup!
        # remove mouse provider
        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def multitouch_dot_move(self, button, **kwargs):
        # touch -> dot appears -> move touch -> dot moves
        # -> release touch -> touch & dot disappear
        eventloop, win, mouse, wid = self.mouse_init(**kwargs)

        # register mouse provider
        mouse.start()
        eventloop.add_input_provider(mouse)

        # no mouse touch anywhere
        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # right button down, red dot should appear
        # if the 'multitouch_on_demand' is disabled
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'right', {}
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)

        if 'on_demand' in kwargs and 'scatter' not in kwargs:
            # doesn't do anything on a pure Button
            self.render(wid)

            # cleanup!
            # remove mouse provider
            mouse.stop()
            eventloop.remove_input_provider(mouse)
            return

        # XXX right button up
        # first release the touch then check, so that we
        # have the red dot drawn in on_demand and in the
        # default (multitouch everywhere) because in the
        # multitouch_on_demand is the circle drawn after
        # the touch is released (in on_mouse_release)
        elif 'on_demand' in kwargs and 'scatter' in kwargs:
            # on_demand works after the touch is up
            self.assertIn(
                'multitouch_sim',
                mouse.touches[event_id].profile
            )
            self.assertTrue(mouse.multitouch_on_demand)

            # multitouch_sim is changed in on_touch_down
            # method of the widget that's able to handle
            # multiple touches, therefore for Scatter we
            # need to dispatch the method and because we
            # triggered only on_mouse_down directly i.e.
            # without ME dispatch, on_touch_down was not
            # called == multitouch_sim is False
            self.advance_frames(1)  # initialize stuff
            wid.on_touch_down(mouse.touches[event_id])
            wid.on_touch_up(mouse.touches[event_id])
            self.assertTrue(mouse.touches[event_id].multitouch_sim)

            win.dispatch(
                'on_mouse_up',
                10, self.correct_y(win, 10),
                'right', {}
            )
            ellipse = mouse.touches[
                event_id
            ].ud.get('_drawelement')[1].proxy_ref
            win.dispatch(
                'on_mouse_down',
                10, self.correct_y(win, 10),
                'right', {}
            )

        elif 'disabled' in kwargs:
            self.assertIsNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot isn't present

        else:
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        # do NOT make any hard refs to '_drawelement'
        if 'disabled' in kwargs:
            # the right click doesn't draw the red dot
            # the instructions aren't present, test ends
            self.assertIsNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot isn't present
            # cleanup!
            # remove mouse provider
            mouse.stop()
            eventloop.remove_input_provider(mouse)
            return

        else:
            ellipse = mouse.touches[
                event_id
            ].ud.get('_drawelement')[1].proxy_ref

        # the red dot moves when the touch is moving
        win.dispatch(
            'on_mouse_move',
            11, self.correct_y(win, 11),
            {}
        )
        self.assertEqual(
            ellipse.pos,
            (1, 1)
        )  # bounding box from Rectangle, R=10 -> 20 width

        # right button up
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'right', {}
        )
        self.assertEqual(mouse.counter, 1)

        # because the red dot is removed by the left button
        self.assertIn(event_id, mouse.touches)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot is present

        # the dot is at (11, 11), but the touch is in
        # its bounding box, therefore it can move it
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            button, {}
        )

        # manipulating already existing touch,
        # no new one was created
        self.assertEqual(mouse.counter, 1)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot is present

        # the red dot moves when the touch is moving
        win.dispatch(
            'on_mouse_move',
            50, self.correct_y(win, 50),
            {}
        )
        self.assertEqual(
            ellipse.pos,
            (40, 40)
        )  # bounding box from Rectangle, R=10 -> 20 width

        # the dot is removed after the touch is released
        # when right - touch is preserved -> dot remains
        # when left  - touch is destroyed -> dot removed
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            button, {}
        )  # no matter where
        self.assertEqual(mouse.counter, 1)

        if button == 'left':
            self.assertNotIn(event_id, mouse.touches)
        elif button == 'right':
            self.assertIn(event_id, mouse.touches)
            self.assertIsNotNone(
                mouse.touches[event_id].ud.get('_drawelement')
            )  # the red dot is present

        self.render(wid)

        # cleanup!
        # remove mouse provider
        mouse.stop()
        eventloop.remove_input_provider(mouse)

    # tests
    def test_multitouch_dontappear(self):
        eventloop, win, mouse, wid = self.mouse_init()

        # register mouse provider
        mouse.start()
        eventloop.add_input_provider(mouse)

        # no mouse touch anywhere
        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # left button down
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', {}
        )
        event_id = next(iter(mouse.touches))
        win.dispatch(
            'on_mouse_move',
            11, self.correct_y(win, 11),
            {}
        )
        self.assertEqual(mouse.counter, 1)
        self.assertIsNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot isn't present

        # left button up
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'left', {}
        )
        # after the releasing the touch disappears,
        # but the counter remains
        self.assertEqual(mouse.counter, 1)
        self.assertNotIn(event_id, mouse.touches)

        self.advance_frames(1)
        self.render(wid)

        # cleanup!
        # remove mouse provider
        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_multitouch_appear(self):
        eventloop, win, mouse, wid = self.mouse_init()

        # register mouse provider
        mouse.start()
        eventloop.add_input_provider(mouse)

        # no mouse touch anywhere
        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # right button down, red dot should appear
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'right', {}
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot is present

        # do NOT make any hard refs to '_drawelement'
        ellipse = mouse.touches[
            event_id
        ].ud.get('_drawelement')[1].proxy_ref

        # check ellipse's position
        self.assertAlmostEqual(ellipse.pos[0], 0, delta=0.0001)
        # bounding box from Rectangle, R=10 -> 20 width
        # almost equal because the correct_y uses the same
        # float - float, which returns decimal garbage
        self.assertAlmostEqual(ellipse.pos[1], 0, delta=0.0001)

        win.dispatch(
            'on_mouse_move',
            11, self.correct_y(win, 11),
            {}
        )
        # the red dot moves when the touch is moving
        self.assertEqual(
            ellipse.pos,
            (1, 1)
        )  # bounding box from Rectangle, R=10 -> 20 width
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'right', {}
        )

        self.assertEqual(
            ellipse.pos,
            (1, 1)
        )  # bounding box from Rectangle, R=10 -> 20 width
        self.assertEqual(mouse.counter, 1)
        # because the red dot is removed by the left button
        self.assertIn(event_id, mouse.touches)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot is present

        self.render(wid)

        # cleanup!
        # remove mouse provider
        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_multitouch_dot_lefttouch(self):
        self.multitouch_dot_touch('left')

    def test_multitouch_dot_leftmove(self):
        self.multitouch_dot_move('left')

    def test_multitouch_dot_righttouch(self):
        self.multitouch_dot_touch('right')

    def test_multitouch_dot_rightmove(self):
        self.multitouch_dot_move('right')

    def test_multitouch_on_demand_noscatter_lefttouch(self):
        self.multitouch_dot_touch('left', on_demand=True)

    def test_multitouch_on_demand_noscatter_leftmove(self):
        self.multitouch_dot_move('left', on_demand=True)

    def test_multitouch_on_demand_noscatter_righttouch(self):
        self.multitouch_dot_touch('right', on_demand=True)

    def test_multitouch_on_demand_noscatter_rightmove(self):
        self.multitouch_dot_move('right', on_demand=True)

    def test_multitouch_on_demand_scatter_lefttouch(self):
        self.multitouch_dot_touch(
            'left', on_demand=True, scatter=True
        )

    def test_multitouch_on_demand_scatter_leftmove(self):
        self.multitouch_dot_move(
            'left', on_demand=True, scatter=True
        )

    def test_multitouch_on_demand_scatter_righttouch(self):
        self.multitouch_dot_touch(
            'right', on_demand=True, scatter=True
        )

    def test_multitouch_on_demand_scatter_rightmove(self):
        self.multitouch_dot_move(
            'right', on_demand=True, scatter=True
        )

    def test_multitouch_disabled_lefttouch(self):
        self.multitouch_dot_touch('left', disabled=True)

    def test_multitouch_disabled_leftmove(self):
        self.multitouch_dot_move('left', disabled=True)

    def test_multitouch_disabled_righttouch(self):
        self.multitouch_dot_touch('right', disabled=True)

    def test_multitouch_disabled_rightmove(self):
        self.multitouch_dot_move('right', disabled=True)

    def test_ctrl_left_multitouch_enabled(self):
        # ctrl + left click creates a multitouch dot when multitouch is enabled,
        # behaving identically to a right-click
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # ctrl + left button down: red dot should appear
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', ['ctrl']
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # the red dot is present

        # ctrl + left button up: dot should persist (same as right-click)
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'left', ['ctrl']
        )
        self.assertEqual(mouse.counter, 1)
        self.assertIn(event_id, mouse.touches)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # red dot persists after button release

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_ctrl_left_multitouch_disabled(self):
        # ctrl + left click with disable_multitouch creates a plain touch
        # with no red dot, and the touch is removed on button release
        eventloop, win, mouse, wid = self.mouse_init(disabled=True)

        mouse.start()
        eventloop.add_input_provider(mouse)

        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # ctrl + left button down: no red dot because multitouch is disabled
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', ['ctrl']
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)
        self.assertIsNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # no red dot

        # left button up: touch is removed
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'left', ['ctrl']
        )
        self.assertEqual(mouse.counter, 1)
        self.assertNotIn(event_id, mouse.touches)

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)


    def test_button_all_removes_all_touches(self):
        # button='all' in on_mouse_release (sent by Numpad 0 / Fn on Windows)
        # must remove every live touch without crashing — this is the scenario
        # reported in issue #9289
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        # start a left-button drag
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', {}
        )
        self.assertEqual(mouse.counter, 1)
        self.assertEqual(len(mouse.touches), 1)

        win.dispatch(
            'on_mouse_move',
            20, self.correct_y(win, 20),
            {}
        )

        # Numpad 0 / Fn triggers button='all' — all touches must be cleared
        win.dispatch(
            'on_mouse_up',
            20, self.correct_y(win, 20),
            'all', {}
        )
        self.assertEqual(len(mouse.touches), 0)
        self.assertEqual(mouse.current_drag, {})

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_button_all_with_multitouch_dot(self):
        # button='all' must also clear a live multitouch simulation dot
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        # place a multitouch dot with right-click
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'right', {}
        )
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'right', {}
        )
        self.assertEqual(len(mouse.touches), 1)

        # button='all' must clear the sticky dot too
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'all', {}
        )
        self.assertEqual(len(mouse.touches), 0)
        self.assertEqual(mouse.current_drag, {})

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_modifiers_in_touch_profile(self):
        # 'modifiers' must be declared in the profile for every touch type
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        for button, modifiers in [
            ('left', {}),
            ('right', {}),
            ('left', ['ctrl']),
        ]:
            win.dispatch(
                'on_mouse_down',
                10, self.correct_y(win, 10),
                button, modifiers
            )
            event_id = next(iter(mouse.touches))
            self.assertIn('modifiers', mouse.touches[event_id].profile)
            win.dispatch(
                'on_mouse_up',
                10, self.correct_y(win, 10),
                button, modifiers
            )

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_touch_modifiers_updated(self):
        # touch.modifiers must reflect the modifiers at press time and
        # be updated with each subsequent mouse-move event
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        # press with ctrl held
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', ['ctrl']
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.touches[event_id].modifiers, ['ctrl'])

        # move with shift held — modifiers must update
        win.dispatch(
            'on_mouse_move',
            20, self.correct_y(win, 20),
            ['shift']
        )
        self.assertEqual(mouse.touches[event_id].modifiers, ['shift'])

        # move with no modifiers
        win.dispatch(
            'on_mouse_move',
            30, self.correct_y(win, 30),
            []
        )
        self.assertEqual(mouse.touches[event_id].modifiers, [])

        win.dispatch(
            'on_mouse_up',
            30, self.correct_y(win, 30),
            'left', []
        )

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_middle_button_multitouch_enabled(self):
        # middle click creates a multitouch dot, behaving like right-click
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'middle', {}
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # red dot present

        # middle button up: dot persists (same as right-click)
        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'middle', {}
        )
        self.assertEqual(mouse.counter, 1)
        self.assertIn(event_id, mouse.touches)
        self.assertIsNotNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # dot still present after release

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_shift_click_does_not_set_double_tap(self):
        # Regression test: the mouse provider used to fake a double-tap by
        # setting `is_double_tap = True` whenever the shift key was held
        # during a click. That behavior was removed as obsolete (superseded
        # by the multitouch_sim mechanism); mouse-generated touches should
        # now just carry the base `MotionEvent` default of `False`,
        # regardless of the shift modifier, and rely solely on the real
        # time-based `DoubleTapPostprocessor` for double-tap detection.
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', ['shift']
        )
        event_id = next(iter(mouse.touches))
        self.assertFalse(mouse.touches[event_id].is_double_tap)

        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'left', ['shift']
        )

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_multiple_buttons_tracked_simultaneously_when_disabled(self):
        # Regression test for #3597: with disable_multitouch, holding down
        # one button must not block a second button from generating its own
        # touch. Previously only one drag (self.current_drag) could be
        # tracked at a time, so pressing e.g. 'right' while 'left' was still
        # held was silently ignored until 'left' was released.
        eventloop, win, mouse, wid = self.mouse_init(disabled=True)

        mouse.start()
        eventloop.add_input_provider(mouse)

        # press and hold left
        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', {}
        )
        self.assertEqual(len(mouse.touches), 1)
        left_id = next(iter(mouse.touches))

        # while left is still held, press right too — this must create
        # a second, independent touch rather than being ignored
        win.dispatch(
            'on_mouse_down',
            50, self.correct_y(win, 50),
            'right', {}
        )
        self.assertEqual(len(mouse.touches), 2)
        right_id = [eid for eid in mouse.touches if eid != left_id][0]
        self.assertNotEqual(left_id, right_id)

        # moving the mouse should update both active touches
        win.dispatch(
            'on_mouse_move',
            60, self.correct_y(win, 60),
            {}
        )
        self.assertEqual(
            mouse.touches[left_id].sx, mouse.touches[right_id].sx
        )
        self.assertEqual(
            mouse.touches[left_id].sy, mouse.touches[right_id].sy
        )

        # releasing right must only remove the right touch, left stays
        win.dispatch(
            'on_mouse_up',
            60, self.correct_y(win, 60),
            'right', {}
        )
        self.assertIn(left_id, mouse.touches)
        self.assertNotIn(right_id, mouse.touches)

        # releasing left removes the last touch
        win.dispatch(
            'on_mouse_up',
            60, self.correct_y(win, 60),
            'left', {}
        )
        self.assertEqual(mouse.touches, {})
        self.assertEqual(mouse.current_drag, {})

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_multiple_buttons_share_single_drag_when_enabled(self):
        # With multitouch simulation enabled (the default), only one
        # simulated drag is active at a time, regardless of how many
        # physical buttons are involved. Pressing a second button while
        # one is already tracked replaces/extends the single shared
        # 'mt_simulation' slot rather than creating an independent drag.
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)

        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'left', {}
        )
        self.assertEqual(len(mouse.current_drag), 1)
        self.assertIn('mt_simulation', mouse.current_drag)

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_middle_button_multitouch_disabled(self):
        # middle click with disable_multitouch creates a plain touch, no dot
        eventloop, win, mouse, wid = self.mouse_init(disabled=True)

        mouse.start()
        eventloop.add_input_provider(mouse)

        self.assertEqual(mouse.counter, 0)
        self.assertEqual(mouse.touches, {})

        win.dispatch(
            'on_mouse_down',
            10, self.correct_y(win, 10),
            'middle', {}
        )
        event_id = next(iter(mouse.touches))
        self.assertEqual(mouse.counter, 1)
        self.assertIsNone(
            mouse.touches[event_id].ud.get('_drawelement')
        )  # no red dot

        win.dispatch(
            'on_mouse_up',
            10, self.correct_y(win, 10),
            'middle', {}
        )
        self.assertEqual(mouse.counter, 1)
        self.assertNotIn(event_id, mouse.touches)

        self.render(wid)

        mouse.stop()
        eventloop.remove_input_provider(mouse)

    def test_resize_releases_simulated_touches_and_keeps_left_drag(self):
        # Window resize releases simulated multitouch dots while preserving
        # ordinary mouse drags.
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)
        orig_size = win.system_size
        try:
            # Right-click creates a persistent multitouch dot.
            win.dispatch(
                'on_mouse_down',
                10, self.correct_y(win, 10),
                'right', {}
            )
            win.dispatch(
                'on_mouse_up',
                10, self.correct_y(win, 10),
                'right', {}
            )
            self.assertEqual(len(mouse.touches), 1)
            dot_touch = next(iter(mouse.touches.values()))
            de = dot_touch.ud.get('_drawelement')
            self.assertIsNotNone(de)
            self.assertIn(de[1], win.canvas.after.children)

            # Active left drag creates a second (non-simulated) touch.
            win.dispatch(
                'on_mouse_down',
                50, self.correct_y(win, 50),
                'left', {}
            )
            self.assertEqual(len(mouse.touches), 2)
            left_touch = next(
                t for t in mouse.touches.values() if t is not dot_touch
            )
            self.assertEqual(len(mouse.current_drag), 1)
            eventloop.idle()

            # Resizing releases only the simulated touch and keeps left drag.
            win.system_size = (orig_size[0] + 100, orig_size[1] + 50)
            self.assertEqual(len(mouse.touches), 1)
            self.assertIn(left_touch.id, mouse.touches)
            self.assertNotIn(dot_touch.id, mouse.touches)
            self.assertEqual(len(mouse.current_drag), 1)
            self.assertNotIn(de[1], win.canvas.after.children)
            end_events = [
                t for etype, t in mouse.waiting_event if etype == 'end'
            ]
            self.assertEqual(end_events, [dot_touch])
            eventloop.idle()

            # Left drag continues to move and releases cleanly.
            win.dispatch(
                'on_mouse_move',
                60, self.correct_y(win, 60),
                {}
            )
            win.dispatch(
                'on_mouse_up',
                60, self.correct_y(win, 60),
                'left', {}
            )
            eventloop.idle()
            self.assertEqual(mouse.touches, {})
        finally:
            win.system_size = orig_size
            mouse.stop()
            eventloop.remove_input_provider(mouse)

    def test_resize_with_held_dot_does_not_jump_scrollview(self):
        import time
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.widget import Widget

        eventloop, win, mouse, _ = self.mouse_init()
        sv = ScrollView(size_hint=(1, 1))
        content = Widget(size_hint=(1, None), height=2000)
        sv.add_widget(content)
        win.add_widget(sv)

        mouse.start()
        eventloop.add_input_provider(mouse)
        orig_size = win.system_size
        try:
            win.system_size = (400, 400)
            eventloop.idle()

            # Right-click, drag up to scroll down, hold stationary, and release
            # so the dot stays held with zero velocity.
            win.dispatch('on_mouse_down', 200, self.correct_y(win, 100),
                         'right', {})
            eventloop.idle()
            win.dispatch('on_mouse_move', 200, self.correct_y(win, 300), {})
            eventloop.idle()
            time.sleep(0.15)
            win.dispatch('on_mouse_move', 200, self.correct_y(win, 300), {})
            eventloop.idle()
            win.dispatch('on_mouse_up', 200, self.correct_y(win, 300),
                         'right', {})
            eventloop.idle()
            self.assertEqual(len(mouse.touches), 1)
            scroll_before = sv.scroll_y
            self.assertLess(scroll_before, 1.0)

            # Resizing should release the dot without a false fling/jump.
            win.system_size = (400, 800)
            for _ in range(5):
                eventloop.idle()
            self.assertEqual(mouse.touches, {})
            self.assertAlmostEqual(sv.scroll_y, scroll_before, delta=0.01)
            self.assertLess(abs(sv.effect_y.velocity), 10.0)
        finally:
            win.remove_widget(sv)
            win.system_size = orig_size
            mouse.stop()
            eventloop.remove_input_provider(mouse)

    def test_two_resizes_in_one_frame_do_not_jump_scrollview(self):
        import time
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.widget import Widget

        eventloop, win, mouse, _ = self.mouse_init()
        sv = ScrollView(size_hint=(1, 1))
        content = Widget(size_hint=(1, None), height=2000)
        sv.add_widget(content)
        win.add_widget(sv)

        mouse.start()
        eventloop.add_input_provider(mouse)
        orig_size = win.system_size
        try:
            win.system_size = (400, 400)
            eventloop.idle()

            # Right-click, drag up to scroll down, hold stationary, and release
            # so the dot stays held with zero velocity.
            win.dispatch('on_mouse_down', 200, self.correct_y(win, 100),
                         'right', {})
            eventloop.idle()
            win.dispatch('on_mouse_move', 200, self.correct_y(win, 300), {})
            eventloop.idle()
            time.sleep(0.15)
            win.dispatch('on_mouse_move', 200, self.correct_y(win, 300), {})
            eventloop.idle()
            win.dispatch('on_mouse_up', 200, self.correct_y(win, 300),
                         'right', {})
            eventloop.idle()
            self.assertEqual(len(mouse.touches), 1)
            dot_touch = next(iter(mouse.touches.values()))
            before_w, before_h = win.system_size
            orig_px_x = dot_touch.sx * before_w
            orig_px_y = dot_touch.sy * before_h
            scroll_before = sv.scroll_y
            self.assertLess(scroll_before, 1.0)

            # Multiple resizes before eventloop.idle() dispatches the queued
            # 'end' event should still keep the touch's pre-resize pixel
            # position and avoid jumping the ScrollView.
            win.system_size = (400, 600)
            win.system_size = (400, 800)
            self.assertEqual(mouse.touches, {})
            end_events = [
                t for etype, t in mouse.waiting_event if etype == 'end'
            ]
            self.assertEqual(end_events, [dot_touch])
            after_w, after_h = win.system_size
            self.assertAlmostEqual(
                dot_touch.sx * after_w, orig_px_x, places=5
            )
            self.assertAlmostEqual(
                dot_touch.sy * after_h, orig_px_y, places=5
            )
            for _ in range(5):
                eventloop.idle()
            self.assertEqual(mouse.touches, {})
            self.assertAlmostEqual(sv.scroll_y, scroll_before, delta=0.01)
            self.assertLess(abs(sv.effect_y.velocity), 10.0)
        finally:
            win.remove_widget(sv)
            win.system_size = orig_size
            mouse.stop()
            eventloop.remove_input_provider(mouse)

    def test_resize_after_canvas_after_clear_does_not_raise(self):
        eventloop, win, mouse, wid = self.mouse_init()

        mouse.start()
        eventloop.add_input_provider(mouse)
        orig_size = win.system_size
        try:
            win.dispatch(
                'on_mouse_down',
                10, self.correct_y(win, 10),
                'right', {}
            )
            win.dispatch(
                'on_mouse_up',
                10, self.correct_y(win, 10),
                'right', {}
            )
            self.assertEqual(len(mouse.touches), 1)

            win.canvas.after.clear()
            win.system_size = (orig_size[0] + 100, orig_size[1] + 50)
            self.assertEqual(mouse.touches, {})
            eventloop.idle()
        finally:
            win.system_size = orig_size
            mouse.stop()
            eventloop.remove_input_provider(mouse)


if __name__ == '__main__':
    import unittest
    unittest.main()
