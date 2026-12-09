import pytest


def test_advance_frames(kivy_init):
    from kivy.tests.common import advance_frames
    advance_frames(1)


def test_idle_until_timeout(kivy_init):
    from kivy.tests.common import idle_until
    with pytest.raises(TimeoutError):
        idle_until(condition=lambda: False, timeout=1)
