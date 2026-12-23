import pytest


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
