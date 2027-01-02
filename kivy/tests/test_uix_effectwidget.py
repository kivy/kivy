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


IDENTITY_GLSL = '''
vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c)
{ return color; }
'''

TIME_GLSL = '''
vec4 effect(vec4 color, sampler2D texture, vec2 tc, vec2 c)
{ return color * abs(sin(time)); }
'''


def _screen_pixel(window, frames=3):
    '''Run a few frames like the event loop does, drawing only when the
    window asks for it. Returns the color shown at (50, 50) by the last frame
    drawn, or None if no frame was drawn.
    '''
    from kivy.clock import Clock
    from kivy.graphics.opengl import (
        GL_RGBA, GL_UNSIGNED_BYTE, glReadPixels)
    from kivy.lang import Builder

    pixel = None
    for _ in range(frames):
        Clock.tick()
        Builder.sync()
        Clock.tick_draw()
        Builder.sync()
        if window.canvas.needs_redraw:
            window.dispatch('on_draw')
            pixel = tuple(
                glReadPixels(50, 50, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)[:3])
    return pixel


@pytest.fixture
def red_effectwidget(kivy_window):
    '''An EffectWidget in the window, with a red child that fills it.'''
    from kivy.graphics import Color, Rectangle
    from kivy.uix.effectwidget import EffectWidget
    from kivy.uix.widget import Widget

    child = Widget(size_hint=(None, None), size=(100, 100))
    with child.canvas:
        child.color = Color(1, 0, 0, 1)
        Rectangle(size=(100, 100))
    ew = EffectWidget(size_hint=(None, None), size=(100, 100))
    ew.add_widget(child)
    kivy_window.add_widget(ew)
    yield ew
    kivy_window.remove_widget(ew)
    ew.effects = []


@requires_graphics
def test_static_effects_are_current_on_screen(kivy_window, red_effectwidget):
    from kivy.uix.effectwidget import EffectBase, InvertEffect

    ew = red_effectwidget
    first = EffectBase(glsl=IDENTITY_GLSL)
    ew.effects = [first, InvertEffect()]
    assert _screen_pixel(kivy_window) == (0, 255, 255)

    ew.children[0].color.rgba = (0, 1, 0, 1)
    assert _screen_pixel(kivy_window) == (255, 0, 255)

    first.glsl = IDENTITY_GLSL.replace('color;', 'vec4(0.0, 0.0, 1.0, 1.0);')
    assert _screen_pixel(kivy_window) == (255, 255, 0)

    # Nothing changed, so nothing is drawn
    assert _screen_pixel(kivy_window) is None


@requires_graphics
def test_effects_keep_drawing_in_order(kivy_window, red_effectwidget):
    from kivy.uix.effectwidget import EffectBase, InvertEffect

    ew = red_effectwidget
    ew.effects = [InvertEffect()]
    assert _screen_pixel(kivy_window) == (0, 255, 255)
    ew.effects = [InvertEffect(), InvertEffect()]
    assert _screen_pixel(kivy_window) == (255, 0, 0)
    ew.effects = []
    assert _screen_pixel(kivy_window) == (255, 0, 0)
    ew.effects = [EffectBase(), InvertEffect()]
    ew.children[0].color.rgba = (0, 1, 0, 1)
    assert _screen_pixel(kivy_window) == (255, 0, 255)


@requires_graphics
def test_uniform_list_assigned_again_redraws(kivy_window, red_effectwidget):
    from kivy.uix.effectwidget import AdvancedEffectBase

    tint = [1.0, 0.0, 0.0]
    effect = AdvancedEffectBase(
        glsl='uniform vec3 tint;' + IDENTITY_GLSL.replace(
            'color;', 'vec4(tint, 1.0);'),
        uniforms={'tint': tint},
    )
    red_effectwidget.effects = [effect]
    assert _screen_pixel(kivy_window) == (255, 0, 0)

    tint[:] = [0.0, 1.0, 0.0]
    effect.uniforms['tint'] = tint
    assert _screen_pixel(kivy_window) == (0, 255, 0)


@requires_graphics
def test_extra_texture_redraws_on_ask_update(kivy_window, red_effectwidget):
    from kivy.graphics import BindTexture, ClearBuffers, ClearColor, Fbo
    from kivy.uix.effectwidget import AdvancedEffectBase

    mask = Fbo(size=(100, 100))
    with mask:
        mask_color = ClearColor(1, 0, 0, 1)
        ClearBuffers()
    mask.draw()

    effect = AdvancedEffectBase(
        glsl='uniform sampler2D mask;' + IDENTITY_GLSL.replace(
            'color;', 'texture2D(mask, tc);'),
        uniforms={'mask': 1},
    )
    red_effectwidget.effects = [effect]
    with effect.fbo.before:
        BindTexture(texture=mask.texture, index=1)
    assert _screen_pixel(kivy_window) == (255, 0, 0)

    mask_color.rgba = (0, 1, 0, 1)
    mask.draw()
    effect.fbo.ask_update()
    assert _screen_pixel(kivy_window) == (0, 255, 0)


@requires_graphics
def test_time_found_when_shader_changes_without_glsl(kivy_window):
    from kivy.properties import BooleanProperty
    from kivy.uix.effectwidget import (
        EffectBase, EffectWidget, shader_footer_effect, shader_header,
        shader_uniforms)

    class AnimatedEffect(EffectBase):
        animated = BooleanProperty(False)

        def on_animated(self, *args):
            self.set_fbo_shader()

        def set_fbo_shader(self, *args):
            if self.fbo is not None:
                self.fbo.set_fs(
                    shader_header + shader_uniforms +
                    (TIME_GLSL if self.animated else IDENTITY_GLSL) +
                    shader_footer_effect)

    effect = AnimatedEffect()
    ew = EffectWidget(effects=[effect])
    try:
        assert ew._update_glsl_ev is None
        effect.animated = True
        assert ew._update_glsl_ev is not None
        effect.animated = False
        assert ew._update_glsl_ev is None
    finally:
        ew.effects = []


@requires_graphics
def test_override_setting_shader_directly_is_noticed(
        kivy_window, red_effectwidget):
    from kivy.uix.effectwidget import (
        EffectBase, shader_footer_effect, shader_header, shader_uniforms)

    class DirectEffect(EffectBase):
        def set_fbo_shader(self, *args):
            if self.fbo is not None:
                self.fbo.shader.fs = (
                    shader_header + shader_uniforms + self.glsl +
                    shader_footer_effect)

    ew = red_effectwidget
    effect = DirectEffect(glsl=IDENTITY_GLSL)
    ew.effects = [effect]
    assert _screen_pixel(kivy_window) == (255, 0, 0)

    effect.glsl = IDENTITY_GLSL.replace('color;', 'vec4(0.0, 1.0, 0.0, 1.0);')
    assert _screen_pixel(kivy_window) == (0, 255, 0)
    assert ew._update_glsl_ev is None

    effect.glsl = TIME_GLSL
    assert ew._update_glsl_ev is not None


def _add_time_to_vertex_shader(shader):
    body = shader.vs.rstrip()
    assert body.endswith('}')
    shader.vs = body[:-1].replace(
        'void main', 'uniform float time;\nvoid main', 1
    ) + 'gl_Position.x += 0.01 * sin(time);\n}\n'


@requires_graphics
def test_time_found_in_vertex_shader(kivy_window):
    from kivy.uix.effectwidget import EffectBase, EffectWidget

    class WobbleEffect(EffectBase):
        def set_fbo_shader(self, *args):
            super().set_fbo_shader(*args)
            if self.fbo is not None and 'time' not in self.fbo.shader.vs:
                _add_time_to_vertex_shader(self.fbo.shader)

    ew = EffectWidget(effects=[WobbleEffect()])
    try:
        assert ew._update_glsl_ev is not None
    finally:
        ew.effects = []


@requires_graphics
def test_time_found_in_widget_canvas_shader(kivy_window):
    from kivy.uix.effectwidget import EffectWidget

    ew = EffectWidget()
    assert ew._update_glsl_ev is None
    _add_time_to_vertex_shader(ew.canvas.shader)
    ew.size = (120, 80)
    assert ew._update_glsl_ev is not None
    try:
        ew._update_glsl()
        assert ew.canvas['time'] >= 0
    finally:
        ew._update_glsl_ev.cancel()
