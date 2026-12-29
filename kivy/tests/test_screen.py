import pytest

transition_cls_names = (
    'ShaderTransition', 'SlideTransition', 'SwapTransition', 'FadeTransition',
    'WipeTransition', 'FallOutTransition', 'RiseInTransition', 'NoTransition',
    'CardTransition',
)


def test_switch_to():
    import kivy.uix.screenmanager as sm
    manager = sm.ScreenManager()
    screen1 = sm.Screen(name='first')
    screen2 = sm.Screen(name='second')
    manager.switch_to(screen1)
    manager.switch_to(screen2)
    manager.switch_to(screen1)
    manager.switch_to(screen2)
    manager.current = 'first'
    manager.switch_to(screen1)
    manager.current = 'second'
    manager.switch_to(screen2)


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switching_does_not_affect_a_list_of_screens(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager()
    for i in range(3):
        scrmgr.add_widget(sm.Screen(name=str(i)))
    names = list(scrmgr.screen_names)
    scrmgr.transition = transition_cls()
    scrmgr.current = '1'
    assert names == scrmgr.screen_names
    scrmgr.transition = transition_cls()
    scrmgr.current = '2'
    assert names == scrmgr.screen_names


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switch_to_removes_the_previous_screen(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    for i in range(3):
        screen = sm.Screen(name=str(i))
        scrmgr.switch_to(screen)
        scrmgr.transition.stop()
        assert scrmgr.screens == [screen]
        assert scrmgr.children == [screen]


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switch_to_restores_the_transition(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager()
    original = scrmgr.transition
    scrmgr.switch_to(sm.Screen(name='first'))
    scrmgr.switch_to(sm.Screen(name='second'), transition=transition_cls())
    scrmgr.transition.stop()
    assert scrmgr.transition is original


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_going_back_during_switch_to_keeps_the_screen(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    first, second = sm.Screen(name='first'), sm.Screen(name='second')
    scrmgr.switch_to(first)
    scrmgr.switch_to(second)
    assert scrmgr.transition.is_active
    scrmgr.current = 'first'
    scrmgr.transition.stop()
    assert scrmgr.current_screen is first
    assert first.manager is scrmgr
    assert scrmgr.screens == [first, second]
    assert scrmgr.children == [first]


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switch_to_keeps_a_transition_set_during_it(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    scrmgr.switch_to(sm.Screen(name='first'))
    scrmgr.switch_to(sm.Screen(name='second'))
    running = scrmgr.transition
    assert running.is_active
    following = sm.NoTransition()
    scrmgr.transition = following
    running.stop()
    assert scrmgr.transition is following
