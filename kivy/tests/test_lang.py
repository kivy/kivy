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

        # the <MyWidget> rule would also apply to MyWidget in other tests
        filename = 'test_kv_python_init.kv'
        self.addCleanup(Builder.unload_file, filename)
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
        '''), filename=filename)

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

    def test_load_utf8_bom(self):
        # editors on Windows can save kv files as UTF-8 with a BOM
        from tempfile import mkstemp
        from kivy.factory import Factory
        from kivy.lang import Builder
        fd, name = mkstemp()
        os.write(fd, dedent('''
        #:import osp os.path
        <TLangBomLabel@Label>:
            text: osp.sep
        TLangBomLabel:
        ''').lstrip().encode('utf-8-sig'))
        os.close(fd)
        try:
            root = Builder.load_file(name)
            assert root.text == os.path.sep
        finally:
            Builder.unload_file(name)
            Factory.unregister('TLangBomLabel')
            os.remove(name)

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

    def test_class_selector_removed(self):
        from kivy.lang import ParserException

        Builder = self.import_builder()
        for kv in ('<.danger>:\n\tobj: 1', '<TLangClass, .danger>:\n\tobj: 1'):
            with self.assertRaises(ParserException) as ctx:
                Builder.load_string(kv)
            self.assertIn('dynamic classes', str(ctx.exception).lower())


if __name__ == '__main__':
    unittest.main()
