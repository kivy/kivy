from os import mkdir
from os.path import join
from shutil import rmtree
from tempfile import mkdtemp

from kivy.tests.common import GraphicUnitTest, UnitTestTouch


class FileChooserTestCase(GraphicUnitTest):

    def test_filechooserlistview(self):
        from kivy.uix.filechooser import FileChooserListView
        from os.path import expanduser
        r = self.render
        wid = FileChooserListView(path=expanduser('~'))
        r(wid, 2)

    def check_empty_folder(self, cls, container):
        # An empty folder that is the root has no ../ entry either, so there is
        # nothing to add after the entries were cleared.
        path = mkdtemp()
        self.addCleanup(rmtree, path)
        mkdir(join(path, 'empty'))
        open(join(path, 'a.txt'), 'w').close()
        wid = cls(path=path)
        self.render(wid)
        self.advance_frames(5)
        container = wid.layout.ids[container]
        self.assertEqual(len(container.children), 3)

        wid.rootpath = wid.path = join(path, 'empty')
        self.advance_frames(5)
        self.assertEqual(wid.files, [])
        self.assertEqual(
            [e.name for e in container.children if hasattr(e, 'name')], [])

    def test_listview_empty_folder(self):
        from kivy.uix.filechooser import FileChooserListView
        self.check_empty_folder(FileChooserListView, 'treeview')

    def test_iconview_empty_folder(self):
        from kivy.uix.filechooser import FileChooserIconView
        self.check_empty_folder(FileChooserIconView, 'stacklayout')


class FileChooserListViewHighlightTestCase(GraphicUnitTest):
    framecount = 0

    def setUp(self):
        super().setUp()
        from kivy.uix.filechooser import FileChooserListView

        path = mkdtemp()
        self.addCleanup(rmtree, path)
        mkdir(join(path, 'folder'))
        for name in ('a.txt', 'b.txt', 'c.txt', join('folder', 'd.txt')):
            open(join(path, name), 'w').close()
        self.show(FileChooserListView(path=path))

    def show(self, filechooser):
        self.filechooser = filechooser
        self.treeview = self.filechooser.layout.ids.treeview
        self.render(self.filechooser)
        self.advance_frames(5)

    def get_entries(self):
        treeview = self.treeview
        return {
            node.name: node for node in treeview.iterate_all_nodes()
            if node is not treeview.root}

    def get_highlighted(self):
        return sorted(
            name for name, entry in self.get_entries().items()
            if entry.is_selected)

    def click(self, name):
        entry = self.get_entries()[name]
        scrollview = self.filechooser.layout.ids.scrollview
        scrollview.scroll_to(entry, animate=False)
        self.advance_frames(2)
        touch = UnitTestTouch(*entry.to_window(*entry.center))
        touch.touch_down()
        self.advance_frames(2)
        touch.touch_up()
        self.advance_frames(3)

    def test_multiselect(self):
        # https://github.com/kivy/kivy/issues/7554
        self.filechooser.multiselect = True

        self.click('a.txt')
        self.click('b.txt')
        self.assertEqual(self.get_highlighted(), ['a.txt', 'b.txt'])

        self.click('a.txt')
        self.assertEqual(self.get_highlighted(), ['b.txt'])

    def test_multiselect_in_expanded_folder(self):
        self.filechooser.multiselect = True
        self.treeview.toggle_node(self.get_entries()['folder'])
        self.advance_frames(5)

        self.click('a.txt')
        self.click('d.txt')
        self.assertEqual(self.get_highlighted(), ['a.txt', 'd.txt'])

    def test_single_select(self):
        self.click('a.txt')
        self.assertEqual(self.get_highlighted(), ['a.txt'])

        self.click('b.txt')
        self.assertEqual(self.get_highlighted(), ['b.txt'])

    def test_selection_changed_in_on_selection(self):
        from kivy.uix.filechooser import FileChooserListView

        class LimitedFileChooser(FileChooserListView):
            def on_selection(self, *args):
                if len(self.selection) > 2:
                    self.selection = self.selection[:2]

        self.show(LimitedFileChooser(
            path=self.filechooser.path, multiselect=True))
        for name in ('a.txt', 'b.txt', 'c.txt'):
            self.click(name)
        self.assertEqual(self.get_highlighted(), ['a.txt', 'b.txt'])

    def test_selection_set_from_code(self):
        path = join(self.filechooser.path, 'c.txt')
        self.filechooser.selection = [path]
        self.assertEqual(self.get_highlighted(), ['c.txt'])

        self.filechooser.selection = []
        self.assertEqual(self.get_highlighted(), [])
