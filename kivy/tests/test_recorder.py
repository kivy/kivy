import gc
import os
import tempfile
import unittest
import weakref

from types import SimpleNamespace

from kivy.event import EventDispatcher
from kivy.input.recorder import Recorder


class RecorderWindow(EventDispatcher):
    __events__ = ('on_motion', 'on_key_up', 'on_key_down', 'on_keyboard')

    def on_motion(self, *args):
        pass

    def on_key_up(self, *args):
        pass

    def on_key_down(self, *args):
        pass

    def on_keyboard(self, *args):
        pass


class TrackingRecorder(Recorder):

    def __init__(self, **kwargs):
        self.calls = []
        super().__init__(**kwargs)

    def on_keyboard(self, etype, window, key, *args, **kwargs):
        self.calls.append((etype, key))


class RecorderReleaseTest(unittest.TestCase):

    def test_release_removes_all_observers(self):
        window = RecorderWindow()
        recorder = Recorder(window=window)
        for event in window.__events__:
            self.assertEqual(len(window.get_property_observers(event)), 1)
        recorder.release()
        for event in window.__events__:
            with self.subTest(event=event):
                self.assertEqual(window.get_property_observers(event), [])

    def test_released_recorder_no_longer_receives_keys(self):
        window = RecorderWindow()
        recorder = TrackingRecorder(window=window)
        window.dispatch('on_key_down', 65)
        window.dispatch('on_key_up', 65)
        window.dispatch('on_keyboard', 65)
        expected = [('keydown', 65), ('keyup', 65), ('keyboard', 65)]
        self.assertEqual(recorder.calls, expected)
        recorder.release()
        recorder.release()
        window.dispatch('on_key_down', 66)
        window.dispatch('on_key_up', 66)
        window.dispatch('on_keyboard', 66)
        self.assertEqual(recorder.calls, expected)

    def test_release_preserves_other_recorder(self):
        window = RecorderWindow()
        first = TrackingRecorder(window=window)
        second = TrackingRecorder(window=window)
        self.addCleanup(second.release)
        first.release()
        window.dispatch('on_keyboard', 65)
        self.assertEqual(first.calls, [])
        self.assertEqual(second.calls, [('keyboard', 65)])

    def test_released_recorder_can_be_collected(self):
        window = RecorderWindow()
        recorder = Recorder(window=window)
        reference = weakref.ref(recorder)
        recorder.release()
        del recorder
        gc.collect()
        self.assertIsNone(reference())


class RecorderFileTest(unittest.TestCase):

    def test_non_ascii_key_survives_record_and_play(self):
        window = RecorderWindow()
        with tempfile.TemporaryDirectory() as tmp:
            recorder = Recorder(
                window=window, filename=os.path.join(tmp, 'recorder.kvi'))
            self.addCleanup(recorder.release)
            recorder.record = True
            for codepoint in 'ü名':
                recorder.on_keyboard(
                    'keydown', window, 1, codepoint=codepoint)
            recorder.record = False

            recorder.play = True
            codepoints = [event[3]['codepoint']
                          for event in recorder.play_data]
            recorder.play = False
        self.assertEqual(codepoints, ['ü', '名'])


class ModuleStartStopTest(unittest.TestCase):

    def test_stop_unbinds_module_key_handler(self):
        from kivy.modules import recorder as recorder_module
        window = RecorderWindow()
        with tempfile.TemporaryDirectory() as tmp:
            filename = os.path.join(tmp, 'recorder.kvi')
            ctx = SimpleNamespace(config={'filename': filename})
            recorder_module.start(window, ctx)
            self.assertEqual(
                len(window.get_property_observers('on_key_down')), 2)
            # F8 through the module binding starts recording and creates the file
            window.dispatch('on_key_down', 289)
            self.assertTrue(ctx.recorder.record)
            self.assertTrue(os.path.exists(filename))
            ctx.recorder.record = False

            recorder_module.stop(window, ctx)
            self.assertEqual(window.get_property_observers('on_key_down'), [])
            # F8 after stop must not restart recording or recreate the file
            os.unlink(filename)
            window.dispatch('on_key_down', 289)
            self.assertFalse(ctx.recorder.record)
            self.assertFalse(os.path.exists(filename))
            # and the recorder is no longer retained by the window
            reference = weakref.ref(ctx.recorder)
            del ctx.recorder
            del ctx.key_handler
            gc.collect()
            self.assertIsNone(reference())


if __name__ == '__main__':
    unittest.main()
