'''
Media Foundation video provider tests
=====================================

The provider is compiled only on Windows (when
``c_options['use_mediafoundation']`` is True in ``setup.py``), so these
tests skip everywhere else, and skip on Windows builds without it.
'''

import sys
import time
import unittest
from unittest import mock

import pytest


pytestmark = pytest.mark.skipif(
    sys.platform != 'win32',
    reason='Media Foundation video provider is Windows only',
)


def _try_import_module():
    try:
        from kivy.core.video import video_mediafoundation
        return video_mediafoundation
    except ImportError:
        return None


class VideoMediaFoundationOptionsTestCase(unittest.TestCase):

    def setUp(self):
        self.module = _try_import_module()
        if self.module is None:
            self.skipTest('VideoMediaFoundation not built in this environment')

    def _make(self, options):
        with mock.patch.object(self.module, 'Logger') as logger:
            video = self.module.VideoMediaFoundation(
                filename=None, options=options)
        self.addCleanup(video.unload)
        return video, logger

    def test_eos_in_options_is_not_unknown(self):
        '''The Video widget copies ``eos`` into ``options`` when an app
        sets it, so it must not be reported as an unknown option.
        '''
        video, logger = self._make({'eos': 'loop'})
        logger.warning.assert_not_called()
        self.assertEqual(video.options, {'eos': 'loop'})

    def test_unknown_option_is_warned_not_raised(self):
        video, logger = self._make({'this_key_does_not_exist': 1})
        logger.warning.assert_called_once()
        self.assertIn('this_key_does_not_exist',
                      logger.warning.call_args[0][0])
        self.assertEqual(video.options, {'this_key_does_not_exist': 1})


class VideoMediaFoundationEndOfStreamTestCase(unittest.TestCase):
    '''What happens after the end of a real file.'''

    def setUp(self):
        from os.path import join
        from kivy import kivy_examples_dir
        from kivy.base import EventLoop
        self.module = _try_import_module()
        if self.module is None:
            self.skipTest('VideoMediaFoundation not built in this environment')
        EventLoop.ensure_window()
        self.source = join(kivy_examples_dir, 'widgets', 'cityCC0.mp4')

    def _wait(self, condition, timeout=20):
        from kivy.clock import Clock
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            Clock.tick()
            if condition():
                return True
        return False

    def _play_to_end(self, eos):
        video = self.module.VideoMediaFoundation(
            filename=self.source, eos=eos)
        self.addCleanup(video.unload)
        video.volume = 0
        ends = []
        video.bind(on_eos=lambda *args: ends.append(video.position))
        video.play()
        if not self._wait(lambda: video.texture is not None):
            self.skipTest('Media Foundation cannot play the clip here')
        video.position = video.duration - .2
        self.assertTrue(self._wait(lambda: ends))
        return video, ends

    def _check_plays_from_start(self, video, ends):
        # The end used to be reported again on every poll, which kept the
        # video at 0.
        self.assertTrue(self._wait(lambda: .2 < video.position < 3))
        self.assertEqual(len(ends), 1)
        self.assertEqual(video.state, 'playing')

    def test_loop(self):
        self._check_plays_from_start(*self._play_to_end('loop'))

    def test_replay_after_the_end(self):
        video, ends = self._play_to_end('stop')
        self.assertEqual(video.state, '')
        video.play()
        self._check_plays_from_start(video, ends)
