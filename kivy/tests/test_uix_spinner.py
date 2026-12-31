'''
uix.spinner tests
=================
'''

from kivy.tests.common import GraphicUnitTest
from kivy.uix.spinner import Spinner


class SpinnerSyncHeightTestCase(GraphicUnitTest):
    framecount = 0

    @staticmethod
    def option_heights(spinner):
        return [
            option.height for option in spinner._dropdown.container.children]

    def test_sync_height_when_created(self):
        spinner = Spinner(values=('a', 'b'), height=70, sync_height=True)
        self.assertEqual(self.option_heights(spinner), [70, 70])
        spinner.height = 80
        self.assertEqual(self.option_heights(spinner), [80, 80])

    def test_sync_height_changed_later(self):
        spinner = Spinner(values=('a', 'b'), height=70)
        default_heights = self.option_heights(spinner)
        self.assertNotIn(70, default_heights)

        spinner.sync_height = True
        self.assertEqual(self.option_heights(spinner), [70, 70])

        spinner.sync_height = False
        self.assertEqual(self.option_heights(spinner), default_heights)
