
import unittest
from unittest import mock


class VideoTestCase(unittest.TestCase):

    def test_video_unload(self):
        # fix issue https://github.com/kivy/kivy/issues/2275
        # AttributeError: 'NoneType' object has no attribute 'texture'
        from kivy.uix.video import Video
        from kivy.clock import Clock
        from kivy.base import runTouchApp, stopTouchApp
        from kivy import kivy_examples_dir
        from os.path import join, abspath
        source = abspath(join(kivy_examples_dir, "widgets", "cityCC0.mp4"))
        video = Video(source=source, state='play')
        Clock.schedule_once(lambda x: stopTouchApp(), 1)

        def unload_video(video, position):
            if position > 0.01:
                video.unload()
                Clock.schedule_once(lambda x: stopTouchApp(), 0.1)

        video.bind(position=unload_video)
        runTouchApp(video)


class VideoBaseAPITestCase(unittest.TestCase):
    '''Cross-platform tests for the new VideoBase API surface added in
    3.0.0 (options dict, buffering property/event, generate_thumbnail
    classmethod). These exercise the base class directly without
    requiring any specific provider; an AVFoundation-only test module
    covers the macOS provider's actual behaviour.
    '''

    def test_options_default_is_empty_dict(self):
        from kivy.core.video import VideoBase
        vb = VideoBase(filename=None)
        try:
            self.assertEqual(vb.options, {})
        finally:
            vb.unload()

    def test_buffering_default_is_false(self):
        from kivy.core.video import VideoBase
        vb = VideoBase(filename=None)
        try:
            self.assertFalse(vb.buffering)
        finally:
            vb.unload()

    def test_on_buffering_event_registered(self):
        from kivy.core.video import VideoBase
        self.assertIn('on_buffering', VideoBase.__events__)

    def test_on_buffering_dispatches_with_value(self):
        from kivy.core.video import VideoBase
        vb = VideoBase(filename=None)
        seen = []
        try:
            vb.bind(on_buffering=lambda inst, val: seen.append(val))
            vb.dispatch('on_buffering', True)
            vb.dispatch('on_buffering', False)
        finally:
            vb.unload()
        self.assertEqual(seen, [True, False])

    def test_generate_thumbnail_default_returns_none(self):
        from kivy.core.video import VideoBase
        result = VideoBase.generate_thumbnail('does-not-matter.mp4', 0.0)
        self.assertIsNone(result)

    def test_on_error_event_registered(self):
        from kivy.core.video import VideoBase
        self.assertIn('on_error', VideoBase.__events__)

    def test_do_error_stops_then_dispatches_once(self):
        from kivy.core.video import VideoBase
        vb = VideoBase(filename=None)
        events = []
        try:
            vb.bind(on_buffering=lambda inst, val: events.append(
                ('buffering', val)))
            vb.bind(on_error=lambda inst, err: events.append(
                ('error', err, inst.state, inst.buffering)))
            vb.play()
            vb._buffering = True
            vb._do_error('boom')
        finally:
            vb.unload()
        # Buffering is cleared first, then on_error fires once with
        # playback already stopped.
        self.assertEqual(
            events, [('buffering', False), ('error', 'boom', '', False)])

    def test_do_error_without_handler_does_not_raise(self):
        from kivy.core.video import VideoBase
        vb = VideoBase(filename=None)
        try:
            vb.play()
            vb._do_error('boom')
            self.assertEqual(vb.state, '')
        finally:
            vb.unload()


class VideoWidgetErrorTestCase(unittest.TestCase):
    '''on_error on the Video and VideoPlayer widgets, without depending
    on any particular video provider.
    '''

    def test_missing_file_stops_and_dispatches_on_error(self):
        from kivy.uix.video import Video
        video = Video(source='does-not-exist-kivy-test.mp4', state='play')
        errors = []
        video.bind(on_error=lambda inst, err: errors.append(
            (err, inst.state)))
        video._do_video_load()
        self.assertEqual(video.state, 'stop')
        self.assertFalse(video.loaded)
        self.assertEqual(len(errors), 1)
        self.assertIn('does-not-exist-kivy-test.mp4', errors[0][0])
        self.assertEqual(errors[0][1], 'stop')

    def test_core_error_stops_widget(self):
        from kivy.uix.video import Video
        video = Video(state='play')
        errors = []
        video.bind(on_error=lambda inst, err: errors.append(
            (err, inst.state)))
        video._on_error(None, 'decoder missing')
        self.assertEqual(errors, [('decoder missing', 'stop')])

    def test_video_player_forwards_on_error(self):
        from kivy.uix.videoplayer import VideoPlayer
        player = VideoPlayer(source='does-not-exist-kivy-test.mp4',
                             state='play')
        errors = []
        player.bind(on_error=lambda inst, err: errors.append(
            (err, inst.state)))
        player._do_video_load()
        player._video._do_video_load()
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0][1], 'stop')
        self.assertEqual(player.state, 'stop')


class VideoBasePollingTestCase(unittest.TestCase):
    '''How often VideoBase calls _update() (issue 9131).'''

    def _interval(self, **kwargs):
        from kivy.core.video import VideoBase
        with mock.patch('kivy.core.video.Clock') as clock:
            VideoBase(filename=None, **kwargs)
        clock.schedule_interval.assert_called_once()
        return clock.schedule_interval.call_args[0][1]

    def test_polls_every_frame_by_default(self):
        self.assertEqual(self._interval(), 0)

    def test_fps_limits_polling(self):
        self.assertEqual(self._interval(fps=25), 1 / 25)


class VideoWidgetPlaybackTestCase(unittest.TestCase):
    '''The Video and VideoPlayer widgets with a fake core video, so nothing
    here depends on a provider, a decoder or timing.
    '''

    def setUp(self):
        from kivy.core.video import VideoBase
        from kivy.graphics.texture import Texture
        from kivy.base import EventLoop
        EventLoop.ensure_window()

        class FakeVideo(VideoBase):
            length = 20.

            def __init__(self, **kwargs):
                self.calls = []
                self.pos = 0.
                super().__init__(**kwargs)

            def _get_position(self):
                return self.pos

            def _get_duration(self):
                return self.length

            def seek(self, percent, precise=True):
                self.calls.append(('seek', percent))
                self.pos = percent * self.length

            def play(self):
                super().play()
                self.calls.append('play')

            def pause(self):
                super().pause()
                self.calls.append('pause')

            def stop(self):
                super().stop()
                self.calls.append('stop')

            def show_frame(self, pos):
                self.pos = pos
                first = self._texture is None
                if first:
                    self._texture = Texture.create(size=(4, 2))
                    self.dispatch('on_load')
                self.dispatch('on_frame')

        for target, new in (
                ('kivy.uix.video.CoreVideo', FakeVideo),
                ('kivy.uix.video.resource_find', lambda name: name)):
            patcher = mock.patch(target, new)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _video(self, **kwargs):
        from kivy.uix.video import Video
        video = Video(source='clip.mp4', **kwargs)
        video._do_video_load()
        self.addCleanup(video.unload)
        return video

    def _player(self, **kwargs):
        from kivy.uix.videoplayer import VideoPlayer
        player = VideoPlayer(source='clip.mp4', **kwargs)
        player._do_video_load()
        player._video._do_video_load()
        self.addCleanup(player._video.unload)
        return player

    # Issue 8885

    def _check_resume(self, widget, core):
        core.show_frame(5.)
        widget.state = 'pause'
        del core.calls[:]
        widget.state = 'play'
        self.assertEqual(core.calls, ['play'])
        self.assertEqual(core.pos, 5.)

    def test_loop_resumes_after_pause(self):
        for kwargs in ({'eos': 'loop'}, {'options': {'eos': 'loop'}}):
            with self.subTest(kwargs):
                video = self._video(state='play', **kwargs)
                self.assertIs(video.eos, False)
                self.assertEqual(video._video.eos, 'loop')
                self._check_resume(video, video._video)

    def test_player_loop_resumes_after_pause(self):
        player = self._player(state='play', options={'eos': 'loop'})
        self.assertEqual(player._video._video.eos, 'loop')
        self._check_resume(player, player._video._video)

    def test_play_after_eos_restarts(self):
        video = self._video(state='play')
        core = video._video
        core.show_frame(20.)
        core._do_eos()
        self.assertEqual((video.state, video.eos), ('stop', True))
        video.state = 'play'
        self.assertEqual(core.pos, 0.)
        self.assertIs(video.eos, False)

    # Issue 5648

    def test_setting_position_seeks_in_seconds(self):
        video = self._video(state='play')
        core = video._video
        core.show_frame(1.)
        del core.calls[:]
        video.position = 5
        self.assertEqual(core.calls, [('seek', .25)])
        self.assertEqual(core.pos, 5.)

    def test_setting_player_position_seeks_once(self):
        player = self._player(state='play')
        core = player._video._video
        core.show_frame(1.)
        del core.calls[:]
        player.position = 5
        self.assertEqual(core.calls, [('seek', .25)])

    def test_playback_does_not_seek(self):
        player = self._player(state='play')
        core = player._video._video
        del core.calls[:]
        for pos in (0., .1, .2):
            core.show_frame(pos)
            self.assertEqual(player.position, pos)
        self.assertEqual(core.calls, [])

    def test_position_can_be_set_from_a_position_callback(self):
        video = self._video(state='play')
        core = video._video

        def loop_section(instance, value):
            if value > 10:
                instance.position = 5

        video.bind(position=loop_section)
        core.show_frame(1.)
        del core.calls[:]
        core.show_frame(10.5)
        self.assertEqual(core.calls, [('seek', .25)])

    def test_position_past_the_end_is_clamped(self):
        video = self._video()
        video._video.show_frame(1.)
        video.position = 100
        self.assertEqual(video._video.calls[-1], ('seek', 1.))

    def test_position_without_duration(self):
        video = self._video(state='play')
        core = video._video
        core.length = 0
        core.show_frame(1.)
        del core.calls[:]
        video.position = 5
        self.assertEqual(core.calls, [])
        video.position = 0
        self.assertEqual(core.calls, [('seek', 0.)])

    def test_position_before_load_is_ignored(self):
        from kivy.uix.video import Video
        Video().position = 5

    # Issue 4535

    def test_source_is_not_loaded_as_an_image(self):
        from kivy.uix.video import Video
        with mock.patch.object(
                Video, 'set_texture_from_resource') as set_texture:
            video = self._video()
            video.source = 'other.mp4'
        set_texture.assert_not_called()
        self.assertIsNone(video.texture)

    def test_preview_is_loaded_as_an_image(self):
        from kivy.uix.video import Video
        with mock.patch.object(
                Video, 'set_texture_from_resource') as set_texture:
            video = Video(preview='preview.png')
            video.source = 'clip.mp4'
        set_texture.assert_called_once_with('preview.png')

    # Issue 3055

    def test_loaded_is_set_after_the_other_properties(self):
        video = self._video(state='play')
        seen = []
        video.bind(loaded=lambda v, loaded: seen.append(
            (loaded, v.duration, v.position, v.texture)))
        video._video.show_frame(.5)
        self.assertEqual(seen, [(True, 20., .5, video._video.texture)])

    def test_unload_while_loading_leaves_loaded_false(self):
        video = self._video(state='play')
        video.bind(texture=lambda v, texture: v.unload())
        video._video.show_frame(.5)
        self.assertIs(video.loaded, False)
