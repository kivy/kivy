'''
Accordion unit tests
====================
'''

import unittest


class AccordionItemTitleTestCase(unittest.TestCase):
    '''Tests for the new :attr:`AccordionItem.title_class` API
    (added in 3.0.0 to replace the removed deprecated KV templates
    ``title_template`` / ``title_args``).
    '''

    def test_default_title_class(self):
        from kivy.uix.accordion import AccordionItem, AccordionItemTitle
        item = AccordionItem()
        self.assertIs(item.title_class, AccordionItemTitle)

    def test_string_title_class_resolved_via_factory(self):
        from kivy.uix.accordion import AccordionItem, AccordionItemTitle
        item = AccordionItem(title='hello')
        item.title_class = 'AccordionItemTitle'
        self.assertIs(item.title_class, AccordionItemTitle)

    def test_custom_python_title_class(self):
        from kivy.uix.accordion import AccordionItem, AccordionItemTitle

        class MyTitle(AccordionItemTitle):
            pass

        item = AccordionItem(title='hi', title_class=MyTitle)
        self.assertIs(item.title_class, MyTitle)

    def test_accordion_basic_construction(self):
        # Smoke test: building an Accordion with AccordionItems still works
        # end-to-end after the templates removal.
        from kivy.uix.accordion import Accordion, AccordionItem
        from kivy.uix.label import Label

        acc = Accordion()
        for x in range(3):
            it = AccordionItem(title='Title %d' % x)
            it.add_widget(Label(text='content %d' % x))
            acc.add_widget(it)
        self.assertEqual(len(acc.children), 3)
        for it in acc.children:
            self.assertIsInstance(it, AccordionItem)

    def _widths(self, acc):
        """Run the layout and the animations of acc. Return the total width
        of its items after each frame.
        """
        import time
        from kivy.clock import Clock

        widths = []
        timeout = time.monotonic() + 5
        done = False
        while not done and time.monotonic() < timeout:
            Clock.tick()
            done = all(it.collapse_alpha == float(it.collapse)
                       for it in acc.children)
            widths.append(sum(it.width for it in acc.children))
            time.sleep(0.01)
        # the layout for the last step of the animation
        Clock.tick()
        widths.append(sum(it.width for it in acc.children))
        return widths

    def _make_open_item_class(self):
        from kivy.properties import BooleanProperty
        from kivy.uix.accordion import AccordionItem

        class OpenItem(AccordionItem):
            collapse = BooleanProperty(False)

        return OpenItem

    def test_add_open_item(self):
        # Python code sets collapse before the item is added.
        from kivy.uix.accordion import Accordion, AccordionItem

        acc = Accordion(size=(400, 100), min_space=50, anim_duration=0.05)
        items = [AccordionItem(collapse=x != 1) for x in range(3)]
        for item in items:
            acc.add_widget(item)
        self._widths(acc)
        self.assertEqual([it.collapse for it in items], [True, False, True])
        self.assertEqual([it.width for it in items], [50, 300, 50])

    def test_add_several_open_items(self):
        from kivy.uix.accordion import Accordion, AccordionItem

        acc = Accordion(size=(400, 100), min_space=50, anim_duration=0.05)
        items = [AccordionItem(collapse=False) for x in range(2)]
        for item in items:
            acc.add_widget(item)
        self.assertLessEqual(max(self._widths(acc)), 400.01)
        self.assertEqual([it.collapse for it in items], [True, False])
        self.assertEqual([it.width for it in items], [50, 350])

    def test_add_open_item_while_another_is_open(self):
        from kivy.uix.accordion import Accordion, AccordionItem

        acc = Accordion(size=(400, 100), min_space=50, anim_duration=0.05)
        items = [AccordionItem() for x in range(2)]
        for item in items:
            acc.add_widget(item)
        self._widths(acc)

        new_item = AccordionItem(collapse=False)
        acc.add_widget(new_item)
        self.assertLessEqual(max(self._widths(acc)), 400.01)
        self.assertEqual([it.collapse for it in items], [True, True])
        self.assertEqual(new_item.width, 300)

    def test_open_item_in_kv_rule_of_accordion(self):
        # These items are added during Accordion.__init__().
        from textwrap import dedent
        from kivy.lang import Builder
        from kivy.uix.accordion import Accordion

        OpenItem = self._make_open_item_class()  # noqa: F841

        class OpenItemAccordion(Accordion):
            pass

        Builder.load_string(dedent("""
            <OpenItemAccordion>:
                anim_duration: 0.05
                AccordionItem:
                OpenItem:
            """), filename='test_uix_accordion.kv')
        try:
            acc = OpenItemAccordion()
            self._widths(acc)
        finally:
            Builder.unload_file('test_uix_accordion.kv')
        # children are in reverse order
        self.assertEqual([it.collapse for it in acc.children], [False, True])

    def test_kv_collapse_of_open_item(self):
        # kv sets collapse after the item is added.
        from textwrap import dedent
        from kivy.lang import Builder

        OpenItem = self._make_open_item_class()  # noqa: F841

        acc = Builder.load_string(dedent("""
            Accordion:
                anim_duration: 0.05
                OpenItem:
                OpenItem:
                    collapse: True
            """))
        self._widths(acc)
        self.assertEqual([it.collapse for it in acc.children], [True, False])

    def test_title_template_removed(self):
        # title_template was removed; instantiating with it should raise.
        from kivy.uix.accordion import AccordionItem
        with self.assertRaises(Exception):
            AccordionItem(title_template='AccordionItemTitle')


if __name__ == '__main__':
    unittest.main()
