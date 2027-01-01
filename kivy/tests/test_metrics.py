from itertools import permutations
from os import environ
import subprocess
import sys

import pytest

# Reads the attributes named in argv, then converts sizes for the first time.
# The window is replaced, so that this runs without a display.
FIRST_CONVERSION = '''
import sys
from types import SimpleNamespace
from kivy.base import EventLoop
from kivy.metrics import Metrics, dpi2px

EventLoop.ensure_window = lambda: None
EventLoop.window = SimpleNamespace(dpi=144.)

for name in sys.argv[1:]:
    getattr(Metrics, name)
for unit in ('in', 'dp', 'sp', 'pt', 'cm', 'mm'):
    print(unit, dpi2px(1, unit))
print('metrics', Metrics.dpi, Metrics.density, Metrics.fontscale)
'''

# One, two or all three of the attributes, in every order
READ_ORDERS = [
    order for count in range(1, 4)
    for order in permutations(('dpi', 'density', 'fontscale'), count)]


@pytest.mark.parametrize('unit', ['inch', 'dp', 'sp', 'pt', 'cm', 'mm'])
def test_metrics_scale_factors(kivy_metrics, unit):
    from kivy.metrics import dpi2px
    import kivy.metrics as m
    kivy_metrics.density = 2
    kivy_metrics.dpi = 101
    kivy_metrics.fontscale = 3

    factor = getattr(kivy_metrics, unit)
    print(kivy_metrics.fontscale)
    assert pytest.approx(7 * factor) == dpi2px(7, unit[:2])  # inch -> in
    assert pytest.approx(7 * factor) == getattr(m, unit)(7)

    kivy_metrics.density = 5
    kivy_metrics.dpi = 103
    kivy_metrics.fontscale = 11

    new_factor = getattr(kivy_metrics, unit)
    assert new_factor != pytest.approx(factor)
    assert pytest.approx(7 * new_factor) == dpi2px(7, unit[:2])
    assert pytest.approx(7 * new_factor) == getattr(m, unit)(7)
    assert pytest.approx(7 * factor) != dpi2px(7, unit[:2])
    assert pytest.approx(7 * factor) != getattr(m, unit)(7)

    # assert pytest.approx(10 * new_factor) == dpi2px(10, unit)
    assert pytest.approx(100 * new_factor) == dpi2px(100, unit[:2])
    assert pytest.approx(1000 * new_factor) == dpi2px(1000, unit[:2])


@pytest.mark.parametrize('plat', ['macosx', 'win', 'linux'])
def test_metrics_density_tracks_dpi_on_desktop(kivy_metrics, monkeypatch, plat):
    import kivy.metrics as m

    monkeypatch.setattr(m, 'platform', plat)
    kivy_metrics._density = None
    kivy_metrics.dpi = 120.0
    assert pytest.approx(1.25) == kivy_metrics.get_density(force_recompute=True)

    kivy_metrics.dpi = 192.0
    assert pytest.approx(2.0) == kivy_metrics.get_density(force_recompute=True)


@pytest.mark.parametrize('order, variables', [
    *((order, {}) for order in READ_ORDERS),
    # attributes that are set by a variable
    (READ_ORDERS[-1], {'KIVY_METRICS_DENSITY': '2'}),
    (READ_ORDERS[-1], {'KIVY_METRICS_FONTSCALE': '2'}),
], ids=lambda value: '-'.join(value) or 'default')
def test_metrics_read_before_first_conversion(tmp_path, order, variables):
    env = {
        key: value for key, value in environ.items()
        if key not in (
            'KIVY_DOC_INCLUDE', 'KIVY_DPI', 'KIVY_METRICS_DENSITY',
            'KIVY_METRICS_FONTSCALE')}
    env.update(variables, KIVY_HOME=str(tmp_path), KIVY_NO_ARGS='1')
    # the conversion factors are global, so this needs a new process
    result = subprocess.run(
        [sys.executable, '-c', FIRST_CONVERSION, *order],
        env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr

    lines = [line.split() for line in result.stdout.splitlines()]
    factors = {unit: float(factor) for unit, factor in lines[:-1]}
    dpi, density, fontscale = map(float, lines[-1][1:])
    assert factors == pytest.approx({
        'in': dpi, 'dp': density, 'sp': density * fontscale,
        'pt': dpi / 72, 'cm': dpi / 2.54, 'mm': dpi / 25.4})
