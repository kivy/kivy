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
