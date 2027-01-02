from kivy.tests.common import requires_graphics


@requires_graphics
def test_vkeyboard_disabled_toggle_after_layout():
    from kivy.clock import Clock
    from kivy.uix.vkeyboard import VKeyboard

    vk = VKeyboard()
    Clock.tick()

    vk.disabled = True
    assert vk.disabled is True

    vk.disabled = False
    assert vk.disabled is False


@requires_graphics
def test_vkeyboard_disabled_on_init_and_before_layout():
    from kivy.clock import Clock
    from kivy.uix.vkeyboard import VKeyboard

    vk_init = VKeyboard(disabled=True)
    Clock.tick()
    assert vk_init.disabled is True

    vk_early = VKeyboard()
    vk_early.disabled = True
    Clock.tick()
    assert vk_early.disabled is True
