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


def test_next_and_previous():
    import kivy.uix.screenmanager as sm
    manager = sm.ScreenManager(transition=sm.NoTransition())
    assert manager.next() is None
    assert manager.previous() is None
    for name in ('first', 'second', 'third'):
        manager.add_widget(sm.Screen(name=name))
    assert manager.next() == next(manager) == 'second'
    assert manager.previous() == 'third'
    manager.current = 'third'
    manager.transition.stop()
    assert manager.next() == next(manager) == 'first'
    assert manager.previous() == 'second'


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


@pytest.mark.parametrize('go_back', (True, False))
@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switching_stops_a_replaced_transition(transition_cls_name, go_back):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    first, second = sm.Screen(name='first'), sm.Screen(name='second')
    scrmgr.switch_to(first)
    scrmgr.switch_to(second)
    replaced = scrmgr.transition
    assert replaced.is_active
    scrmgr.transition = sm.SlideTransition()
    if go_back:
        expected = first
        scrmgr.current = 'first'
    else:
        expected = sm.Screen(name='third')
        scrmgr.switch_to(expected)
    assert not replaced.is_active
    scrmgr.transition.stop()
    assert scrmgr.current_screen is expected
    assert scrmgr.children == [expected]


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_replacing_the_transition_in_on_pre_enter(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    replaced = scrmgr.transition
    second, third = sm.Screen(name='second'), sm.Screen(name='third')

    def switch_again(screen):
        scrmgr.transition = sm.NoTransition()
        scrmgr.switch_to(third)

    second.bind(on_pre_enter=switch_again)
    scrmgr.switch_to(sm.Screen(name='first'))
    scrmgr.switch_to(second)
    assert not replaced.is_active
    scrmgr.transition.stop()
    assert scrmgr.screens == [third]
    assert scrmgr.children == [third]


@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switch_to_after_current_was_rejected(transition_cls_name):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager(transition=transition_cls())
    scrmgr.switch_to(sm.Screen(name='first'))
    scrmgr.switch_to(sm.Screen(name='second'))
    scrmgr.transition.stop()
    with pytest.raises(sm.ScreenManagerException):
        scrmgr.current = 'first'
    screen = sm.Screen(name='first')
    scrmgr.switch_to(screen)
    scrmgr.transition.stop()
    assert scrmgr.current_screen is screen
    assert scrmgr.screens == [screen]
    assert scrmgr.children == [screen]


@pytest.mark.parametrize('go_back', (True, False))
@pytest.mark.parametrize('event', ('on_pre_enter', 'on_pre_leave'))
@pytest.mark.parametrize('transition_cls_name', transition_cls_names)
def test_switching_again_before_the_transition_starts(
        transition_cls_name, event, go_back):
    import kivy.uix.screenmanager as sm
    transition_cls = getattr(sm, transition_cls_name)
    scrmgr = sm.ScreenManager()
    original = scrmgr.transition
    first, second = sm.Screen(name='first'), sm.Screen(name='second')
    third = sm.Screen(name='third')
    expected = first if go_back else third

    def switch_again(screen):
        screen.unbind(**{event: switch_again})
        if go_back:
            scrmgr.current = 'first'
        else:
            scrmgr.switch_to(third)

    scrmgr.switch_to(first)
    source = second if event == 'on_pre_enter' else first
    source.bind(**{event: switch_again})
    scrmgr.switch_to(second, transition=transition_cls())
    assert scrmgr.transition is original
    original.stop()
    assert scrmgr.current_screen is expected
    assert scrmgr.children == [expected]


def test_kv_initial_screen_fires_enter_events():
    from kivy.clock import Clock
    from kivy.lang import Builder

    events = []
    try:
        root = Builder.load_string('''
<KvTestScreen@Screen>:
    events: []
    on_pre_enter: self.events.append(('pre_rule', self.name))
    on_enter: self.events.append(('enter_rule', self.name))

ScreenManager:
    KvTestScreen:
        name: 'first'
        on_pre_enter: self.events.append(('pre_inline', self.name))
        on_enter: self.events.append(('enter_inline', self.name))
    KvTestScreen:
        name: 'second'
''', filename='test_kv_initial_screen.kv')
        for screen in root.screens:
            screen.events = events
        Clock.tick()
        assert events == [
            ('pre_inline', 'first'),
            ('pre_rule', 'first'),
            ('enter_inline', 'first'),
            ('enter_rule', 'first'),
        ]
    finally:
        Builder.unload_file('test_kv_initial_screen.kv')


def test_switching_before_initial_enter_cancels_first_screen_enter():
    from kivy.clock import Clock
    from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager

    events = []
    scrmgr = ScreenManager(transition=NoTransition())
    first = Screen(name='first')
    second = Screen(name='second')
    first.bind(
        on_pre_enter=lambda s: events.append(('pre', s.name)),
        on_enter=lambda s: events.append(('enter', s.name)),
    )
    second.bind(
        on_pre_enter=lambda s: events.append(('pre', s.name)),
        on_enter=lambda s: events.append(('enter', s.name)),
    )

    scrmgr.add_widget(first)
    scrmgr.add_widget(second)
    scrmgr.current = 'second'
    Clock.tick()
    assert events == [('pre', 'second'), ('enter', 'second')]
