'''
Test properties attached to a widget
'''

import copy
import unittest
import pytest
from kivy.event import EventDispatcher
from functools import partial


class _TestProperty(EventDispatcher):
    pass


wid = _TestProperty()


@pytest.fixture(autouse=True)
def set_clock(kivy_clock):
    pass


@pytest.fixture()
def self():
    return unittest.TestCase()


@pytest.mark.parametrize('set_name', [True, False])
def test_base(self, set_name):
    from kivy.properties import Property

    a = Property(-1)
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), -1)
    a.set(wid, 0)
    self.assertEqual(a.get(wid), 0)
    a.set(wid, 1)
    self.assertEqual(a.get(wid), 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_observer(self, set_name):
    from kivy.properties import Property

    a = Property(-1)
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), -1)
    global observe_called
    observe_called = 0

    def observe(obj, value):
        global observe_called
        observe_called = 1
    a.bind(wid, observe)

    a.set(wid, 0)
    self.assertEqual(a.get(wid), 0)
    self.assertEqual(observe_called, 1)
    observe_called = 0
    a.set(wid, 0)
    self.assertEqual(a.get(wid), 0)
    self.assertEqual(observe_called, 0)
    a.set(wid, 1)
    self.assertEqual(a.get(wid), 1)
    self.assertEqual(observe_called, 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_objectcheck(self, set_name):
    from kivy.properties import ObjectProperty

    a = ObjectProperty(False)
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), False)
    a.set(wid, True)
    self.assertEqual(a.get(wid), True)


@pytest.mark.parametrize('set_name', [True, False])
def test_stringcheck(self, set_name):
    from kivy.properties import StringProperty

    a = StringProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), '')
    a.set(wid, 'hello')
    self.assertEqual(a.get(wid), 'hello')

    try:
        a.set(wid, 88)  # number shouldn't be accepted
        self.fail('string accept number, fail.')
    except ValueError:
        pass


class _BytesPath:
    def __fspath__(self):
        return b'folder'


@pytest.mark.parametrize('set_name', [True, False])
def test_pathcheck(set_name):
    from pathlib import Path, PurePosixPath
    from kivy.properties import PathProperty

    a = PathProperty(Path('start'))
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    assert a.get(wid) == Path('start')

    fired = []
    a.bind(wid, lambda obj, value: fired.append(value))

    a.set(wid, 'folder')
    assert type(a.get(wid)) is type(Path())
    assert a.get(wid) == Path('folder')
    assert fired == [Path('folder')]

    a.set(wid, Path('folder'))
    assert fired == [Path('folder')]

    other = Path('other')
    a.set(wid, other)
    assert a.get(wid) is other

    a.set(wid, PurePosixPath('pure/path'))
    assert type(a.get(wid)) is type(Path())
    assert a.get(wid) == Path('pure/path')

    for value in (88, b'folder', _BytesPath(), '', 'a\x00b',
                  Path('a\x00b'), None):
        with pytest.raises(ValueError):
            a.set(wid, value)
    assert a.get(wid) == Path('pure/path')


def test_path_property_allownone():
    from pathlib import Path
    from kivy.properties import PathProperty

    class Event(EventDispatcher):
        path = PathProperty(None, allownone=True)

    event = Event()
    assert event.path is None
    event.path = 'folder'
    assert event.path == Path('folder')
    event.path = None
    assert event.path is None


@pytest.mark.parametrize('default', ['', 88, b'folder', 'a\x00b'])
def test_path_property_rejects_default(default):
    from kivy.properties import PathProperty

    with pytest.raises(ValueError):
        PathProperty(default)


def test_path_property_str_default():
    from pathlib import Path
    from kivy.properties import PathProperty

    class Event(EventDispatcher):
        path = PathProperty('folder')

    assert Event().path == Path('folder')


def test_path_property_error_value():
    from pathlib import Path
    from kivy.properties import PathProperty

    class Event(EventDispatcher):
        path = PathProperty('folder', errorvalue=Path('fallback'))

    event = Event()
    event.path = ''
    assert event.path == Path('fallback')


def test_path_property_kv():
    from pathlib import Path
    from kivy.lang import Builder
    from kivy.properties import PathProperty, StringProperty
    from kivy.uix.widget import Widget

    class PathWidget(Widget):
        path = PathProperty()
        text = StringProperty()

    Builder.load_string('''
<PathWidget>:
    path: 'kv/folder'
    text: self.path.name
''', filename='test_path_property_kv.kv')
    try:
        widget = PathWidget()
        assert widget.path == Path('kv/folder')
        assert widget.text == 'folder'
        widget.path = Path('other')
        assert widget.text == 'other'
        widget.path = 'kv/third'
        assert widget.text == 'third'
    finally:
        Builder.unload_file('test_path_property_kv.kv')


@pytest.mark.parametrize('set_name', [True, False])
def test_numericcheck(self, set_name):
    from kivy.properties import NumericProperty

    a = NumericProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), 0)
    a.set(wid, 99)
    self.assertEqual(a.get(wid), 99)

    # try:
    #    a.set(wid, '')  # string shouldn't be accepted
    #    self.fail('number accept string, fail.')
    # except ValueError:
    #    pass


@pytest.mark.parametrize(
    'name, as_list, guidance',
    [
        pytest.param(
            'NumericProperty', False,
            'expected a plain int or float, a str, or a (value, unit) pair. '
            'Convert other number types with int() or float() first, '
            'or use ObjectProperty.',
            id='numeric',
        ),
        pytest.param(
            'VariableListProperty', False,
            'expected a plain int or float, a str, or a list or tuple of these. '
            'Convert other number types with int() or float() first.',
            id='variable-list-value',
        ),
        pytest.param(
            'VariableListProperty', True,
            'expected a plain int or float, a str, or a (value, unit) pair. '
            'Convert other number types with int() or float() first.',
            id='variable-list-item',
        ),
    ],
)
def test_error_names_type_of_rejected_number(name, as_list, guidance):
    from kivy import properties

    class Number(int):
        pass

    class Event(EventDispatcher):
        x = getattr(properties, name)()

    event = Event()
    default = event.x
    number = Number(10)
    with pytest.raises(ValueError) as e:
        event.x = [number, 5] if as_list else number

    assert str(e.value) == (
        f'Event.x has an invalid format (got value 10, of type {Number!r}), '
        f'{guidance}'
    )
    assert event.x == default


@pytest.mark.parametrize('set_name', [True, False])
def test_listcheck(self, set_name):
    from kivy.properties import ListProperty

    a = ListProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), [])
    a.set(wid, [1, 2, 3])
    self.assertEqual(a.get(wid), [1, 2, 3])


@pytest.mark.parametrize('set_name', [True, False])
def test_dictcheck(self, set_name):
    from kivy.properties import DictProperty

    a = DictProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), {})
    a.set(wid, {'foo': 'bar'})
    self.assertEqual(a.get(wid), {'foo': 'bar'})


def test_dictproperty_attribute_access():
    from kivy.properties import DictProperty

    class Widget(EventDispatcher):
        my_dict = DictProperty({'foo': 'bar'})

    widget = Widget()
    assert widget.my_dict.foo == 'bar'
    with pytest.raises(AttributeError) as exc:
        widget.my_dict.cheese
    assert str(exc.value) == "'ObservableDict' object has no attribute 'cheese'"
    assert exc.value.__suppress_context__
    assert not hasattr(widget.my_dict, 'cheese')
    assert getattr(widget.my_dict, 'cheese', None) is None


@pytest.mark.parametrize('set_name', [True, False])
def test_propertynone(self, set_name):
    from kivy.properties import NumericProperty

    a = NumericProperty(0, allownone=True)
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), 0)
    try:
        a.set(wid, None)
        self.assertEqual(a.get(wid), None)
    except ValueError:
        pass
    a.set(wid, 1)
    self.assertEqual(a.get(wid), 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_reference(self, set_name):
    from kivy.properties import NumericProperty, ReferenceListProperty

    x = NumericProperty(0)
    if set_name:
        x.set_name(wid, 'x')
        x.link_eagerly(wid)
    else:
        x.link(wid, 'x')
        x.link_deps(wid, 'x')
    y = NumericProperty(0)
    if set_name:
        y.set_name(wid, 'y')
        y.link_eagerly(wid)
    else:
        y.link(wid, 'y')
        y.link_deps(wid, 'y')
    pos = ReferenceListProperty(x, y)
    if set_name:
        pos.set_name(wid, 'pos')
        pos.link_eagerly(wid)
    else:
        pos.link(wid, 'pos')
        pos.link_deps(wid, 'pos')

    self.assertEqual(x.get(wid), 0)
    self.assertEqual(y.get(wid), 0)
    self.assertEqual(pos.get(wid), [0, 0])

    x.set(wid, 50)
    self.assertEqual(pos.get(wid), [50, 0])

    y.set(wid, 50)
    self.assertEqual(pos.get(wid), [50, 50])

    pos.set(wid, [0, 0])
    self.assertEqual(pos.get(wid), [0, 0])
    self.assertEqual(x.get(wid), 0)
    self.assertEqual(y.get(wid), 0)

    # test observer
    global observe_called
    observe_called = 0

    def observe(obj, value):
        global observe_called
        observe_called = 1
    pos.bind(wid, observe)

    self.assertEqual(observe_called, 0)
    x.set(wid, 99)
    self.assertEqual(observe_called, 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_reference_child_update(self, set_name):
    from kivy.properties import NumericProperty, ReferenceListProperty

    x = NumericProperty(0)
    if set_name:
        x.set_name(wid, 'x')
        x.link_eagerly(wid)
    else:
        x.link(wid, 'x')
        x.link_deps(wid, 'x')
    y = NumericProperty(0)
    if set_name:
        y.set_name(wid, 'y')
        y.link_eagerly(wid)
    else:
        y.link(wid, 'y')
        y.link_deps(wid, 'y')
    pos = ReferenceListProperty(x, y)
    if set_name:
        pos.set_name(wid, 'pos')
        pos.link_eagerly(wid)
    else:
        pos.link(wid, 'pos')
        pos.link_deps(wid, 'pos')

    pos.get(wid)[0] = 10
    self.assertEqual(pos.get(wid), [10, 0])

    pos.get(wid)[:] = (20, 30)
    self.assertEqual(pos.get(wid), [20, 30])


@pytest.mark.parametrize('set_name', [True, False])
def test_dict(self, set_name):
    from kivy.properties import DictProperty

    x = DictProperty()
    if set_name:
        x.set_name(wid, 'x')
        x.link_eagerly(wid)
    else:
        x.link(wid, 'x')
        x.link_deps(wid, 'x')

    # test observer
    global observe_called
    observe_called = 0

    def observe(obj, value):
        global observe_called
        observe_called = 1

    x.bind(wid, observe)

    observe_called = 0
    x.get(wid)['toto'] = 1
    self.assertEqual(observe_called, 1)

    observe_called = 0
    x.get(wid)['toto'] = 2
    self.assertEqual(observe_called, 1)

    observe_called = 0
    x.get(wid)['youupi'] = 2
    self.assertEqual(observe_called, 1)

    observe_called = 0
    del x.get(wid)['toto']
    self.assertEqual(observe_called, 1)

    observe_called = 0
    x.get(wid).update({'bleh': 5})
    self.assertEqual(observe_called, 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_bounded_numeric_property(self, set_name):
    from kivy.properties import BoundedNumericProperty

    bnp = BoundedNumericProperty(0.0, min=0.0, max=3.5)

    if set_name:
        bnp.set_name(wid, 'bnp')
        bnp.link_eagerly(wid)
    else:
        bnp.link(wid, 'bnp')
        bnp.link_deps(wid, 'bnp')

    bnp.set(wid, 1)
    bnp.set(wid, 0.0)
    bnp.set(wid, 3.1)
    bnp.set(wid, 3.5)
    self.assertRaises(ValueError, partial(bnp.set, wid, 3.6))
    self.assertRaises(ValueError, partial(bnp.set, wid, -3))


@pytest.mark.parametrize('set_name', [True, False])
def test_bounded_numeric_property_float_bounds(self, set_name):
    from kivy.properties import BoundedNumericProperty

    # in single precision, 0.1 and 0.2 are rounded up, 0.7 and 0.9 down
    bnp = BoundedNumericProperty(0.5, min=0.1, max=0.7)

    if set_name:
        bnp.set_name(wid, 'bnp')
        bnp.link_eagerly(wid)
    else:
        bnp.link(wid, 'bnp')
        bnp.link_deps(wid, 'bnp')

    assert bnp.bounds == pytest.approx((0.1, 0.7))

    for low, high in (0.1, 0.7), (0.2, 0.9):
        bnp.set_min(wid, low)
        bnp.set_max(wid, high)
        assert bnp.get_min(wid) == pytest.approx(low)
        assert bnp.get_max(wid) == pytest.approx(high)

        # the bounds, and values that are past them by a rounding error
        for value in low, high, low * (1 - 5e-7), high * (1 + 5e-7):
            bnp.set(wid, value)
            self.assertEqual(bnp.get(wid), value)

        for value in low * (1 - 2e-6), high * (1 + 2e-6):
            self.assertRaises(ValueError, partial(bnp.set, wid, value))


@pytest.mark.parametrize('limit, value', [
    (100., 100.01),
    # an int limit and a limit of zero are exact
    (5, 5.0000001), (0., 1e-12)])
def test_bounded_numeric_property_refuses_values_past_bound(limit, value):
    from kivy.properties import BoundedNumericProperty

    class Player(EventDispatcher):
        volume = BoundedNumericProperty(0, min=-limit, max=limit)

    player = Player()
    for number in value, -value:
        with pytest.raises(ValueError):
            player.volume = number


def test_bounded_numeric_property_error_handler_returns_bound():
    from kivy.properties import BoundedNumericProperty

    class Player(EventDispatcher):
        volume = BoundedNumericProperty(
            0.5, min=0.1, max=0.7,
            errorhandler=lambda x: 0.7 if x > 0.7 else 0.1)

    player = Player(volume=0)
    assert player.volume == 0.1
    player.volume = 1
    assert player.volume == 0.7


@pytest.mark.parametrize('set_name', [True, False])
def test_bounded_numeric_property_error_value(self, set_name):
    from kivy.properties import BoundedNumericProperty

    bnp = BoundedNumericProperty(0, min=-5, max=5, errorvalue=1)
    if set_name:
        bnp.set_name(wid, 'bnp')
        bnp.link_eagerly(wid)
    else:
        bnp.link(wid, 'bnp')
        bnp.link_deps(wid, 'bnp')

    bnp.set(wid, 1)
    self.assertEqual(bnp.get(wid), 1)

    bnp.set(wid, 5)
    self.assertEqual(bnp.get(wid), 5)

    bnp.set(wid, 6)
    self.assertEqual(bnp.get(wid), 1)

    bnp.set(wid, -5)
    self.assertEqual(bnp.get(wid), -5)

    bnp.set(wid, -6)
    self.assertEqual(bnp.get(wid), 1)


@pytest.mark.parametrize('set_name', [True, False])
def test_bounded_numeric_property_error_handler(self, set_name):
    from kivy.properties import BoundedNumericProperty

    bnp = BoundedNumericProperty(
        0, min=-5, max=5,
        errorhandler=lambda x: 5 if x > 5 else -5)

    if set_name:
        bnp.set_name(wid, 'bnp')
        bnp.link_eagerly(wid)
    else:
        bnp.link(wid, 'bnp')
        bnp.link_deps(wid, 'bnp')

    bnp.set(wid, 1)
    self.assertEqual(bnp.get(wid), 1)

    bnp.set(wid, 5)
    self.assertEqual(bnp.get(wid), 5)

    bnp.set(wid, 10)
    self.assertEqual(bnp.get(wid), 5)

    bnp.set(wid, -5)
    self.assertEqual(bnp.get(wid), -5)

    bnp.set(wid, -10)
    self.assertEqual(bnp.get(wid), -5)


@pytest.mark.parametrize('set_name', [True, False])
def test_numeric_string_with_units_check(self, set_name):
    from kivy.properties import NumericProperty
    from kivy.metrics import Metrics

    a = NumericProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), 0)

    a.set(wid, '55dp')
    density = Metrics.density
    self.assertEqual(a.get(wid), 55 * density)
    self.assertEqual(a.get_format(wid), 'dp')

    a.set(wid, u'55dp')
    self.assertEqual(a.get(wid), 55 * density)
    self.assertEqual(a.get_format(wid), 'dp')

    a.set(wid, '99in')
    self.assertEqual(a.get(wid), 9504.0 * density)
    self.assertEqual(a.get_format(wid), 'in')

    a.set(wid, u'99in')
    self.assertEqual(a.get(wid), 9504.0 * density)
    self.assertEqual(a.get_format(wid), 'in')


@pytest.mark.parametrize('set_name', [True, False])
def test_numeric_string_without_units(self, set_name):
    from kivy.properties import NumericProperty

    a = NumericProperty()
    if set_name:
        a.set_name(wid, 'a')
        a.link_eagerly(wid)
    else:
        a.link(wid, 'a')
        a.link_deps(wid, 'a')
    self.assertEqual(a.get(wid), 0)

    a.set(wid, '2')
    self.assertEqual(a.get(wid), 2)


def test_property_rebind(self):
    from kivy.uix.label import Label
    from kivy.uix.togglebutton import ToggleButton
    from kivy.lang import Builder
    from kivy.properties import ObjectProperty, DictProperty, AliasProperty
    from kivy.clock import Clock

    class ObjWidget(Label):
        button = ObjectProperty(None, rebind=True, allownone=True)

    class ObjWidgetRebindFalse(Label):
        button = ObjectProperty(None, rebind=False, allownone=True)

    class DictWidget(Label):
        button = DictProperty({'button': None}, rebind=True,
                              allownone=True)

    class DictWidgetFalse(Label):
        button = DictProperty({'button': None}, rebind=False)

    class AliasWidget(Label):
        _button = None

        def setter(self, value):
            self._button = value
            return True

        def getter(self):
            return self._button
        button = AliasProperty(getter, setter, rebind=True)

    Builder.load_string('''
<ObjWidget>:
    text: 'Active' if (self.button is not None and self.button.activated) \
          else ('Inactive' if self.button is not None else 'Unset')

<ObjWidgetRebindFalse>:
    text: 'Active' if (self.button is not None and self.button.activated) \
          else ('Inactive' if self.button is not None else 'Unset')

<AliasWidget>:
    text: 'Active' if (self.button is not None and self.button.activated) \
          else ('Inactive' if self.button is not None else 'Unset')

<DictWidget>:
    text: 'Active' if (self.button.button is not None and \
          self.button.button.activated) else ('Inactive' if \
          self.button.button is not None else 'Unset')

<DictWidgetFalse>:
    text: 'Active' if (self.button.button is not None and \
          self.button.button.activated) else ('Inactive' if \
          self.button.button is not None else 'Unset')
''')

    obj = ObjWidget()
    obj_false = ObjWidgetRebindFalse()
    dict_rebind = DictWidget()
    dict_false = DictWidgetFalse()
    alias_rebind = AliasWidget()
    button = ToggleButton(activated=False)  # Explicit initial state
    Clock.tick()
    self.assertEqual(obj.text, 'Unset')
    self.assertEqual(obj_false.text, 'Unset')
    self.assertEqual(dict_rebind.text, 'Unset')
    self.assertEqual(dict_false.text, 'Unset')
    self.assertEqual(alias_rebind.text, 'Unset')

    obj.button = button
    obj_false.button = button
    dict_rebind.button.button = button
    dict_false.button.button = button
    alias_rebind.button = button
    Clock.tick()
    self.assertEqual(obj.text, 'Inactive')
    self.assertEqual(obj_false.text, 'Inactive')
    self.assertEqual(dict_rebind.text, 'Inactive')
    self.assertEqual(dict_false.text, 'Unset')
    self.assertEqual(alias_rebind.text, 'Inactive')

    button.activated = True
    Clock.tick()
    self.assertEqual(obj.text, 'Active')
    self.assertEqual(
        obj_false.text, "Inactive"
    )  # Should NOT update (rebind=False)
    self.assertEqual(dict_rebind.text, 'Active')
    self.assertEqual(dict_false.text, 'Unset')
    self.assertEqual(alias_rebind.text, 'Active')

    button.activated = False
    Clock.tick()
    self.assertEqual(obj.text, 'Inactive')
    self.assertEqual(obj_false.text, 'Inactive')  # Still old value
    self.assertEqual(dict_rebind.text, 'Inactive')
    self.assertEqual(dict_false.text, 'Unset')
    self.assertEqual(alias_rebind.text, 'Inactive')

    obj.button = None
    obj_false.button = None
    dict_rebind.button.button = None
    dict_false.button.button = None
    alias_rebind.button = None
    Clock.tick()
    self.assertEqual(obj.text, 'Unset')
    self.assertEqual(obj_false.text, 'Unset')
    self.assertEqual(dict_rebind.text, 'Unset')
    self.assertEqual(dict_false.text, 'Unset')
    self.assertEqual(alias_rebind.text, 'Unset')


@pytest.mark.parametrize('set_name', [True, False])
def test_color_property(self, set_name):
    from kivy.properties import ColorProperty

    color = ColorProperty()
    if set_name:
        color.set_name(wid, 'color')
        color.link_eagerly(wid)
    else:
        color.link(wid, 'color')
        color.link_deps(wid, 'color')
    self.assertEqual(color.get(wid), [1, 1, 1, 1])

    color2 = ColorProperty()
    if set_name:
        color2.set_name(wid, 'color2')
        color2.link_eagerly(wid)
    else:
        color2.link(wid, 'color2')
        color2.link_deps(wid, 'color2')
    self.assertEqual(color2.get(wid), [1, 1, 1, 1])

    color.set(wid, 'yellow')
    self.assertEqual(color.get(wid), [1.0, 1.0, 0.0, 1.0])

    color.set(wid, "#00ff00")
    self.assertEqual(color.get(wid), [0, 1, 0, 1])
    color.set(wid, '#f00')
    self.assertEqual(color.get(wid), [1, 0, 0, 1])
    color.set(wid, '#f008')
    self.assertEqual(color.get(wid), [1, 0, 0, 0x88 / 255])

    color.set(wid, "#7f7fff7f")
    self.assertEqual(color.get(wid)[0], 127 / 255.)
    self.assertEqual(color.get(wid)[1], 127 / 255.)
    self.assertEqual(color.get(wid)[2], 1)
    self.assertEqual(color.get(wid)[3], 127 / 255.)

    color.set(wid, (1, 1, 0))
    self.assertEqual(color.get(wid), [1, 1, 0, 1])
    color.set(wid, (1, 1, 0, 0))
    self.assertEqual(color.get(wid), [1, 1, 0, 0])

    color.set(wid, [1, 1, 1, 1])
    color_value = color.get(wid)
    color_value[0] = 0.5
    self.assertEqual(color.get(wid), [0.5, 1, 1, 1])

    self.assertEqual(color2.get(wid), [1, 1, 1, 1])
    color2.set(wid, color.get(wid))
    self.assertEqual(color2.get(wid), [0.5, 1, 1, 1])

    color.set(wid, [1, 1, 1, 1])
    color_value = color.get(wid)
    color_value[:] = [0, 1, 0, 1]
    self.assertEqual(color.get(wid), [0, 1, 0, 1])


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_without_setter(self, watch_before_use):
    from kivy.properties import AliasProperty

    expected_value = 5

    class CustomAlias(EventDispatcher):

        def _get_prop(self):
            self.getter_called += 1
            return expected_value

        prop = AliasProperty(_get_prop, None, watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.getter_called = 0

    # Initial checks
    wid = CustomAlias()
    self.assertEqual(wid.getter_called, 0)

    # Get value, should call getter once
    value = wid.prop
    self.assertEqual(value, expected_value)
    self.assertEqual(wid.getter_called, 1)

    # Setter should raise an AttributeError
    self.assertRaises(AttributeError, partial(setattr, wid, 'prop', 1))


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property(self, watch_before_use):
    from kivy.properties import AliasProperty

    class CustomAlias(EventDispatcher):

        def _get_prop(self):
            self.getter_called += 1

        def _set_prop(self, value):
            self.setter_called += 1

        prop = AliasProperty(
            _get_prop, _set_prop, watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.getter_called = 0
            self.setter_called = 0
            self.callback_called = 0

    def callback(widget, value):
        widget.callback_called += 1

    # Initial checks
    wid = CustomAlias()
    wid.bind(prop=callback)
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 0)
    self.assertEqual(wid.callback_called, 0)

    # Set property, should call setter to set the value
    # Getter and callback should not be called because `_set_prop` doesn't
    # returns True
    wid.prop = 1
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 1)
    self.assertEqual(wid.callback_called, 0)

    # Set property to same value as before, should only call setter
    wid.prop = 1
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 2)
    self.assertEqual(wid.callback_called, 0)

    # Get value of the property, should call getter once
    self.assertEqual(wid.prop, None)
    self.assertEqual(wid.getter_called, 1)
    self.assertEqual(wid.setter_called, 2)
    self.assertEqual(wid.callback_called, 0)


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_cache_true(self, watch_before_use):
    from kivy.properties import AliasProperty

    expected_value = 5

    class CustomAlias(EventDispatcher):

        def _get_prop(self):
            self.getter_called += 1
            return expected_value

        def _set_prop(self, value):
            self.setter_called += 1
            return True

        prop = AliasProperty(
            _get_prop, _set_prop, cache=True, watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.getter_called = 0
            self.setter_called = 0

    # Initial checks
    wid = CustomAlias()
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 0)

    # Get value of the property, should call getter once
    value = wid.prop
    self.assertEqual(value, expected_value)
    self.assertEqual(wid.getter_called, 1)
    self.assertEqual(wid.setter_called, 0)

    # Get value of the property, should return cached value
    # Getter should not be called
    value = wid.prop
    self.assertEqual(value, expected_value)
    self.assertEqual(wid.getter_called, 1)
    self.assertEqual(wid.setter_called, 0)

    # Set value of property, should call getter and setter
    wid.prop = 10
    value = wid.prop
    self.assertEqual(value, expected_value)
    self.assertEqual(wid.setter_called, 1)
    self.assertEqual(wid.getter_called, 2)


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_with_bind(self, watch_before_use):
    from kivy.properties import NumericProperty, AliasProperty

    class CustomAlias(EventDispatcher):

        x = NumericProperty(0)
        width = NumericProperty(100)

        def get_right(self):
            return self.x + self.width

        def set_right(self, value):
            self.x = value - self.width

        right = AliasProperty(
            get_right, set_right, bind=('x', 'width'),
            watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.callback_called = 0

    # Assert values when setting x, width or right properties
    wid = CustomAlias()
    self.assertEqual(wid.right, 100)
    wid.x = 500
    self.assertEqual(wid.right, 600)
    wid.width = 50
    self.assertEqual(wid.right, 550)
    wid.right = 100
    self.assertEqual(wid.width, 50)
    self.assertEqual(wid.x, 50)

    def callback(widget, value):
        widget.callback_called += 1

    wid.bind(right=callback)

    # Callback should be called only when property changes
    wid.x = 100
    self.assertEqual(wid.callback_called, 1)
    wid.x = 100
    self.assertEqual(wid.callback_called, 1)
    wid.width = 900
    self.assertEqual(wid.callback_called, 2)
    wid.right = 700
    self.assertEqual(wid.callback_called, 3)
    wid.right = 700
    self.assertEqual(wid.callback_called, 3)


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_with_force_dispatch_true(self, watch_before_use):
    from kivy.properties import AliasProperty

    class CustomAlias(EventDispatcher):

        def _get_prop(self):
            self.getter_called += 1

        def _set_prop(self, value):
            self.setter_called += 1

        prop = AliasProperty(
            _get_prop, _set_prop, force_dispatch=True,
            watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.getter_called = 0
            self.setter_called = 0
            self.callback_called = 0

    def callback(widget, value):
        widget.callback_called += 1

    # Initial checks
    wid = CustomAlias()
    wid.bind(prop=callback)
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 0)
    self.assertEqual(wid.callback_called, 0)

    # Set property, should call setter to set the value and getter to
    # to get the value for dispatch call
    wid.prop = 1
    self.assertEqual(wid.getter_called, 1)
    self.assertEqual(wid.setter_called, 1)
    self.assertEqual(wid.callback_called, 1)

    # Set property to same value as before, setter and getter and callback
    # are called
    wid.prop = 1
    self.assertEqual(wid.getter_called, 2)
    self.assertEqual(wid.setter_called, 2)
    self.assertEqual(wid.callback_called, 2)


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_cache_true_with_bind(self, watch_before_use):
    from kivy.properties import NumericProperty, AliasProperty

    class CustomAlias(EventDispatcher):

        base_value = NumericProperty(1)

        def _get_prop(self):
            self.getter_called += 1
            return self.base_value * 2

        def _set_prop(self, value):
            self.base_value = value / 2

        prop = AliasProperty(_get_prop, _set_prop,
                             bind=('base_value',),
                             cache=True, watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.getter_called = 0

    # Initial checks
    wid = CustomAlias()
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.base_value, 1)
    self.assertEqual(wid.getter_called, 0)

    # Change the base value, should trigger an update for the cache
    wid.base_value = 4
    self.assertEqual(wid.getter_called, int(watch_before_use))

    # Now read the value again, should use the cache
    self.assertEqual(wid.prop, 8)
    self.assertEqual(wid.getter_called, 1)

    # Change the prop itself, should trigger an update for the cache
    wid.prop = 4
    self.assertEqual(wid.getter_called, 2)
    self.assertEqual(wid.base_value, 2)
    self.assertEqual(wid.prop, 4)
    self.assertEqual(wid.getter_called, 2)


@pytest.mark.parametrize('watch_before_use', [True, False])
def test_alias_property_cache_true_force_dispatch_true(self, watch_before_use):
    from kivy.properties import AliasProperty

    class CustomAlias(EventDispatcher):

        def _get_prop(self):
            self.getter_called += 1
            return self.base_value * 2

        def _set_prop(self, value):
            self.setter_called += 1
            self.base_value = value / 2
            return True

        prop = AliasProperty(
            _get_prop, _set_prop, cache=True, force_dispatch=True,
            watch_before_use=watch_before_use)

        def __init__(self, **kwargs):
            super(CustomAlias, self).__init__(**kwargs)
            self.base_value = 1
            self.getter_called = 0
            self.setter_called = 0
            self.callback_called = 0

    def callback(widget, value):
        widget.callback_called += 1

    wid = CustomAlias()
    wid.bind(prop=callback)

    # Initial checks
    self.assertEqual(wid.base_value, 1)
    self.assertEqual(wid.getter_called, 0)
    self.assertEqual(wid.setter_called, 0)
    self.assertEqual(wid.callback_called, 0)

    # Set alias property some value, should call setter and then getter to
    # pass the value to callback
    wid.prop = 16
    self.assertEqual(wid.base_value, 8)
    self.assertEqual(wid.getter_called, 1)
    self.assertEqual(wid.setter_called, 1)
    self.assertEqual(wid.callback_called, 1)

    # Same as the step above, should call setter, getter and callback
    wid.prop = 16
    self.assertEqual(wid.base_value, 8)
    self.assertEqual(wid.getter_called, 2)
    self.assertEqual(wid.setter_called, 2)
    self.assertEqual(wid.callback_called, 2)

    # Get the value of property, should use cached value
    value = wid.prop
    self.assertEqual(value, 16)
    self.assertEqual(wid.getter_called, 2)
    self.assertEqual(wid.setter_called, 2)
    self.assertEqual(wid.callback_called, 2)


def test_alias_property_dispatches_on_initial_value_without_priming(self):
    # Regression test for https://github.com/kivy/kivy/issues/6901
    #
    # Previously, if the alias property's value had never been read, a
    # bound dependency changing to a value that doesn't cross any
    # meaningful threshold (e.g. still False) would sometimes dispatch and
    # sometimes not, depending on unrelated implementation details (such
    # as whether an `on_<name>` handler existed, forcing an early read
    # during `__init__`). Now, the first time the value is established, it
    # should always dispatch, exactly once.
    from kivy.properties import NumericProperty, AliasProperty

    class CustomAlias(EventDispatcher):
        age = NumericProperty(0)

        def _get_is_adult(self):
            return self.age >= 20

        is_adult = AliasProperty(
            _get_is_adult, None, bind=('age',), cache=True)

    wid = CustomAlias()
    values = []
    wid.bind(is_adult=lambda _, v: values.append(v))

    # age stays under the threshold (the getter's value doesn't really
    # change, it's still False) - but since the value has never been
    # established before, this should dispatch exactly once.
    wid.age = 10
    self.assertEqual(values, [False])

    # age stays under the threshold again: the real value is unchanged,
    # no further dispatch.
    wid.age = 15
    self.assertEqual(values, [False])

    # age crosses the threshold: real change, dispatch.
    wid.age = 25
    self.assertEqual(values, [False, True])


def test_alias_property_dispatches_first_change_after_read(self):
    # Regression test for https://github.com/kivy/kivy/issues/9405
    #
    # Reading a cached alias property primes its cache without
    # dispatching. It must not suppress the first dispatch: the first
    # dependency change still dispatches, as it does without the read.
    from kivy.properties import NumericProperty, AliasProperty

    class CustomAlias(EventDispatcher):
        age = NumericProperty(0)

        def _get_is_adult(self):
            return self.age >= 20

        is_adult = AliasProperty(
            _get_is_adult, None, bind=('age',), cache=True)

    wid = CustomAlias()
    wid.is_adult  # primes the cache to False
    values = []
    wid.bind(is_adult=lambda _, v: values.append(v))

    wid.age = 10  # still False, but the first change dispatches
    self.assertEqual(values, [False])

    wid.age = 15  # still False: no dispatch
    self.assertEqual(values, [False])

    wid.age = 25  # crosses the threshold: dispatch
    self.assertEqual(values, [False, True])


def _alias_person_class(cache, handler=True):
    from kivy.properties import NumericProperty, AliasProperty

    class Person(EventDispatcher):
        age = NumericProperty(0)
        is_adult = AliasProperty(
            lambda self: self.age >= 20, None, bind=('age',), cache=cache)

        def __init__(self, **kwargs):
            self.values = []
            super().__init__(**kwargs)

    if handler:
        def on_is_adult(self, _instance, value):
            self.values.append(value)
        Person.on_is_adult = on_is_adult
    return Person


# Rows of the table in https://github.com/kivy/kivy/issues/9405.
# Each case returns the values dispatched to `on_is_adult`.
def _first_construct_10(Person):
    return Person(age=10).values


def _first_construct_25(Person):
    return Person(age=25).values


def _first_change_no_read_stays(Person):
    p = Person(age=0)
    p.age = 10
    return p.values


def _first_change_read_stays(Person):
    p = Person(age=0)
    p.is_adult
    p.age = 10
    return p.values


def _first_change_no_read_crosses(Person):
    p = Person(age=0)
    p.age = 25
    return p.values


def _first_change_read_crosses(Person):
    p = Person(age=0)
    p.is_adult
    p.age = 25
    return p.values


def _steady_state(Person, start, end):
    p = Person(age=0)
    p.age = start
    p.values.clear()
    p.age = end
    return p.values


@pytest.mark.parametrize('cache', [True, False])
@pytest.mark.parametrize('case, expected', [
    (_first_construct_10, [False]),
    (_first_construct_25, [True]),
    (_first_change_no_read_stays, [False]),
    (_first_change_read_stays, [False]),
    (_first_change_no_read_crosses, [True]),
    (_first_change_read_crosses, [True]),
])
def test_alias_property_initial_dispatch(cache, case, expected):
    assert case(_alias_person_class(cache)) == expected


@pytest.mark.parametrize('cache', [True, False])
def test_alias_property_initial_dispatch_bind_after_construction(cache):
    p = _alias_person_class(cache, handler=False)(age=0)
    values = []
    p.bind(is_adult=lambda _instance, value: values.append(value))
    p.age = 10
    assert values == [False]


@pytest.mark.parametrize('cache, start, end, expected', [
    (True, 18, 19, []),
    (True, 19, 20, [True]),
    (True, 20, 21, []),
    (False, 18, 19, [False]),
    (False, 19, 20, [True]),
    (False, 20, 21, [True]),
])
def test_alias_property_steady_state_dispatch(cache, start, end, expected):
    assert _steady_state(_alias_person_class(cache), start, end) == expected


@pytest.mark.parametrize('cache', [True, False])
def test_alias_property_steady_state_dispatch_none(cache):
    from kivy.properties import NumericProperty, AliasProperty

    class Thing(EventDispatcher):
        x = NumericProperty(1)
        v = AliasProperty(
            lambda self: None if self.x == 0 else self.x, None,
            bind=('x',), cache=cache)

    t = Thing()
    t.x = 3
    values = []
    t.bind(v=lambda _instance, value: values.append(value))
    t.x = 0
    t.x = 4
    assert values == [None, 4]


def test_alias_property_no_cache_dispatches_same_mutated_object():
    # Without a cache, a getter that returns the same object after it was
    # mutated compares equal to the last value; it must still dispatch.
    from kivy.properties import NumericProperty, AliasProperty

    class Box(EventDispatcher):
        count = NumericProperty(0)
        contents = AliasProperty(
            lambda self: self.items, None, bind=('count',), cache=False)

        def __init__(self, **kwargs):
            self.items = []
            super().__init__(**kwargs)

        def add(self, item):
            self.items.append(item)
            self.count = len(self.items)

    box = Box()
    box.add('a')
    values = []
    box.bind(contents=lambda _instance, value: values.append(list(value)))
    box.add('b')
    box.add('c')
    assert values == [['a', 'b'], ['a', 'b', 'c']]


def test_alias_property_dispatches_when_getter_returns_none(self):
    # Regression test for https://github.com/kivy/kivy/issues/6901
    #
    # A non-cached AliasProperty whose getter can legitimately return
    # `None` should still dispatch on every real change, including
    # transitions to/from `None`.
    from kivy.properties import ObjectProperty, AliasProperty

    class CustomAlias(EventDispatcher):
        x = ObjectProperty([], allownone=True)

        def _get_y(self):
            return self.x

        y = AliasProperty(_get_y, None, bind=('x',), cache=False)

    wid = CustomAlias()
    values = []
    wid.bind(y=lambda _, v: values.append(v))

    wid.x = 5
    wid.x = None
    wid.x = []
    wid.x = None
    wid.x = [1, 2, 3]
    wid.x = None

    self.assertEqual(values, [5, None, [], None, [1, 2, 3], None])


def test_alias_property_dispatches_when_cached_value_becomes_none(self):
    # Regression test for https://github.com/kivy/kivy/issues/6901
    #
    # A cached AliasProperty whose getter can legitimately return `None`
    # should still dispatch when the value transitions to/from `None`.
    from kivy.properties import NumericProperty, AliasProperty

    class CustomAlias(EventDispatcher):
        width = NumericProperty(0)
        height = NumericProperty(0)

        def _get_aspect_ratio(self):
            return (self.width / self.height) if self.height else None

        aspect_ratio = AliasProperty(
            _get_aspect_ratio, None, bind=('width', 'height'), cache=True)

    wid = CustomAlias(width=100)
    values = []
    wid.bind(aspect_ratio=lambda _, v: values.append(v))

    wid.height = 1
    wid.height = 0
    wid.height = 1
    wid.height = 0

    self.assertEqual(values, [100.0, None, 100.0, None])


def test_dictproperty_is_none():
    from kivy.properties import DictProperty

    d1 = DictProperty(None)
    d1.set_name(wid, 'd1')
    d1.link_eagerly(wid)
    assert d1.get(wid) is None

    d2 = DictProperty({'a': 1, 'b': 2}, allownone=True)
    d2.set_name(wid, 'd2')
    d2.link_eagerly(wid)
    d2.set(wid, None)
    assert d2.get(wid) is None


def test_listproperty_is_none():
    from kivy.properties import ListProperty

    l1 = ListProperty(None)
    l1.set_name(wid, 'l1')
    l1.link_eagerly(wid)
    assert l1.get(wid) is None

    l2 = ListProperty([1, 2, 3], allownone=True)
    l2.set_name(wid, 'l2')
    l2.link_eagerly(wid)
    l2.set(wid, None)
    assert l2.get(wid) is None


@pytest.mark.parametrize('name', ['items', 'mapping', 'pos'])
def test_deepcopy_observable_values(name):
    from kivy.properties import (
        DictProperty, ListProperty, NumericProperty, ReferenceListProperty)

    class Widget(EventDispatcher):
        items = ListProperty([1, [2]])
        mapping = DictProperty({'a': [1]})
        x = NumericProperty(3)
        y = NumericProperty(4)
        pos = ReferenceListProperty(x, y)

    wid = Widget()
    value = getattr(wid, name)
    dispatched = []
    wid.fbind(name, lambda *args: dispatched.append(args))

    copied = copy.deepcopy({'value': value})['value']
    assert copied == value
    assert type(copied) is (dict if name == 'mapping' else list)
    if name != 'pos':
        # nested values are copied too
        copied['a' if name == 'mapping' else 1].append(5)
        assert copied != value
    copied.clear()
    assert value
    assert not dispatched


def test_deepcopy_observable_values_containing_themselves():
    from kivy.properties import DictProperty, ListProperty

    class Widget(EventDispatcher):
        items = ListProperty()
        mapping = DictProperty()

    wid = Widget()
    wid.items.append(wid.items)
    wid.mapping['self'] = wid.mapping
    items = copy.deepcopy(wid.items)
    assert items[0] is items
    mapping = copy.deepcopy(wid.mapping)
    assert mapping['self'] is mapping


def test_numeric_property_dp(kivy_metrics):
    from kivy.event import EventDispatcher
    from kivy.properties import NumericProperty
    kivy_metrics.density = 1

    class Number(EventDispatcher):

        with_dp = NumericProperty(5)

        no_dp = NumericProperty(10)

        default_dp = NumericProperty('10dp')

    number = Number()
    counter = {'with_dp': 0, 'no_dp': 0, 'default_dp': 0}

    def callback(name, *args):
        counter[name] += 1

    number.fbind('with_dp', callback, 'with_dp')
    number.fbind('no_dp', callback, 'no_dp')
    number.fbind('default_dp', callback, 'default_dp')

    assert not counter['with_dp']
    assert not counter['no_dp']
    assert not counter['default_dp']
    assert number.with_dp == 5
    assert number.no_dp == 10
    assert number.default_dp == 10

    number.with_dp = 10
    assert counter['with_dp'] == 1
    assert number.with_dp == 10

    kivy_metrics.density = 2

    assert counter['with_dp'] == 1
    assert not counter['no_dp']
    assert counter['default_dp'] == 1
    assert number.with_dp == 10
    assert number.no_dp == 10
    assert number.default_dp == 20

    number.with_dp = '20dp'
    number.no_dp = 20

    assert counter['with_dp'] == 2
    assert counter['no_dp'] == 1
    assert counter['default_dp'] == 1
    assert number.with_dp == 40
    assert number.no_dp == 20
    assert number.default_dp == 20

    kivy_metrics.density = 1

    assert counter['with_dp'] == 3
    assert counter['no_dp'] == 1
    assert counter['default_dp'] == 2
    assert number.with_dp == 20
    assert number.no_dp == 20
    assert number.default_dp == 10


def test_variable_list_property_dp_default(kivy_metrics):
    from kivy.event import EventDispatcher
    from kivy.properties import VariableListProperty
    kivy_metrics.density = 1

    class Number(EventDispatcher):

        a = VariableListProperty(['10dp', (20, 'dp'), 3, 4.0])

    number = Number()
    counter = 0

    def callback(name, *args):
        nonlocal counter
        counter += 1

    number.fbind('a', callback)
    assert list(number.a) == [10, 20, 3, 4]
    assert not counter

    kivy_metrics.density = 2

    assert counter == 1
    assert list(number.a) == [20, 40, 3, 4]

    kivy_metrics.density = 1

    assert counter == 2
    assert list(number.a) == [10, 20, 3, 4]


def test_variable_list_property_dp(kivy_metrics):
    from kivy.event import EventDispatcher
    from kivy.properties import VariableListProperty
    kivy_metrics.density = 1

    class Number(EventDispatcher):

        a = VariableListProperty([0, 20, 3, 4])

    number = Number()
    counter = 0

    def callback(name, *args):
        nonlocal counter
        counter += 1

    number.fbind('a', callback)
    assert list(number.a) == [0, 20, 3, 4]
    assert not counter

    number.a = ['10dp', (20, 'dp'), 3, 4.0]
    assert list(number.a) == [10, 20, 3, 4]
    assert counter == 1

    kivy_metrics.density = 2

    assert counter == 2
    assert list(number.a) == [20, 40, 3, 4]

    kivy_metrics.density = 1

    assert counter == 3
    assert list(number.a) == [10, 20, 3, 4]


def test_property_duplicate_name():
    from kivy.event import EventDispatcher
    from kivy.properties import ObjectProperty

    class Event(EventDispatcher):

        a = ObjectProperty(5)

    event = Event()
    counter = 0
    counter2 = 0

    def callback(*args):
        nonlocal counter
        counter += 1

    def callback2(*args):
        nonlocal counter2
        counter2 += 1

    event.fbind('a', callback)

    event.create_property('a', None)
    event.fbind('a', callback2)

    event.a = 12
    assert not counter
    assert counter2 == 1


def test_property_rename_duplicate():
    from kivy.event import EventDispatcher
    from kivy.properties import ObjectProperty

    class Event(EventDispatcher):

        b = ObjectProperty(5)
        a = b

    event = Event()
    counter = 0
    counter2 = 0

    def callback(*args):
        nonlocal counter
        counter += 1

    def callback2(*args):
        nonlocal counter2
        counter2 += 1

    event.fbind('a', callback)
    event.fbind('b', callback2)

    event.a = 12
    assert counter == 1
    assert counter2 == 1
    assert event.a == 12
    assert event.b == 12

    event.b = 14
    assert counter == 2
    assert counter2 == 2
    assert event.a == 14
    assert event.b == 14


def test_override_prop_inheritance():
    from kivy.event import EventDispatcher
    from kivy.properties import ObjectProperty, AliasProperty
    counter = 0

    class Parent(EventDispatcher):

        prop = ObjectProperty()

    class Child(Parent):

        def inc(self, *args):
            nonlocal counter
            counter += 1
            return counter

        prop = AliasProperty(inc)

    parent = Parent()
    child = Child()

    parent.prop = 44
    assert parent.prop == 44
    assert counter == 0
    assert child.prop == 1
    assert counter == 1
    assert parent.prop == 44
    assert isinstance(parent.property('prop'), ObjectProperty)
    assert isinstance(child.property('prop'), AliasProperty)


@pytest.mark.parametrize('by_val', [True, False])
def test_manually_create_property(by_val):
    from kivy.event import EventDispatcher
    from kivy.properties import StringProperty

    class Event(EventDispatcher):
        pass

    event = Event()
    assert not hasattr(event, 'a')
    if by_val:
        event.create_property('a', 'hello')
    else:
        event.apply_property(a=StringProperty('hello'))
    args = 0

    def callback(obj, val):
        nonlocal args
        args = obj, val

    event.fbind('a', callback)
    assert event.a == 'hello'
    event.a = 'bye'
    assert event.a == 'bye'
    assert args == (event, 'bye')

    event2 = Event()
    assert event2.a == 'hello'
    event2.fbind('a', callback)
    event2.a = 'goodbye'
    assert event2.a == 'goodbye'
    assert args == (event2, 'goodbye')


def test_inherit_property():
    from kivy.event import EventDispatcher
    from kivy.properties import StringProperty

    class Event(EventDispatcher):

        a = StringProperty('hello')

    class Event2(Event):

        b = StringProperty('hello2')

    event = Event2()
    args = 0

    def callback(obj, val):
        nonlocal args
        args = obj, val

    event.fbind('a', callback)
    event.fbind('b', callback)
    assert event.a == 'hello'
    assert event.b == 'hello2'

    event.a = 'bye'
    assert event.a == 'bye'
    assert args == (event, 'bye')

    event.b = 'goodbye'
    assert event.b == 'goodbye'
    assert args == (event, 'goodbye')


def test_unknown_property():
    from kivy.properties import NumericProperty

    class MyWidget(EventDispatcher):
        width = NumericProperty(0)

    with pytest.raises(TypeError) as cm:
        MyWidget(width=12, unkn="abc")
    assert "Properties ['unkn'] passed to __init__ may not be existing " \
           "property names. Valid properties are ['width']" \
           == str(cm.value)


def test_known_property_multiple_inheritance():

    class Behavior:
        def __init__(self, name):
            print(f'Behavior: {self}, name={name}')
            super().__init__()

    class Widget2(Behavior, EventDispatcher):
        pass

    class Widget3(EventDispatcher, Behavior):
        pass

    with pytest.raises(TypeError) as cm:
        EventDispatcher(name='Pasta')
    assert "Properties ['name'] passed to __init__ may not be existing" \
           in str(cm.value)

    Widget2(name='Pasta')  # does not raise a ValueError
    Widget3(name='Pasta')  # does not raise a ValueError


def test_pass_other_typeerror():

    class Behavior:
        def __init__(self, name):
            super().__init__()
            raise TypeError("this is a typeerror unrelated to object")

    class Widget2(Behavior, EventDispatcher):
        pass

    class Widget3(EventDispatcher, Behavior):
        pass

    for cls in [Widget2, Widget3]:
        with pytest.raises(TypeError) as cm:
            cls(name='Pasta')
        assert "this is a typeerror unrelated to object" == str(cm.value)


def test_object_init_error():  # the above 3 test rely on this
    class TestCls(object):
        def __init__(self, **kwargs):
            super(TestCls, self).__init__(**kwargs)

    with pytest.raises(TypeError) as cm:
        TestCls(name='foo')
    assert str(cm.value).startswith("object.__init__() takes")


@pytest.fixture
def bool_config():
    from kivy.config import ConfigParser

    config = ConfigParser()
    config.adddefaultsection('section')
    return config


def _create_flag(config, default, val_type=bool):
    from kivy.properties import ConfigParserProperty

    class Obj(EventDispatcher):
        flag = ConfigParserProperty(
            default, 'section', 'key', config, val_type=val_type)

    return Obj()


@pytest.mark.parametrize('value, stored', [(True, '1'), (False, '0')])
def test_configparser_property_saves_bool_as_number(
        bool_config, value, stored):
    bool_config.set('section', 'key', '' if value else '1')
    obj = _create_flag(bool_config, None)
    assert obj.flag is not value
    values = []
    obj.fbind('flag', lambda instance, val: values.append(val))

    obj.flag = value

    assert obj.flag is value
    assert values == [value]
    assert bool_config.get('section', 'key') == stored


@pytest.mark.parametrize('present', ['1', 'True', None])
def test_configparser_property_bool_when_linked(bool_config, present):
    if present is not None:
        bool_config.set('section', 'key', present)

    obj = _create_flag(bool_config, True)

    assert obj.flag is True
    assert bool_config.get('section', 'key') == '1'


def test_configparser_property_bool_set_config(bool_config):
    obj = _create_flag(None, True)
    assert obj.flag is True

    obj.property('flag').set_config(bool_config)

    assert obj.flag is True
    assert bool_config.get('section', 'key') == '1'


def test_configparser_property_custom_val_type_saves_bool(bool_config):
    """Only `bool` is saved as a number, a callable may not accept '1'."""
    obj = _create_flag(
        bool_config, False, val_type=lambda x: x in ('True', True))

    obj.flag = True

    assert obj.flag is True
    assert bool_config.get('section', 'key') == 'True'
