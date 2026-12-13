'''
Language tests
==============
'''

import unittest
import os
from weakref import proxy
from functools import partial
from textwrap import dedent


class BaseClass(object):
    uid = 0

    # base class needed for builder
    def __init__(self, **kwargs):
        super(BaseClass, self).__init__()
        self.proxy_ref = proxy(self)
        self.children = []
        self.parent = None
        self.binded_func = {}
        self.id = None
        self.ids = {}
        self.cls = []
        self.ids = {}
        self.uid = BaseClass.uid
        BaseClass.uid += 1

    def add_widget(self, widget):
        self.children.append(widget)
        widget.parent = self

    def dispatch(self, event_type, *largs, **kwargs):
        pass

    def create_property(self, name, value=None, default_value=True):
        pass

    def is_event_type(self, key):
        return key.startswith('on_')

    def fbind(self, name, func, *largs):
        self.binded_func[name] = partial(func, *largs)
        return True

    def apply_class_lang_rules(
            self, root=None, ignored_consts=set(), rule_children=None):
        pass


class TLangClass(BaseClass):
    obj = None


class TLangClass2(BaseClass):
    obj = None


class TLangClass3(BaseClass):
    obj = None


class LangTestCase(unittest.TestCase):

    def import_builder(self):
        from kivy.factory import Factory
        from kivy.lang import BuilderBase
        Builder = BuilderBase()
        Factory.register('TLangClass', cls=TLangClass)
        Factory.register('TLangClass2', cls=TLangClass2)
        Factory.register('TLangClass3', cls=TLangClass3)
        return Builder

    def test_invalid_indentation(self):
        Builder = self.import_builder()
        from kivy.lang import ParserException
        kv_code = dedent('''\
            BoxLayout:
                orientation: 'vertical'
                    Button:
        ''')

        try:
            Builder.load_string(kv_code)
            self.fail('Invalid indentation.')
        except ParserException:
            pass

    def test_invalid_indentation2(self):
        Builder = self.import_builder()
        from kivy.lang import ParserException
        kv_code = '''   BoxLayout:'''

        try:
            Builder.load_string(kv_code)
            self.fail('Invalid indentation.')
        except ParserException as e:
            pass

    def test_loading_failed_1(self):
        # invalid indent
        Builder = self.import_builder()
        from kivy.lang import ParserException
        try:
            Builder.load_string(dedent('''#:kivy 1.0
            <TLangClass>:
            '''))
            self.fail('Invalid indentation.')
        except ParserException:
            pass

    def test_parser_numeric_1(self):
        Builder = self.import_builder()
        Builder.load_string('<TLangClass>:\n\tobj: (.5, .5, .5)')
        wid = TLangClass()
        Builder.apply(wid)
        self.assertEqual(wid.obj, (0.5, 0.5, 0.5))

    def test_parser_numeric_2(self):
        Builder = self.import_builder()
        Builder.load_string('<TLangClass>:\n\tobj: (0.5, 0.5, 0.5)')
        wid = TLangClass()
        Builder.apply(wid)
        self.assertEqual(wid.obj, (0.5, 0.5, 0.5))

    def test_references(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
            textinput: textinput
            TLangClass2:
                id: textinput
        '''))
        wid = TLangClass()
        Builder.apply(wid)

        self.assertTrue(hasattr(wid, 'textinput'))
        self.assertTrue(getattr(wid, 'textinput') is not None)

    def test_template_syntax_removed(self):
        # The deprecated [Name@Base]: template syntax was removed in
        # Kivy 3.0.0. Any kv string using it must raise a ParserException.
        Builder = self.import_builder()
        from kivy.lang import ParserException
        kv_code = dedent('''
        [Item@TLangClass3]:
            title: ctx.title
        ''')
        try:
            Builder.load_string(kv_code)
            self.fail('Templates should raise ParserException.')
        except ParserException as e:
            self.assertIn('template', str(e).lower())

    def test_with_multiline(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
            on_press:
                print('hello world')
                print('this is working !')
                self.a = 1
        '''))
        wid = TLangClass()
        Builder.apply(wid)
        wid.a = 0

        self.assertTrue('on_press' in wid.binded_func)
        wid.binded_func['on_press']()
        self.assertEqual(wid.a, 1)

    def test_with_eight_spaces(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
                on_press:
                        print('hello world')
                        print('this is working !')
                        self.a = 1
        '''))
        wid = TLangClass()
        Builder.apply(wid)
        wid.a = 0

        self.assertTrue('on_press' in wid.binded_func)
        wid.binded_func['on_press']()
        self.assertEqual(wid.a, 1)

    def test_with_one_space(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
         on_press:
          print('hello world')
          print('this is working !')
          self.a = 1
        '''))
        wid = TLangClass()
        Builder.apply(wid)
        wid.a = 0

        self.assertTrue('on_press' in wid.binded_func)
        wid.binded_func['on_press']()
        self.assertEqual(wid.a, 1)

    def test_with_two_spaces(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
          on_press:
            print('hello world')
            print('this is working !')
            self.a = 1
        '''))
        wid = TLangClass()
        Builder.apply(wid)
        wid.a = 0

        self.assertTrue('on_press' in wid.binded_func)
        wid.binded_func['on_press']()
        self.assertEqual(wid.a, 1)

    def test_property_trailingspace(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <TLangClass>:
            text : 'original'
            on_press : self.text = 'changed'
        '''))
        wid = TLangClass()
        Builder.apply(wid)

        self.assertTrue('on_press' in wid.binded_func)
        self.assertEqual(wid.text, 'original')

        # call the on_press and check the result
        wid.binded_func['on_press']()
        self.assertEqual(wid.text, 'changed')

    def test_kv_python_init(self):
        from kivy.factory import Factory
        from kivy.lang import Builder
        from kivy.uix.widget import Widget

        class MyObject(object):
            value = 55

        class MyWidget(Widget):
            cheese = MyObject()

        Builder.load_string(dedent('''
        <MyWidget>:
            x: 55
            y: self.width + 10
            height: self.cheese.value
            width: 44

        <MySecondWidget@Widget>:
            x: 55
            Widget:
                x: 23
        '''))

        w = MyWidget(x=22, height=12, y=999)
        self.assertEqual(w.x, 22)
        self.assertEqual(w.width, 44)
        self.assertEqual(w.y, 44 + 10)
        self.assertEqual(w.height, 12)

        w2 = Factory.MySecondWidget(x=999)
        self.assertEqual(w2.x, 999)
        self.assertEqual(w2.children[0].x, 23)

    def test_apply_rules(self):
        Builder = self.import_builder()
        Builder.load_string('<TLangClassCustom>:\n\tobj: 42')
        wid = TLangClass()
        Builder.apply(wid)
        self.assertIsNone(wid.obj)
        Builder.apply_rules(wid, 'TLangClassCustom')
        self.assertEqual(wid.obj, 42)

    def test_load_utf8(self):
        from tempfile import mkstemp
        from kivy.lang import Builder
        fd, name = mkstemp()
        os.write(fd, dedent('''
        Label:
            text: 'é 😊'
        ''').encode('utf8'))
        root = Builder.load_file(name)
        assert root.text == 'é 😊'
        os.close(fd)

    def test_bind_fstring(self):
        from kivy.lang import Builder
        label = Builder.load_string(dedent('''
        <TestLabel@Label>:
            text: f'{self.pos}|{self.size}'
        TestLabel:
        '''))
        assert label.text == '[0, 0]|[100, 100]'
        label.pos = 150, 200
        assert label.text == '[150, 200]|[100, 100]'

    def test_bind_fstring_reference(self):
        from kivy.lang import Builder
        root = Builder.load_string(dedent('''
        FloatLayout:
            Label:
                id: original
                text: 'perfect'
            Label:
                id: duplicate
                text: f'{original.text}'
        '''))
        assert root.ids.duplicate.text == 'perfect'
        root.ids.original.text = 'new text'
        assert root.ids.duplicate.text == 'new text'

    def test_bind_fstring_expressions(self):
        from kivy.lang import Builder
        root = Builder.load_string(dedent('''
        FloatLayout:
            Label:
                id: original
                text: 'perfect'
            Label:
                id: target1
                text: f"{' '.join(p.upper() for p in original.text)}"
            Label:
                id: target2
                text: f"{''.join(sorted({p.upper() for p in original.text}))}"
            Label:
                id: target3
                text: f"{'odd' if len(original.text) % 2 else 'even'}"
            Label:
                id: target4
                text: f"{original.text[len(original.text) // 2:]}"
            Label:
                id: target5
                text: f"{not len(original.text) % 2}"
            Label:
                id: target6
                text: f"{original.text}" + " some text"
        '''))
        assert root.ids.target1.text == 'P E R F E C T'
        assert root.ids.target2.text == 'CEFPRT'
        assert root.ids.target3.text == 'odd'
        assert root.ids.target4.text == 'fect'
        assert root.ids.target5.text == 'False'
        assert root.ids.target6.text == 'perfect some text'
        root.ids.original.text = 'new text'
        assert root.ids.target1.text == 'N E W   T E X T'
        assert root.ids.target2.text == ' ENTWX'
        assert root.ids.target3.text == 'even'
        assert root.ids.target4.text == 'text'
        assert root.ids.target5.text == 'True'
        assert root.ids.target6.text == 'new text some text'

    def test_bind_fstring_expressions_should_not_bind(self):
        from kivy.lang import Builder
        root = Builder.load_string(dedent('''
        FloatLayout:
            Label:
                id: original
                text: 'perfect'
            Label:
                id: target1
                text: f"{' '.join([original.text for _ in range(2)])}"
            Label:
                id: target2
                text: f"{original.text.upper()}"
            Label:
                id: target3
                text: f"{sum(obj.width for obj in root.children)}"
        '''))
        assert root.ids.target1.text == ' '
        assert root.ids.target2.text == ''
        assert root.ids.target3.text == '400'
        root.ids.original.text = 'new text'
        root.ids.original.width = 0
        assert root.ids.target1.text == ' '
        assert root.ids.target2.text == ''
        assert root.ids.target3.text == '400'

    def test_fstring_boolop_names(self):
        import ast
        from kivy.lang.parser import ParserRuleProperty
        cases = {
            'f"{a or b}"': {'a', 'b'},
            'f"{a and b}"': {'a', 'b'},
            'f"{a or b or c}"': {'a', 'b', 'c'},
            'f"{a or (b and c)}"': {'a', 'b', 'c'},
            'f"{original.text or other.text}"': {'original.text', 'other.text'},
        }
        for src, expected in cases.items():
            expr = ast.parse(src).body[0].value
            names = set(ParserRuleProperty.get_names_from_expression(expr))
            assert names == expected

    def test_bind_fstring_boolop(self):
        from kivy.lang import Builder
        root = Builder.load_string(dedent('''
        FloatLayout:
            Label:
                id: original
                text: 'perfect'
            Label:
                id: target1
                text: f"{original.text or 'fallback'}"
            Label:
                id: target2
                text: f"{original.text and 'truthy'}"
            Label:
                id: other
                text: 'backup'
            Label:
                id: target3
                text: f"{original.text or other.text}"
        '''))
        assert root.ids.target1.text == 'perfect'
        assert root.ids.target2.text == 'truthy'
        assert root.ids.target3.text == 'perfect'

        root.ids.original.text = 'changed'
        assert root.ids.target1.text == 'changed'
        assert root.ids.target3.text == 'changed'

        root.ids.original.text = ''
        assert root.ids.target1.text == 'fallback'
        assert root.ids.target2.text == ''
        assert root.ids.target3.text == 'backup'

        root.ids.other.text = 'new backup'
        assert root.ids.target3.text == 'new backup'

    def test_fstring_nested_property_binding(self):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.event import EventDispatcher
        from kivy.properties import NumericProperty, ObjectProperty
        from kivy.lang import Builder

        class Person(EventDispatcher):
            age = NumericProperty()

        class TestContainer(BoxLayout):
            person = ObjectProperty(Person(age=25))

        root = Builder.load_string(dedent('''
        TestContainer:
            Label:
                id: person
                text: f"Person age: {root.person.age}"
        '''))

        assert root.ids.person.text == 'Person age: 25'
        root.person.age = 30
        assert root.ids.person.text == 'Person age: 30'

    def test_sync_keeps_bindings_queued_during_sync(self):
        # Regression test for https://github.com/kivy/kivy/issues/9373
        # A delayed (canvas) binding that gets queued while Builder.sync()
        # is processing must not be dropped, and must keep updating.
        from kivy.factory import Factory
        from kivy.graphics import Rectangle
        from kivy.lang import Builder
        from kivy.properties import NumericProperty
        from kivy.uix.widget import Widget

        class SyncRequeueWidget(Widget):
            a = NumericProperty(0)
            b = NumericProperty(0)

            def set_b(self, value):
                self.b = value
                return value

        Factory.register('SyncRequeueWidget', cls=SyncRequeueWidget)
        try:
            root = Builder.load_string(dedent('''
            SyncRequeueWidget:
                canvas:
                    Rectangle:
                        pos: self.set_b(self.a), 0
                    Rectangle:
                        pos: self.b, 0
            '''))
            Builder.sync()
            rect_a, rect_b = [
                instr for instr in root.canvas.children
                if isinstance(instr, Rectangle)]

            # changing `a` queues the first rectangle; evaluating it during
            # sync changes `b`, which queues the second rectangle mid-sync
            root.a = 10
            Builder.sync()
            assert rect_a.pos == (10, 0)
            # the binding queued mid-sync is not run within the same pass
            assert rect_b.pos == (0, 0)
            # the binding queued during the previous pass runs on the next
            Builder.sync()
            assert rect_b.pos == (10, 0)

            # and the binding on `b` must still be alive afterwards
            root.b = 20
            Builder.sync()
            assert rect_b.pos == (20, 0)
        finally:
            Factory.unregister('SyncRequeueWidget')

    def test_cls_selector_match_rule_name(self):
        from kivy.lang import ParserException

        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <.danger>:
            obj: 'from_danger'

        <TLangClassCustom>:
            obj: 42
        '''))
        wid = TLangClass()
        Builder.apply_rules(wid, 'TLangClassCustom')
        self.assertEqual(wid.obj, 42)

        Builder.apply_rules(wid, '.Danger')
        self.assertEqual(wid.obj, 'from_danger')

        with self.assertRaises(ParserException):
            Builder.load_string('<.>:\n\tobj: 1')

    def test_cls_selector_case_insensitive(self):
        Builder = self.import_builder()
        Builder.load_string(dedent('''
        <.Danger>:
            obj: 'matched'
        '''))
        for cls_val in (['danger'], ['Danger'], ['DANGER']):
            wid = TLangClass()
            wid.cls = cls_val
            Builder.apply(wid)
            self.assertEqual(wid.obj, 'matched')

    def test_cls_selector_in_kv_rule_body(self):
        from kivy.factory import Factory
        from kivy.lang import Builder
        from kivy.properties import BooleanProperty, ListProperty
        from kivy.uix.widget import Widget

        class ClsTestWidget(Widget):
            flag = BooleanProperty(False)
            color = ListProperty([1, 1, 1, 1])

        Factory.register('ClsTestWidget', cls=ClsTestWidget)
        fn = 'test_cls_selector_in_kv_rule_body.kv'
        try:
            root = Builder.load_string(dedent('''
            <.danger>:
                color: 1, 0, 0, 1
                flag: True

            <MyClsWidget@ClsTestWidget>:
                cls: ['danger']

            ClsTestWidget:
                ClsTestWidget:
                    id: c1
                    cls: ['danger']
                ClsTestWidget:
                    id: c2
                    color: 0, 1, 0, 1
                    cls: ['Danger']
                MyClsWidget:
                    id: c3
            '''), filename=fn)
            self.assertEqual(root.ids.c1.color, [1, 0, 0, 1])
            self.assertTrue(root.ids.c1.flag)
            self.assertEqual(root.ids.c2.color, [0, 1, 0, 1])
            self.assertTrue(root.ids.c2.flag)
            self.assertEqual(root.ids.c3.color, [1, 0, 0, 1])
            self.assertTrue(root.ids.c3.flag)

            custom = Factory.MyClsWidget(color=[0, 0, 1, 1])
            self.assertEqual(custom.color, [0, 0, 1, 1])
            self.assertTrue(custom.flag)
        finally:
            Builder.unload_file(fn)
            Factory.unregister('ClsTestWidget')

    def test_cls_selector_dynamic_updates(self):
        from kivy.factory import Factory
        from kivy.graphics import Color, Rectangle
        from kivy.lang import Builder
        from kivy.properties import BooleanProperty, ListProperty, NumericProperty
        from kivy.uix.widget import Widget

        class DynClsWidget(Widget):
            __events__ = ('on_ping',)
            color = ListProperty([1, 1, 1, 1])
            flag = BooleanProperty(False)
            src = NumericProperty(10)
            bound_val = NumericProperty(0)
            pings = NumericProperty(0)

            def on_ping(self, *args):
                pass

        Factory.register('DynClsWidget', cls=DynClsWidget)
        fn = 'test_cls_selector_dynamic_updates.kv'
        try:
            Builder.load_string(dedent('''
            <.a>:
                color: 1, 0, 0, 1
                flag: True

            <.b>:
                color: 0, 1, 0, 1
                bound_val: self.src * 2
                on_ping: self.pings += 1
                canvas.before:
                    Color:
                        rgba: 0, 1, 0, 1
                    Rectangle:
                        pos: self.pos
                        size: self.size

            <.cycle_a>:
                cls: ['cycle_b']
                flag: True

            <.cycle_b>:
                cls: ['cycle_a']
            '''), filename=fn)

            w = DynClsWidget()
            self.assertEqual(w.color, [1, 1, 1, 1])
            self.assertFalse(w.flag)
            self.assertEqual(w.bound_val, 0)

            # Adding 'b' applies properties, bindings, events, and canvas
            w.cls = ['b']
            self.assertEqual(w.color, [0, 1, 0, 1])
            self.assertEqual(w.bound_val, 20)
            w.src = 15
            self.assertEqual(w.bound_val, 30)
            w.dispatch('on_ping')
            self.assertEqual(w.pings, 1)
            self.assertEqual(
                len([i for i in w.canvas.before.children
                     if isinstance(i, (Color, Rectangle))]),
                2,
            )

            # Adding 'a' (defined before 'b') must not duplicate 'b' canvas
            # and must preserve 'b' winning on shared 'color' property
            w.cls.append('a')
            self.assertTrue(w.flag)
            self.assertEqual(w.color, [0, 1, 0, 1])
            self.assertEqual(
                len([i for i in w.canvas.before.children
                     if isinstance(i, (Color, Rectangle))]),
                2,
            )

            # Removing 'b' keeps 'a', removes 'b' canvas/bindings/handlers,
            # and reverts 'color' to 'a'
            w.cls = ['a']
            self.assertEqual(w.color, [1, 0, 0, 1])
            self.assertTrue(w.flag)
            self.assertEqual(w.bound_val, 0)
            w.src = 25
            self.assertEqual(w.bound_val, 0)
            w.dispatch('on_ping')
            self.assertEqual(w.pings, 1)
            self.assertEqual(
                len([i for i in w.canvas.before.children
                     if isinstance(i, (Color, Rectangle))]),
                0,
            )

            # Removing 'a' restores baseline
            w.cls = []
            self.assertEqual(w.color, [1, 1, 1, 1])
            self.assertFalse(w.flag)

            # Cyclic cls rules must not infinite-loop
            w.cls = ['cycle_a']
            self.assertEqual(w.cls, ['cycle_a'])
        finally:
            Builder.unload_file(fn)
            Factory.unregister('DynClsWidget')


if __name__ == '__main__':
    unittest.main()
