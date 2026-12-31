'''
Animations tests
================
'''
from itertools import permutations

import pytest


@pytest.fixture(scope='module')
def ec_cls():
    class EventCounter:
        def __init__(self, anim):
            self.n_start = 0
            self.n_progress = 0
            self.n_complete = 0
            anim.bind(on_start=self.on_start,
                      on_progress=self.on_progress,
                      on_complete=self.on_complete)

        def on_start(self, anim, widget):
            self.n_start += 1

        def on_progress(self, anim, widget, progress):
            self.n_progress += 1

        def on_complete(self, anim, widget):
            self.n_complete += 1

        def assert_(self, n_start, n_progress_greater_than_zero, n_complete):
            assert self.n_start == n_start
            if n_progress_greater_than_zero:
                assert self.n_progress > 0
            else:
                assert self.n_progress == 0
            assert self.n_complete == n_complete
    return EventCounter


@pytest.fixture(autouse=True)
def cleanup():
    from kivy.animation import Animation
    Animation.cancel_all(None)


def no_animations_being_played():
    from kivy.animation import Animation
    return len(Animation._instances) == 0


@pytest.fixture()
def sleep(kivy_clock):
    current_time = kivy_clock.time()
    kivy_clock.time = lambda: current_time

    def sleep(duration, *, tick_interval=0.01):
        nonlocal current_time
        tick = kivy_clock.tick
        min_ = min
        deadline = current_time + duration
        while current_time < deadline:
            current_time = min_(current_time + tick_interval, deadline)
            tick()
    return sleep


class TestAnimation:

    def test_start_animation(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=1)
        w = Widget()
        a.start(w)
        sleep(1.5)
        assert w.x == pytest.approx(100)
        assert no_animations_being_played()

    def test_animation_duration_0(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=0)
        w = Widget()
        a.start(w)
        sleep(.5)
        assert no_animations_being_played()

    def test_cancel_all(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a1 = Animation(x=100)
        a2 = Animation(y=100)
        w1 = Widget()
        w2 = Widget()
        a1.start(w1)
        a1.start(w2)
        a2.start(w1)
        a2.start(w2)
        assert not no_animations_being_played()
        Animation.cancel_all(None)
        assert no_animations_being_played()

    def test_cancel_all_2(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a1 = Animation(x=100)
        a2 = Animation(y=100)
        w1 = Widget()
        w2 = Widget()
        a1.start(w1)
        a1.start(w2)
        a2.start(w1)
        a2.start(w2)
        assert not no_animations_being_played()
        Animation.cancel_all(None, 'x', 'z')
        assert not no_animations_being_played()
        Animation.cancel_all(None, 'y')
        assert no_animations_being_played()

    @pytest.mark.parametrize('compound', ('sequence', 'parallel'))
    def test_cancel_all_property_of_compound(self, compound, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a1 = Animation(x=100, y=100)
        a2 = Animation(width=200)
        a = a1 + a2 if compound == 'sequence' else a1 & a2
        w1 = Widget()
        w2 = Widget()
        a.start(w1)
        a.start(w2)
        sleep(.5)
        Animation.cancel_all(None, 'x')
        x1, x2 = w1.x, w2.x
        assert 0 < x1 < 100
        sleep(2)
        assert (w1.x, w2.x) == (x1, x2)
        for w in (w1, w2):
            assert w.y == pytest.approx(100)
            assert w.width == pytest.approx(200)

    def test_stop_animation(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=1)
        w = Widget()
        a.start(w)
        sleep(.5)
        a.stop(w)
        assert w.x != pytest.approx(100)
        assert w.x != pytest.approx(0)
        assert no_animations_being_played()

    def test_stop_all(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=1)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.stop_all(w)
        assert no_animations_being_played()

    def test_stop_all_2(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=1)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.stop_all(w, 'x')
        assert no_animations_being_played()

    def test_duration(self):
        from kivy.animation import Animation
        a = Animation(x=100, d=1)
        assert a.duration == 1

    def test_transition(self):
        from kivy.animation import Animation, AnimationTransition
        a = Animation(x=100, t='out_bounce')
        assert a.transition is AnimationTransition.out_bounce

    def test_animated_properties(self):
        from kivy.animation import Animation
        a = Animation(x=100)
        assert a.animated_properties == {'x': 100, }

    def test_animated_instruction(self, sleep):
        from kivy.graphics import Scale
        from kivy.animation import Animation
        a = Animation(x=100, d=1)
        instruction = Scale(3, 3, 3)
        a.start(instruction)
        assert a.animated_properties == {'x': 100, }
        assert instruction.x == pytest.approx(3)
        sleep(1.5)
        assert instruction.x == pytest.approx(100)
        assert no_animations_being_played()

    def test_weakref(self, sleep):
        import gc
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        a = Animation(x=100)
        a.start(w.proxy_ref)
        del w
        gc.collect()
        sleep(1.)
        assert no_animations_being_played()

    def test_weakref_alive(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        a = Animation(x=100, d=1)
        a.start(w.proxy_ref)
        sleep(1.5)
        assert w.x == pytest.approx(100)
        assert no_animations_being_played()

    def test_shared_animation_staggered_start(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w1 = Widget()
        w2 = Widget()
        a = Animation(x=100, d=1)
        a.start(w1)
        sleep(.5)
        a.start(w2)
        sleep(.6)
        assert w1.x == pytest.approx(100)
        assert 0 < w2.x < 100
        sleep(.5)
        assert w2.x == pytest.approx(100)
        assert no_animations_being_played()

    @pytest.mark.parametrize('step', [0, .05])
    def test_first_update_moves(self, sleep, step):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        sleep(.05)
        Animation(x=100, d=1, s=step).start(w)
        sleep(max(step, .01))
        assert w.x == pytest.approx(100 * max(step, .01))

    def test_slow_frame_after_start(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        sleep(.05)
        Animation(x=100, d=1).start(w)
        sleep(.5, tick_interval=.5)
        assert w.x == pytest.approx(100 / 60)

    def test_first_update_after_short_frame(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        sleep(.05)
        sleep(1e-9)
        Animation(x=100, d=1).start(w)
        sleep(.01)
        assert w.x == pytest.approx(1)

    @pytest.mark.parametrize('start, target, t', [
        (.1, .1, .2), (.1, .1, .3), (5, 5, .08), (.8, .1 + .7, .2),
        # transitions such as in_back also give values below 0
        (.3, .3, -.1)])
    def test_rounding_stays_within_bounds(self, sleep, start, target, t):
        from kivy.animation import Animation
        from kivy.properties import BoundedNumericProperty
        from kivy.uix.widget import Widget

        class Card(Widget):
            shade = BoundedNumericProperty(
                start, min=min(start, target), max=max(start, target))

        w = Card()
        # start * (1 - t) + target * t is slightly out of bounds
        Animation(shade=target, t=lambda progress: t).start(w)
        sleep(.1)
        assert w.shade == start

    @pytest.mark.parametrize('start, limit', [
        (0., .3), (0., .7), (5, 5), (0, 5)])
    def test_animate_to_bound(self, sleep, start, limit):
        from kivy.animation import Animation
        from kivy.properties import BoundedNumericProperty
        from kivy.uix.widget import Widget

        class Card(Widget):
            shade = BoundedNumericProperty(start, max=limit)

        w = Card()
        # in_sine can end a rounding error away from the limit
        for t in 'in_sine', 'out_back':
            Animation(shade=limit, d=.5, t=t).start(w)
            sleep(.6)
        assert w.shade == pytest.approx(limit)

    @pytest.mark.parametrize('start', [1., 5, 10000])
    def test_animate_to_zero_bound(self, sleep, start):
        from kivy.animation import Animation
        from kivy.properties import BoundedNumericProperty
        from kivy.uix.widget import Widget

        class Card(Widget):
            shade = BoundedNumericProperty(start, min=0)

        w = Card()
        for t in 'in_sine', 'out_back':
            Animation(shade=0, d=.5, t=t).start(w)
            sleep(.6)
        assert w.shade == pytest.approx(0)

    def test_transition_goes_past_target(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget

        w = Widget()
        positions = []
        w.bind(x=lambda w, x: positions.append(x))
        Animation(x=100, d=.5, t='out_back').start(w)
        sleep(.6)
        assert max(positions) > 105
        assert w.x == 100


class TestSequence:

    def test_every_tick_moves(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        w = Widget()
        sleep(.05)
        positions = []
        w.bind(x=lambda w, x: positions.append(x))
        (Animation(x=100, d=.1) + Animation(x=0, d=.1)).start(w)
        for _ in range(50):
            sleep(.01)
            assert positions, 'x did not change in this tick'
            del positions[:]
            if no_animations_being_played():
                break
        assert no_animations_being_played()
        assert w.x == pytest.approx(0)


    def test_cancel_all(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.cancel_all(w)
        assert no_animations_being_played()

    def test_cancel_all_2(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.cancel_all(w, 'x')
        assert no_animations_being_played()

    def test_stop_all(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.stop_all(w)
        assert no_animations_being_played()

    def test_stop_all_2(self, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        w = Widget()
        a.start(w)
        sleep(.5)
        Animation.stop_all(w, 'x')
        assert no_animations_being_played()

    def test_count_events(self, ec_cls, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=.5) + Animation(x=0, d=.5)
        w = Widget()
        ec = ec_cls(a)
        ec1 = ec_cls(a.anim1)
        ec2 = ec_cls(a.anim2)
        a.start(w)

        # right after the animation starts
        ec.assert_(1, False, 0)
        ec1.assert_(1, False, 0)
        ec2.assert_(0, False, 0)
        sleep(.2)

        # during the first half of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(1, True, 0)
        ec2.assert_(0, False, 0)
        sleep(.5)

        # during the second half of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(1, True, 1)
        ec2.assert_(1, True, 0)
        sleep(.5)

        # after the animation completed
        ec.assert_(1, True, 1)
        ec1.assert_(1, True, 1)
        ec2.assert_(1, True, 1)
        assert no_animations_being_played()

    def test_have_properties_to_animate(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        w = Widget()
        assert not a.have_properties_to_animate(w)
        a.start(w)
        assert a.have_properties_to_animate(w)
        a.stop(w)
        assert not a.have_properties_to_animate(w)
        assert no_animations_being_played()

    def test_animated_properties(self):
        from kivy.animation import Animation
        a = Animation(x=100, y=200) + Animation(x=0)
        assert a.animated_properties == {'x': 0, 'y': 200, }

    def test_transition(self):
        from kivy.animation import Animation
        a = Animation(x=100) + Animation(x=0)
        with pytest.raises(AttributeError):
            a.transition


class TestRepetitiveSequence:

    def test_stop(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) + Animation(x=0)
        a.repeat = True
        w = Widget()
        a.start(w)
        a.stop(w)
        assert no_animations_being_played()

    def test_count_events(self, ec_cls, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=.5) + Animation(x=0, d=.5)
        a.repeat = True
        w = Widget()
        ec = ec_cls(a)
        ec1 = ec_cls(a.anim1)
        ec2 = ec_cls(a.anim2)
        a.start(w)

        # right after the animation starts
        ec.assert_(1, False, 0)
        ec1.assert_(1, False, 0)
        ec2.assert_(0, False, 0)
        sleep(.2)

        # during the first half of the first round of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(1, True, 0)
        ec2.assert_(0, False, 0)
        sleep(.5)

        # during the second half of the first round of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(1, True, 1)
        ec2.assert_(1, True, 0)
        sleep(.5)

        # during the first half of the second round of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(2, True, 1)
        ec2.assert_(1, True, 1)
        sleep(.5)

        # during the second half of the second round of the animation
        ec.assert_(1, True, 0)
        ec1.assert_(2, True, 2)
        ec2.assert_(2, True, 1)
        a.stop(w)

        # after the animation stopped
        ec.assert_(1, True, 1)
        ec1.assert_(2, True, 2)
        ec2.assert_(2, True, 2)
        assert no_animations_being_played()

    def test_count_events_of_nested_sequence(self, ec_cls, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        inner = Animation(x=100, d=.1) + Animation(x=0, d=.1)
        a = inner + Animation(y=100, d=.1)
        a.repeat = True
        w = Widget()
        ec = ec_cls(inner)
        a.start(w)
        sleep(.25)
        ec.assert_(1, True, 1)
        assert not inner.have_properties_to_animate(w)
        sleep(.3)
        ec.assert_(2, True, 2)
        a.stop(w)
        ec.assert_(2, True, 2)
        assert no_animations_being_played()


class TestParallel:

    def test_have_properties_to_animate(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) & Animation(y=100)
        w = Widget()
        assert not a.have_properties_to_animate(w)
        a.start(w)
        assert a.have_properties_to_animate(w)
        a.stop(w)
        assert not a.have_properties_to_animate(w)
        assert no_animations_being_played()

    def test_cancel_property(self):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) & Animation(y=100)
        w = Widget()
        a.start(w)
        a.cancel_property(w, 'x')
        assert not no_animations_being_played()
        a.stop(w)
        assert no_animations_being_played()

    def test_animated_properties(self):
        from kivy.animation import Animation
        a = Animation(x=100) & Animation(y=100)
        assert a.animated_properties == {'x': 100, 'y': 100, }

    def test_transition(self):
        from kivy.animation import Animation
        a = Animation(x=100) & Animation(y=100)
        with pytest.raises(AttributeError):
            a.transition

    def test_count_events(self, ec_cls, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100) & Animation(y=100, d=.5)
        w = Widget()
        ec = ec_cls(a)
        ec1 = ec_cls(a.anim1)
        ec2 = ec_cls(a.anim2)
        a.start(w)

        # right after the animation started
        ec.assert_(1, False, 0)
        ec1.assert_(1, False, 0)
        ec2.assert_(1, False, 0)
        sleep(.2)

        # during the first half of the animation
        ec.assert_(1, False, 0)  # n_progress is still 0 !!
        ec1.assert_(1, True, 0)
        ec2.assert_(1, True, 0)
        sleep(.5)

        # during the second half of the animation
        ec.assert_(1, False, 0)  # n_progress is still 0 !!
        ec1.assert_(1, True, 0)
        ec2.assert_(1, True, 1)
        sleep(.5)

        # after the animation compeleted
        ec.assert_(1, False, 1)  # n_progress is still 0 !
        ec1.assert_(1, True, 1)
        ec2.assert_(1, True, 1)
        assert no_animations_being_played()


@pytest.fixture(params=(
    'stop_property', 'cancel_property', 'stop_all', 'cancel_all'))
def remove(request):
    '''Each of the ways to remove a property from a running animation.'''
    from kivy.animation import Animation
    name = request.param

    def remove(anim, widget, prop):
        if name.endswith('_all'):
            getattr(Animation, name)(widget, prop)
        else:
            getattr(anim, name)(widget, prop)
    remove.fires_on_complete = name.startswith('stop')
    return remove


class TestRemoveProperty:
    '''Removing a property from a running animation, see issue #9705.

    The property stays removed for the rest of the run, everything else
    carries on.
    '''

    def start(self, anim, ec_cls):
        from kivy.uix.widget import Widget
        w = Widget()
        ec = ec_cls(anim)
        anim.start(w)
        return w, ec

    def test_parallel_side(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(x=100, d=.3) & Animation(y=100, d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        sleep(.1)
        assert ec.n_complete == 0
        sleep(.2)
        assert w.x == x
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_parallel_side_after_other_side_finished(
            self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(x=100, d=.1) & Animation(y=100, d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.2)
        remove(a, w, 'y')
        assert ec.n_complete == remove.fires_on_complete
        assert no_animations_being_played()

    def test_parallel_side_with_trailing_delay(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = ((Animation(x=100, d=.3) + Animation(d=1)) &
             Animation(y=100, d=.3))
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        sleep(.25)
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_sequence_step_ends_at_once(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(x=100, d=.3) + Animation(y=100, d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        sleep(.1)
        assert w.y > 0
        assert ec.n_complete == 0
        sleep(.25)
        assert w.x == x
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_later_sequence_step(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(x=100, y=100, d=.3) + Animation(x=0, d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        sleep(.1)
        assert ec.n_complete == 0
        # nothing is left for the second step, it takes no time
        sleep(.15)
        assert w.x == x
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    @pytest.mark.parametrize('group_right', (False, True))
    def test_skipped_middle_step(self, ec_cls, sleep, remove, group_right):
        from kivy.animation import Animation
        s1 = Animation(y=100, d=.3)
        s2 = Animation(x=100, d=.3)
        s3 = Animation(width=200, d=.3)
        a = s1 + (s2 + s3) if group_right else s1 + s2 + s3
        ec2 = ec_cls(s2)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        sleep(.55)
        assert w.x == 0
        assert w.y == pytest.approx(100)
        assert w.width == pytest.approx(200)
        ec.assert_(1, True, 1)
        ec2.assert_(0, False, 0)
        assert no_animations_being_played()

    @pytest.mark.parametrize('group_right', (False, True))
    def test_delay_between_steps_is_kept(
            self, ec_cls, sleep, remove, group_right):
        from kivy.animation import Animation
        s1 = Animation(x=100, d=.3)
        s2 = Animation(d=.3)
        s3 = Animation(y=100, d=.3)
        a = s1 + (s2 + s3) if group_right else s1 + s2 + s3
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        sleep(.25)
        assert w.y == 0
        sleep(.4)
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_property_of_finished_step(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(x=100, d=.3) + Animation(d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.4)
        remove(a, w, 'x')
        sleep(.1)
        assert ec.n_complete == 0
        sleep(.15)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    @pytest.mark.parametrize('compound', ('sequence', 'parallel'))
    def test_unrelated_property(self, ec_cls, sleep, remove, compound):
        from kivy.animation import Animation
        delay = Animation(d=.3)
        y = Animation(y=100, d=.3)
        a = delay + y if compound == 'sequence' else delay & y
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'opacity')
        sleep(.1)
        assert (w.y == 0) == (compound == 'sequence')
        assert ec.n_complete == 0
        sleep(.45)
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_unrelated_property_of_delay(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = Animation(d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        sleep(.1)
        assert ec.n_complete == 0
        sleep(.15)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    @pytest.mark.parametrize('shape', (
        'single', 'sequence', 'parallel', 'delay first', 'delay last',
        'delay beside', 'repeat', 'nested'))
    def test_last_property(self, ec_cls, sleep, remove, shape):
        from kivy.animation import Animation

        def x():
            return Animation(x=100, d=.3)

        def delay():
            return Animation(d=.3)
        a = {
            'single': x,
            'sequence': lambda: x() + x(),
            'parallel': lambda: x() & x(),
            'delay first': lambda: delay() + x(),
            'delay last': lambda: x() + delay(),
            'delay beside': lambda: x() & delay(),
            'repeat': lambda: x() + delay(),
            'nested': lambda: (delay() + (x() & x())) + (x() + delay()),
        }[shape]()
        if shape == 'repeat':
            a.repeat = True
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        assert ec.n_complete == remove.fires_on_complete
        assert no_animations_being_played()
        sleep(1.5)
        assert w.x == x
        assert ec.n_complete == remove.fires_on_complete

    @pytest.mark.parametrize('first', ('single', 'sequence', 'parallel'))
    def test_repeat(self, ec_cls, sleep, remove, first):
        from kivy.animation import Animation
        s1 = Animation(x=100, y=100, d=.3)
        ec_leaf = ec_cls(s1)
        if first == 'sequence':
            s1 += Animation(y=50, d=.3)
        elif first == 'parallel':
            s1 &= Animation(y=50, d=.3)
        a = s1 + Animation(x=0, d=.3)
        a.repeat = True
        ec1 = ec_cls(s1)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        sleep(2)
        # the emptied second step is skipped in each round
        assert ec1.n_start >= 3
        assert w.x == x
        assert ec.n_complete == 0
        n_progress = ec_leaf.n_progress
        sleep(.7)
        assert ec_leaf.n_progress > n_progress
        a.stop(w)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_nested_repeat_ends(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        inner = Animation(x=100, d=.1) + Animation(x=0, d=.1)
        inner.repeat = True
        a = inner & Animation(y=100, d=.5)
        w, ec = self.start(a, ec_cls)
        sleep(.3)
        remove(a, w, 'x')
        sleep(.25)
        assert w.y == pytest.approx(100)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_repeating_step_is_skipped(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        inner = Animation(x=100, d=.1) + Animation(d=.1)
        inner.repeat = True
        a = Animation(y=100, d=.3) + inner
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        sleep(.25)
        assert w.x == 0
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_nested(self, ec_cls, sleep, remove):
        from kivy.animation import Animation
        a = ((Animation(x=100, d=.3) & Animation(y=100, d=.3)) +
             (Animation(x=0, d=.3) & Animation(y=0, d=.3)) +
             Animation(x=50, width=200, d=.3))
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        remove(a, w, 'x')
        x = w.x
        sleep(.4)
        assert 0 < w.y < 100
        sleep(.45)
        assert w.x == x
        assert w.y == pytest.approx(0)
        assert w.width == pytest.approx(200)
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_other_widgets_and_later_runs(self, sleep, remove):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, y=100, d=.3) + Animation(x=50, d=.3)
        w1 = Widget()
        w2 = Widget()
        a.start(w1)
        a.start(w2)
        sleep(.1)
        remove(a, w1, 'x')
        x = w1.x
        sleep(.6)
        assert w1.x == x
        assert w2.x == pytest.approx(50)
        assert no_animations_being_played()
        a.start(w1)
        sleep(.65)
        assert w1.x == pytest.approx(50)
        assert no_animations_being_played()

    def test_cancel_all_widgets(self, ec_cls, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=.3) + Animation(y=100, d=.3)
        w1, ec = self.start(a, ec_cls)
        w2 = Widget()
        a.start(w2)
        sleep(.1)
        Animation.cancel_all(None, 'x')
        x1, x2 = w1.x, w2.x
        sleep(.35)
        assert (w1.x, w2.x) == (x1, x2)
        assert w1.y == pytest.approx(100)
        assert w2.y == pytest.approx(100)
        assert ec.n_complete == 2
        assert no_animations_being_played()

    @pytest.mark.parametrize('compound', ('sequence', 'parallel'))
    def test_remove_in_on_start(self, ec_cls, sleep, remove, compound):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a1 = Animation(x=100, d=.3)
        a2 = Animation(y=100, d=.3)
        a = a1 + a2 if compound == 'sequence' else a1 & a2
        # the first step has started, the second has not
        a1.bind(on_start=lambda _, w: remove(a, w, 'y'))
        w, ec = self.start(a, ec_cls)
        sleep(.35)
        assert w.x == pytest.approx(100)
        assert w.y == 0
        assert ec.n_complete == 1
        assert no_animations_being_played()

    def test_cancel_still_ends_everything(self, ec_cls, sleep):
        from kivy.animation import Animation
        a = Animation(x=100, d=.3) + Animation(y=100, d=.3)
        w, ec = self.start(a, ec_cls)
        sleep(.1)
        a.cancel(w)
        assert no_animations_being_played()
        sleep(.6)
        assert w.y == 0
        assert ec.n_complete == 0
class TestStartFromOnComplete:

    @pytest.fixture(params=('single', 'sequence', 'parallel'))
    def anim(self, request):
        from kivy.animation import Animation
        if request.param == 'single':
            return Animation(x=100, d=.5)
        if request.param == 'sequence':
            return Animation(x=50, d=.25) + Animation(x=100, d=.25)
        return Animation(x=100, d=.5) & Animation(y=100, d=.5)

    def test_animation_runs_again(self, anim, sleep):
        from kivy.uix.widget import Widget
        w = Widget()
        completed_at = []

        def restart(anim, widget):
            completed_at.append(widget.x)
            widget.x = 0
            if len(completed_at) < 3:
                anim.start(widget)

        anim.bind(on_complete=restart)
        anim.start(w)
        sleep(3)
        assert completed_at == pytest.approx([100, 100, 100])
        assert no_animations_being_played()

    def test_start_while_running(self, anim, ec_cls, sleep):
        from kivy.uix.widget import Widget
        w = Widget()

        def restart(anim, widget):
            anim.unbind(on_complete=restart)
            anim.start(widget)

        anim.bind(on_complete=restart)
        anim.start(w)
        sleep(.1)
        ec = ec_cls(anim)
        anim.start(w)
        assert ec.n_complete == 1
        sleep(1)
        assert ec.n_complete == 2
        assert w.x == pytest.approx(100)
        assert no_animations_being_played()

    def test_cancel(self, anim, sleep):
        from kivy.uix.widget import Widget
        w = Widget()
        anim.bind(on_complete=lambda anim, widget: anim.start(widget))
        anim.start(w)
        sleep(.7)
        assert not no_animations_being_played()
        anim.start(w)
        anim.cancel(w)
        assert no_animations_being_played()

    @pytest.mark.parametrize('props', [(), ('x', 'y')])
    @pytest.mark.parametrize('order', permutations(range(3)))
    @pytest.mark.parametrize('stop_at', [.1, .35])
    def test_stop_all(self, anim, stop_at, order, props, monkeypatch, sleep):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget

        parts = [anim]
        if hasattr(anim, 'anim1'):
            parts += [anim.anim1, anim.anim2]
        rank = {part: order[i] for i, part in enumerate(parts)}

        class OrderedInstances(set):
            # stop_all() must not depend on the order of the set
            def __iter__(self):
                return iter(sorted(set.__iter__(self), key=rank.get))

        monkeypatch.setattr(Animation, '_instances', OrderedInstances())
        w = Widget()
        n_complete = 0

        def restart(anim, widget):
            nonlocal n_complete
            n_complete += 1
            if n_complete == 1:
                widget.pos = 0, 0
                anim.start(widget)

        anim.bind(on_complete=restart)
        anim.start(w)
        sleep(stop_at)
        Animation.stop_all(w, *props)
        assert n_complete == 1
        assert w.x == 0
        sleep(.1)
        assert n_complete == 1
        assert 0 < w.x < 50
        sleep(.7)
        assert n_complete == 2
        assert w.x == pytest.approx(100)
        assert no_animations_being_played()

    def test_stop_from_last_on_progress(self, anim, sleep):
        from kivy.animation import Parallel
        from kivy.uix.widget import Widget
        w = Widget()
        events = []

        def on_progress(anim, widget, progress):
            if progress >= 1. and events == ['start']:
                anim.stop(widget)

        def on_complete(anim, widget):
            events.append('complete')
            if events.count('complete') == 1:
                widget.pos = 0, 0
                anim.start(widget)

        anim.bind(on_start=lambda *args: events.append('start'),
                  on_complete=on_complete)
        # Parallel doesn't dispatch on_progress, its children do
        source = anim.anim1 if isinstance(anim, Parallel) else anim
        source.bind(on_progress=lambda _, *args: on_progress(anim, *args))
        anim.start(w)
        sleep(.7)
        assert events == ['start', 'complete', 'start']
        assert 0 < w.x < 100
        sleep(.6)
        assert events == ['start', 'complete', 'start', 'complete']
        assert w.x == pytest.approx(100)
        assert no_animations_being_played()


class TestCancelInHandler:
    # A handler can cancel animations while they are being updated.

    @pytest.mark.parametrize('event', ('x', 'on_progress', 'on_complete'))
    @pytest.mark.parametrize('cancel', ('cancel', 'stop', 'cancel_all'))
    def test_other_widget(self, sleep, event, cancel):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, d=.3)
        w1 = Widget()
        w2 = Widget()

        def handler(*args):
            if cancel == 'cancel_all':
                Animation.cancel_all(w2)
            else:
                getattr(a, cancel)(w2)

        a.start(w1)
        a.start(w2)
        if event == 'x':
            w1.bind(x=handler)
        else:
            a.bind(**{event: lambda _, w, *args: w is w1 and handler()})
        sleep(.4)
        assert w1.x == pytest.approx(100)
        assert w2.x < 100
        assert no_animations_being_played()

    @pytest.mark.parametrize('remove', ('cancel_property', 'stop_property'))
    def test_later_property(self, sleep, remove):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, y=100, d=.3)
        w = Widget()
        w.bind(x=lambda *args: getattr(a, remove)(w, 'y'))
        a.start(w)
        sleep(.4)
        assert w.x == pytest.approx(100)
        assert w.y == 0
        assert no_animations_being_played()

    @pytest.mark.parametrize('end', ('cancel', 'stop'))
    def test_whole_run(self, ec_cls, sleep, end):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, y=100, d=.3)
        ec = ec_cls(a)
        w = Widget()
        w.bind(x=lambda *args: getattr(a, end)(w))
        a.start(w)
        sleep(.4)
        # nothing is written, and no progress is sent, after the end
        assert w.x > 0
        assert w.y == 0
        ec.assert_(1, False, end == 'stop')
        assert no_animations_being_played()

    @pytest.mark.parametrize('end', ('cancel', 'stop'))
    def test_whole_run_in_the_last_frame(self, sleep, end):
        from kivy.animation import Animation
        from kivy.uix.widget import Widget
        a = Animation(x=100, y=100, d=.3)
        w = Widget()
        w.bind(x=lambda _, x: x >= 100 and getattr(a, end)(w))
        a.start(w)
        sleep(.4)
        # the properties after x reach their end values too
        assert w.x == pytest.approx(100)
        assert w.y == pytest.approx(100)
        assert no_animations_being_played()
