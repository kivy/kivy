import pytest


def test_expand_the_capacity_of_the_history(kivy_clock):
    from kivy.effects.kinetic import KineticEffect
    e = KineticEffect(max_history=3)
    e.start(10, 1)
    for i in range(2, 7):
        e.update(i * 10, i)
    assert list(e.history) == [(4, 40), (5, 50), (6, 60)]
    e.max_history = 5
    assert list(e.history) == [(4, 40), (5, 50), (6, 60)]


def test_shrink_the_capacity_of_the_history(kivy_clock):
    from kivy.effects.kinetic import KineticEffect
    e = KineticEffect(max_history=3)
    e.start(10, 1)
    for i in range(2, 7):
        e.update(i * 10, i)
    assert list(e.history) == [(4, 40), (5, 50), (6, 60)]
    e.max_history = 2
    assert list(e.history) == [(5, 50), (6, 60)]


def test_ScrollEffect_reset(kivy_clock):
    from kivy.effects.scroll import ScrollEffect
    e = ScrollEffect(value=11, velocity=22, max=100, min=-100)
    e.start(10, 1)
    e.update(20, 2)
    assert list(e.history) == [(1, 10), (2, 20)]
    e.reset(33)
    assert e.value == 33
    assert e.velocity == 0

    # ??? is the time 'reset()' was called, no point of testing it
    # assert list(e.history) == [(???, 20)]

    assert len(e.history) == 1
    assert e.history[0][1] == 20


@pytest.mark.parametrize('name', ['KineticEffect', 'DampedScrollEffect'])
@pytest.mark.parametrize('slow_frame', [.1, .4, 1, 5])
def test_slow_frame_does_not_reverse_the_movement(
        kivy_clock, name, slow_frame):
    from kivy.effects.kinetic import KineticEffect
    from kivy.effects.dampedscroll import DampedScrollEffect
    if name == 'KineticEffect':
        e = KineticEffect()
    else:
        e = DampedScrollEffect(min=-10000, max=10000)
    e.velocity = 2000
    e.update_velocity(1 / 60)
    value, velocity = e.value, e.velocity
    e.update_velocity(slow_frame)
    assert e.value > value
    assert 0 <= e.velocity < velocity


@pytest.mark.parametrize('friction', [0, .05, 1, 1.5])
def test_friction_over_a_standard_frame(kivy_clock, friction):
    from kivy.effects.kinetic import KineticEffect
    e = KineticEffect(friction=friction)
    e.velocity = 2000
    e.update_velocity(e.std_dt)
    assert e.velocity == pytest.approx(2000 * max(0, 1 - friction))


@pytest.mark.parametrize('fps', [120, 60, 30, 11, 5, 1])
@pytest.mark.parametrize('velocity', [0, 3000, 20000])
@pytest.mark.parametrize('content', [0, 30, 10000])
def test_DampedScrollEffect_settles_at_the_boundary(
        kivy_clock, fps, velocity, content):
    from kivy.effects.dampedscroll import DampedScrollEffect
    e = DampedScrollEffect(min=0, max=content, value=content + 40)
    e.velocity = velocity
    for i in range(fps * 5):
        e.update_velocity(1 / fps)
        # The content comes back to the boundary, never past it.
        assert e.value >= content - e.min_overscroll
    assert e.value == pytest.approx(content, abs=e.min_overscroll)
    assert e.velocity == 0
