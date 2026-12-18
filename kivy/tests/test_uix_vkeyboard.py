import ast
import os
import unittest

import kivy.uix


class VKeyboardAttributesTestCase(unittest.TestCase):
    def test_key_background_attributes_are_declared(self):
        # every self.key_* attribute read by VKeyboard must be declared
        path = os.path.join(os.path.dirname(kivy.uix.__file__),
                            'vkeyboard.py')
        with open(path, encoding='utf-8') as fd:
            tree = ast.parse(fd.read())
        cls = next(n for n in tree.body
                   if isinstance(n, ast.ClassDef) and n.name == 'VKeyboard')
        declared = {
            t.id
            for n in cls.body if isinstance(n, ast.Assign)
            for t in n.targets if isinstance(t, ast.Name)
        }
        used = {
            n.attr
            for n in ast.walk(cls)
            if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name) and n.value.id == 'self'
            and n.attr.startswith('key_background')
        }
        self.assertEqual(used - declared, set())
