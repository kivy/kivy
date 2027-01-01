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


class VKeyboardDisabledTestCase(unittest.TestCase):
    def setUp(self):
        from kivy.uix.vkeyboard import VKeyboard
        self.vkeyboard = VKeyboard()
        self.vkeyboard.refresh(True)

    def test_toggling_disabled_keeps_one_label_per_key(self):
        count = len(self.vkeyboard.children)
        self.assertGreater(count, 0)
        for disabled in (True, False, True, False):
            self.vkeyboard.disabled = disabled
            self.assertEqual(len(self.vkeyboard.children), count)

    def test_disabled_keys_use_disabled_image_by_default(self):
        self.assertEqual(
            self.vkeyboard.key_disabled_background_normal,
            'atlas://data/images/defaulttheme/vkeyboard_disabled_key_normal')
