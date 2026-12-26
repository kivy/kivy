import unittest
from time import monotonic, sleep

from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent


class SurfaceTouch(MotionEvent):
    '''Touch that is sent straight to a surface, no window is needed.'''

    def __init__(self, uid, x, y):
        super().__init__('test', uid, {}, is_touch=True, type_id='touch')
        self.move(x, y)

    def depack(self, args):
        pass

    def move(self, x, y):
        self.x, self.y = self.pos = x, y


class GestureSurfaceTestCase(unittest.TestCase):

    def create_surface(self, **kwargs):
        from kivy.uix.gesturesurface import GestureSurface

        surface = GestureSurface(size=(600, 400), **kwargs)
        self.completed = []
        self.cleaned_up = []
        surface.bind(
            on_gesture_complete=lambda _, g: self.completed.append(g),
            on_gesture_cleanup=lambda _, g: self.cleaned_up.append(g))
        return surface

    def touch_down(self, surface, x, y):
        touch = SurfaceTouch(len(surface._gestures), x, y)
        surface.on_touch_down(touch)
        touch.grab_current = surface
        return touch, surface.get_gesture(touch)

    def touch_move(self, surface, touch, x, y):
        touch.move(x, y)
        surface.on_touch_move(touch)

    def wait_for(self, condition, timeout=2):
        end = monotonic() + timeout
        while not condition() and monotonic() < end:
            sleep(0.01)
            Clock.tick()

    def test_cleanup_gestures_completed_at_once(self):
        surface = self.create_surface(temporal_window=0.01, draw_timeout=0.01)
        strokes = [self.touch_down(surface, x, 10) for x in (10, 210, 410)]
        gestures = [gesture for _, gesture in strokes]
        for touch, _ in strokes:
            self.touch_move(surface, touch, touch.x + 50, 60)
        for touch, _ in strokes:
            surface.on_touch_up(touch)

        self.wait_for(lambda: len(self.cleaned_up) == 3, timeout=0.5)
        self.assertEqual(self.completed, gestures)
        self.assertEqual(self.cleaned_up, gestures)
        self.assertEqual(surface._gestures, [])
        for gesture in gestures:
            self.assertEqual(
                list(surface.canvas.get_group(gesture.id)), [])

    def test_complete_gesture_after_merged_gesture(self):
        surface = self.create_surface(temporal_window=0, max_strokes=3)
        touch, kept = self.touch_down(surface, 10, 10)
        self.touch_move(surface, touch, 50, 50)
        _, merged = self.touch_down(surface, 200, 10)

        last = None
        for x in (400, 420, 440):
            last_touch, last = self.touch_down(surface, x, 10)
            self.touch_move(surface, last_touch, x, 60)
            if x < 440:
                surface.on_touch_up(last_touch)
        self.touch_move(surface, touch, 200, 30)
        self.assertTrue(merged.was_merged)
        self.assertEqual(surface._gestures, [kept, merged, last])

        surface.on_touch_up(last_touch)
        self.assertEqual(self.completed, [last])
        self.assertEqual(surface._gestures, [kept, last])
