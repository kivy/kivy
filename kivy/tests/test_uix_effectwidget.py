import pytest

from kivy.tests.common import requires_graphics


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig'])
def test_effect_source_non_ascii(tmp_path, encoding):
    from kivy.uix.effectwidget import EffectBase
    glsl = (
        '// Zürich 名古屋\n'
        'vec4 effect(vec4 color, sampler2D texture, vec2 tex_coords, '
        'vec2 coords) { return color; }\n')
    path = tmp_path / 'effect.glsl'
    path.write_text(glsl, encoding=encoding)

    effect = EffectBase()
    effect.source = str(path)
    assert effect.glsl == glsl


@pytest.fixture
def kivy_window():
    from kivy.core.window import Window
    yield Window


def test_empty_effectwidget_does_not_schedule_glsl_update(kivy_window):
    from kivy.uix.effectwidget import EffectWidget

    ew = EffectWidget(size=(120, 80))
    assert ew._update_glsl_ev is None
    assert ew.canvas['resolution'] == [120.0, 80.0]

    ew.size = (240, 160)
    assert ew._update_glsl_ev is None
    assert ew.canvas['resolution'] == [240.0, 160.0]


@requires_graphics
def test_static_effect_does_not_schedule_glsl_update(kivy_window):
    from kivy.uix.effectwidget import EffectWidget, MonochromeEffect

    ew = EffectWidget(size=(100, 50), effects=[MonochromeEffect()])
    assert ew._update_glsl_ev is None
    assert ew.fbo_list[0]['resolution'] == [100.0, 50.0]


@requires_graphics
def test_time_effect_schedules_and_cancels_glsl_update(kivy_window):
    from kivy.uix.effectwidget import (
        EffectWidget, MonochromeEffect, ScanlinesEffect,
    )

    scanlines = ScanlinesEffect()
    ew = EffectWidget(effects=[scanlines])
    try:
        assert ew._update_glsl_ev is not None
        assert ew._update_glsl_ev.is_triggered

        ew.effects = [MonochromeEffect()]
        assert ew._update_glsl_ev is None

        ew.effects = [scanlines]
        assert ew._update_glsl_ev is not None

        ew.effects = []
        assert ew._update_glsl_ev is None
    finally:
        ew.effects = []


@requires_graphics
def test_dynamic_glsl_change_updates_schedule(kivy_window):
    from kivy.uix.effectwidget import EffectBase, EffectWidget

    effect = EffectBase(
        glsl='vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
             '{ return color; }'
    )
    ew = EffectWidget(effects=[effect])
    try:
        assert ew._update_glsl_ev is None

        effect.glsl = (
            'vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
            '{ return color * abs(sin(time)); }'
        )
        assert ew._update_glsl_ev is not None

        effect.glsl = (
            'vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
            '{ return color; }'
        )
        assert ew._update_glsl_ev is None
    finally:
        ew.effects = []


@requires_graphics
def test_static_effect_redraws_initial_child_resize_and_glsl(kivy_window):
    from kivy.clock import Clock
    from kivy.graphics import Color, Rectangle
    from kivy.lang import Builder
    from kivy.uix.effectwidget import EffectWidget, InvertEffect
    from kivy.uix.widget import Widget

    def _render_frame():
        Clock.tick()
        Builder.sync()
        Clock.tick_draw()
        Builder.sync()
        kivy_window.dispatch('on_draw')

    def _center_pixel(fbo):
        w, h = int(fbo.size[0]), int(fbo.size[1])
        pixels = fbo.pixels
        idx = ((h // 2) * w + (w // 2)) * 4
        return tuple(pixels[idx:idx + 4])

    child = Widget(size_hint=(None, None), size=(100, 100))
    with child.canvas:
        col = Color(1, 0, 0, 1)
        rect = Rectangle(pos=(0, 0), size=(100, 100))

    invert = InvertEffect()
    ew = EffectWidget(size_hint=(None, None), size=(100, 100), effects=[invert])
    ew.add_widget(child)
    kivy_window.add_widget(ew)
    try:
        _render_frame()
        r, g, b, a = _center_pixel(ew.fbo_list[-1])
        assert r < 200 and g == 255 and b == 255 and a == 255

        col.rgba = (0, 1, 0, 1)
        _render_frame()
        r, g, b, a = _center_pixel(ew.fbo_list[-1])
        assert r == 255 and g < 200 and b == 255 and a == 255

        ew.size = (120, 120)
        child.size = (120, 120)
        rect.size = (120, 120)
        _render_frame()
        r, g, b, a = _center_pixel(ew.fbo_list[-1])
        assert r == 255 and g < 200 and b == 255 and a == 255

        invert.glsl = (
            'vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
            '{ return vec4(0.0, 0.0, 1.0, 1.0); }'
        )
        _render_frame()
        assert _center_pixel(ew.fbo_list[-1]) == (0, 0, 255, 255)
    finally:
        kivy_window.remove_widget(ew)
        ew.effects = []


@requires_graphics
def test_static_effect_chain_redraws_downstream_on_glsl_change(kivy_window):
    from kivy.clock import Clock
    from kivy.graphics import Color, Rectangle
    from kivy.lang import Builder
    from kivy.uix.effectwidget import EffectBase, EffectWidget, InvertEffect
    from kivy.uix.widget import Widget

    def _render_frame():
        Clock.tick()
        Builder.sync()
        Clock.tick_draw()
        Builder.sync()
        kivy_window.dispatch('on_draw')

    def _center_pixel(fbo):
        w, h = int(fbo.size[0]), int(fbo.size[1])
        pixels = fbo.pixels
        idx = ((h // 2) * w + (w // 2)) * 4
        return tuple(pixels[idx:idx + 4])

    child = Widget(size_hint=(None, None), size=(80, 80))
    with child.canvas:
        Color(1, 0, 0, 1)
        Rectangle(pos=(0, 0), size=(80, 80))

    first = EffectBase(
        glsl='vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
             '{ return color; }'
    )
    second = InvertEffect()
    ew = EffectWidget(
        size_hint=(None, None), size=(80, 80), effects=[first, second]
    )
    ew.add_widget(child)
    kivy_window.add_widget(ew)
    try:
        _render_frame()
        r, g, b, a = _center_pixel(ew.fbo_list[-1])
        assert r < 200 and g == 255 and b == 255 and a == 255

        first.glsl = (
            'vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
            '{ return vec4(0.0, 1.0, 0.0, 1.0); }'
        )
        _render_frame()
        r, g, b, a = _center_pixel(ew.fbo_list[-1])
        assert r == 255 and g < 200 and b == 255 and a == 255
    finally:
        kivy_window.remove_widget(ew)
        ew.effects = []


@requires_graphics
def test_effect_glsl_binding_does_not_keep_widget_alive(kivy_window):
    import gc
    import weakref
    from kivy.uix.effectwidget import EffectBase, EffectWidget

    effect = EffectBase(
        glsl='vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
             '{ return color; }'
    )
    ew = EffectWidget(effects=[effect])
    ew_ref = weakref.ref(ew)
    del ew
    gc.collect()
    assert ew_ref() is None


@requires_graphics
def test_set_fbo_shader_override_using_time_schedules_update(kivy_window):
    from kivy.uix.effectwidget import (
        EffectBase,
        EffectWidget,
        shader_footer_effect,
        shader_header,
        shader_uniforms,
    )

    class CustomShaderTimeEffect(EffectBase):
        def set_fbo_shader(self, *args):
            if self.fbo is None:
                return
            self.fbo.set_fs(
                shader_header + shader_uniforms +
                'vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c) '
                '{ return color * abs(sin(time)); }' +
                shader_footer_effect
            )

    effect = CustomShaderTimeEffect()
    assert 'time' not in effect.glsl
    ew = EffectWidget(effects=[effect])
    try:
        assert ew._update_glsl_ev is not None
    finally:
        ew.effects = []
