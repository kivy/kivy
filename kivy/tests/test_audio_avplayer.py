"""Tests for kivy.core.audio_output.audio_avplayer.

The provider imports rubicon-objc lazily through ``_objc()``, so most tests
replace that helper with fakes and run on any platform. The fake queue
holds playback commands until ``run()``. ``audio_avplayer.py`` registers
itself with the global ``SoundLoader`` on import, so it is loaded by file
path and the registry is restored afterwards, as in
``test_audio_android.py``. The tests at the end use the real AVFoundation
and only run on macOS.
"""

import gc
import importlib.machinery
import importlib.util
import math
import os
import struct
import sys
import time
import types
import wave
import weakref
from pathlib import Path

import pytest

_MODULE_PATH = (
    Path(__file__).parent.parent / "core" / "audio_output" /
    "audio_avplayer.py"
)
_FIXTURES = Path(__file__).parent / "audio_fixtures"


class _FakePlayer:
    def __init__(self, path):
        self.path = path
        self.calls = []
        self.enableRate = False
        self.rate = 1.0
        self.volume = 1.0
        self.numberOfLoops = 0
        self.delegate = None
        self._current_time = 0.0
        self.duration = 2.5
        self.play_result = True
        self.playing = False

    def prepareToPlay(self):
        self.calls.append(("prepareToPlay", self.enableRate))
        return True

    def isPlaying(self):
        return self.playing

    def play(self):
        self.calls.append(("play",))
        self.playing = self.play_result
        return self.play_result

    def pause(self):
        self.calls.append(("pause",))
        self.playing = False

    def stop(self):
        self.calls.append(("stop",))
        self.playing = False

    @property
    def currentTime(self):
        return self._current_time

    @currentTime.setter
    def currentTime(self, value):
        self.calls.append(("currentTime", value))
        self._current_time = value


class _FakeDelegate:
    created = []

    @classmethod
    def alloc(cls):
        return cls()

    def init(self):
        type(self).created.append(self)
        self.sound = None
        self.token = None
        return self


class _FakeObjC:
    def __init__(self):
        self.players = []
        self.queue = []
        self.Delegate = _FakeDelegate
        _FakeDelegate.created = []

    def open_player(self, path):
        if path.endswith(".ogg"):
            return None, "unsupported file type (OSStatus 'typ?')"
        player = _FakePlayer(path)
        self.players.append(player)
        return player, None

    def enqueue(self, fn):
        self.queue.append(fn)

    def run(self):
        while self.queue:
            self.queue.pop(0)()


@pytest.fixture
def media(tmp_path):
    def path(name="a.m4a"):
        p = tmp_path / name
        p.touch()
        return str(p)
    return path


@pytest.fixture
def module():
    with _load_module() as module:
        yield module


def _load_module(rubicon_installed=True):
    """Load a fresh ``audio_avplayer`` and restore the registry after."""
    from contextlib import contextmanager

    @contextmanager
    def loader():
        from kivy.core.audio_output import SoundLoader

        saved_classes = list(SoundLoader._classes)
        saved_by_name = dict(SoundLoader._loaders_by_name)
        saved_rubicon = sys.modules.get("rubicon", False)
        if rubicon_installed:
            if saved_rubicon is False:
                fake = types.ModuleType("rubicon")
                fake.__spec__ = importlib.machinery.ModuleSpec(
                    "rubicon", None)
                sys.modules["rubicon"] = fake
        else:
            sys.modules["rubicon"] = None
        try:
            spec = importlib.util.spec_from_file_location(
                "audio_avplayer", _MODULE_PATH)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            objc = _FakeObjC()
            module._objc = lambda: objc
            module.objc = objc
            yield module
        finally:
            SoundLoader._classes = saved_classes
            SoundLoader._loaders_by_name = saved_by_name
            if saved_rubicon is False:
                sys.modules.pop("rubicon", None)
            else:
                sys.modules["rubicon"] = saved_rubicon
    return loader()


class _Events(list):
    def __init__(self, sound):
        super().__init__()
        sound.bind(on_play=lambda *a: self.append("on_play"),
                   on_stop=lambda *a: self.append("on_stop"),
                   on_eos=lambda *a: self.append("on_eos"),
                   on_error=lambda *a: self.append("on_error"))


def _load(module, path, **kwargs):
    sound = module.SoundAvplayer(source=path, **kwargs)
    # Callbacks run at once instead of on the next Clock frame.
    sound._post = lambda callback, *args: callback(*args)
    module.objc.run()
    return sound


def test_module_is_ignored_without_rubicon():
    with pytest.raises(ImportError, match="rubicon-objc"):
        with _load_module(rubicon_installed=False):
            pass


def test_rubicon_is_not_needed_until_load(module):
    def fail():
        raise AssertionError("_objc() called before load()")

    module._objc = fail
    assert "m4a" in module.SoundAvplayer.extensions()
    module.SoundAvplayer()


def test_load_configures_the_player(module, media):
    sound = module.SoundAvplayer(
        source=media(), volume=0.5, pitch=1.5, loop=True)
    player = sound._avplayer
    assert player.enableRate
    assert player.delegate is sound._delegate
    assert sound._delegate.sound is sound
    assert sound._delegate.token == sound._generation
    assert sound.length == 2.5
    # prepareToPlay and the settings are applied on the queue
    assert player.calls == []
    module.objc.run()
    assert player.calls == [("prepareToPlay", True)]
    assert player.rate == 1.5
    assert player.volume == 0.5
    assert player.numberOfLoops == -1


@pytest.mark.parametrize("pitch, rate", [(3.0, 2.0), (0.25, 0.5)])
def test_pitch_is_clamped(module, media, pitch, rate):
    sound = _load(module, media(), pitch=pitch)
    assert sound._avplayer.rate == rate


def test_missing_file_raises(module, tmp_path):
    from kivy.core.audio_output import SoundLoadError
    with pytest.raises(SoundLoadError, match="No such file"):
        module.SoundAvplayer(source=str(tmp_path / "missing.m4a"))


def test_unopenable_file_raises_with_the_reason(module, media):
    from kivy.core.audio_output import SoundLoadError
    with pytest.raises(SoundLoadError, match="unsupported file type"):
        module.SoundAvplayer(source=media("a.ogg"))


def test_source_change_releases_the_old_player(module, media):
    sound = _load(module, media("a.m4a"))
    first, first_delegate = sound._avplayer, sound._delegate
    sound.source = media("b.m4a")
    module.objc.run()
    second = sound._avplayer
    assert first.delegate is None
    assert ("stop",) in first.calls
    assert second.delegate is sound._delegate
    assert sound._delegate is not first_delegate
    assert sound._delegate.token == sound._generation


def test_play_from_stopped(module, media):
    sound = _load(module, media())
    events = _Events(sound)
    sound.play()
    assert sound.state == "play"
    assert events == ["on_play"]
    module.objc.run()
    assert sound._avplayer.playing


def test_commands_coalesce_into_one_queued_block(module, media):
    sound = _load(module, media())
    sound.play()
    sound.pause()
    sound.resume()
    sound.seek(0.4)
    sound.volume = 0.3
    assert len(module.objc.queue) == 1
    assert sound.get_pos() == 0.4
    module.objc.run()
    player = sound._avplayer
    assert player.calls.count(("play",)) == 1
    assert player.playing
    assert player.currentTime == 0.4
    assert player.volume == 0.3


def test_pause_keeps_the_position_it_reports(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    player = sound._avplayer
    player.currentTime = 0.7
    sound.pause()
    assert sound.state == "pause"
    # the player runs on until the queue pauses it
    player.currentTime = 0.75
    assert sound.get_pos() == 0.7
    module.objc.run()
    assert not player.playing
    assert player.currentTime == 0.7
    assert sound.get_pos() == 0.7
    sound.resume()
    module.objc.run()
    assert player.playing
    assert player.currentTime == 0.7


@pytest.mark.parametrize("pause", [False, True])
def test_play_restarts_from_the_beginning(module, media, pause):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    sound._avplayer.currentTime = 1.2
    if pause:
        sound.pause()
    events = _Events(sound)
    sound.play()
    assert events == ["on_stop", "on_play"]
    assert sound.get_pos() == 0
    module.objc.run()
    player = sound._avplayer
    assert player.playing
    assert player.currentTime == 0
    # stop() before the rewind: assigning currentTime while playing
    # does not move a WAV on macOS 26.
    assert player.calls[-3:] == [("stop",), ("currentTime", 0.), ("play",)]


def test_restart_of_paused_player_stops_before_rewinding(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    player = sound._avplayer
    player.currentTime = 0.4
    sound.pause()
    module.objc.run()
    player.calls.clear()
    sound.play()
    module.objc.run()
    assert player.calls == [
        ("stop",), ("currentTime", 0.), ("play",)]
    assert player.currentTime == 0
    assert player.playing


def test_failed_play_dispatches_on_error(module, media):
    sound = _load(module, media("damaged.flac"))
    sound._avplayer.play_result = False
    events = _Events(sound)
    sound.play()
    module.objc.run()
    assert sound.state == "stop"
    assert events == ["on_play", "on_error"]


def test_stop_rewinds_and_dispatches_once(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    sound._avplayer.currentTime = 1.25
    events = _Events(sound)
    sound.stop()
    sound.stop()
    module.objc.run()
    assert not sound._avplayer.playing
    assert sound._avplayer.currentTime == 0.0
    assert sound.state == "stop"
    assert events == ["on_stop"]


def test_stop_when_paused_stops_the_player(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    sound._avplayer.currentTime = 0.5
    sound.pause()
    module.objc.run()
    sound._avplayer.calls.clear()
    sound.stop()
    module.objc.run()
    assert ("stop",) in sound._avplayer.calls
    assert sound._avplayer.currentTime == 0.0


def _played(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    # the end isn't early (see Sound._ended_early)
    sound._start_mark = None
    sound._avplayer.playing = False
    return sound, _Events(sound)


def test_end_of_sound_dispatches_on_eos(module, media):
    sound, events = _played(module, media)
    sound._on_finished(sound._generation, sound._starts, True)
    sound._on_finished(sound._generation, sound._starts, True)
    assert sound.state == "stop"
    assert events == ["on_eos", "on_stop"]


def test_end_before_a_pending_command_is_ignored(module, media):
    sound, events = _played(module, media)
    sound.seek(0.2)
    sound._on_finished(sound._generation, sound._starts, True)
    assert sound.state == "play"
    assert events == []
    module.objc.run()
    assert sound._avplayer.playing
    assert sound._avplayer.currentTime == 0.2


def test_end_reported_before_a_restart_is_ignored(module, media):
    # The player ends and AVFoundation reports it, but before Kivy's next
    # frame delivers the report, a seek has started the player again.
    sound, events = _played(module, media)
    starts = sound._starts
    sound.seek(0.2)
    module.objc.run()
    assert sound._avplayer.playing
    sound._on_finished(sound._generation, starts, True)
    assert sound.state == "play"
    assert events == []


def test_end_from_an_unloaded_player_is_ignored(module, media):
    sound, events = _played(module, media)
    sound._on_finished(sound._generation - 1, sound._starts, True)
    assert sound.state == "play"
    assert events == []


def test_unsuccessful_end_dispatches_on_error(module, media):
    sound, events = _played(module, media)
    sound._on_finished(sound._generation, sound._starts, False)
    assert sound.state == "stop"
    assert events == ["on_error"]


def test_decode_error_dispatches_on_error(module, media):
    sound, events = _played(module, media)
    sound._on_decode_error(sound._generation, "bad packet")
    module.objc.run()
    assert sound.state == "stop"
    assert events == ["on_error"]
    assert not sound._avplayer.playing


def test_unload_releases_the_player(module, media):
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    player, delegate = sound._avplayer, sound._delegate
    events = _Events(sound)
    sound.unload()
    assert events == ["on_stop"]
    assert sound._avplayer is None
    module.objc.run()
    assert not player.playing
    assert player.delegate is None
    # a callback the old player sent before the release is dropped
    sound.source = media("b.m4a")
    sound.play()
    sound._on_finished(delegate.token, sound._starts, True)
    assert sound.state == "play"


def test_properties_update_the_player(module, media):
    sound = _load(module, media())
    sound.loop = True
    sound.pitch = 0.75
    sound.volume = 0.25
    sound.seek(1.5)
    module.objc.run()
    player = sound._avplayer
    assert player.numberOfLoops == -1
    assert player.rate == 0.75
    assert player.volume == 0.25
    assert player.currentTime == 1.5
    assert sound.get_pos() == 1.5


@pytest.mark.parametrize("category, expected", [
    (None, ("AVAudioSessionCategoryPlayback", 0x3)),
    ("ambient", ("AVAudioSessionCategoryAmbient", 0x1)),
    ("soloambient", ("AVAudioSessionCategorySoloAmbient", 0)),
    ("playback", ("AVAudioSessionCategoryPlayback", 0x2)),
    ("bogus", ("AVAudioSessionCategoryPlayback", 0x3)),
])
def test_session_category_follows_sdl3(module, monkeypatch, category,
                                       expected):
    if category is None:
        monkeypatch.delenv("KIVY_AUDIO_CATEGORY", raising=False)
    else:
        monkeypatch.setenv("KIVY_AUDIO_CATEGORY", category)
    calls = []
    module.objc.set_session_category = lambda *args: calls.append(args)
    module._check_session()
    module._check_session()
    assert calls == [expected]


def test_session_category_is_set_before_prepare_to_play(module, media,
                                                        monkeypatch):
    monkeypatch.setattr(module, "platform", "ios")
    monkeypatch.setattr(module, "_session_checked", False)
    sound = module.SoundAvplayer(source=media())
    player = sound._avplayer
    module.objc.set_session_category = (
        lambda *args: player.calls.append(("category",)))
    module.objc.run()
    assert player.calls == [("category",), ("prepareToPlay", True)]


# Real AVFoundation (macOS only)

_needs_avfoundation = pytest.mark.skipif(
    sys.platform != "darwin" or importlib.util.find_spec("rubicon") is None,
    reason="needs macOS and rubicon-objc")
_needs_audio = pytest.mark.skipif(
    os.environ.get("KIVY_TEST_AUDIO") == "0",
    reason="Audio is not available")


def _write_tone(path, seconds, rate=44100):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i /
                                                  rate)))
            for i in range(int(seconds * rate))))


def _drain():
    from kivy.core.audio_output import audio_avplayer
    audio_avplayer._objc().queue.waitUntilAllOperationsAreFinished()


@_needs_avfoundation
def test_real_load_reports_length(tmp_path):
    from kivy.core.audio_output import audio_avplayer

    path = tmp_path / "tone.wav"
    _write_tone(path, 0.5)
    sound = audio_avplayer.SoundAvplayer(source=str(path))
    try:
        assert sound._avplayer is not None
        assert sound.length == pytest.approx(0.5, abs=0.01)
    finally:
        sound.unload()


@_needs_avfoundation
def test_real_load_error_names_the_cause():
    from kivy.core.audio_output import SoundLoadError, audio_avplayer

    with pytest.raises(SoundLoadError, match=r"unsupported file type"):
        audio_avplayer.SoundAvplayer(source=str(_FIXTURES / "notaudio.wav"))


@_needs_avfoundation
@_needs_audio
def test_real_play_and_stop(tmp_path):
    from kivy.core.audio_output import audio_avplayer

    path = tmp_path / "tone.wav"
    _write_tone(path, 2.0)
    sound = audio_avplayer.SoundAvplayer(source=str(path))
    try:
        sound.play()
        assert sound.state == "play"
        # The queue starts the player a little later; on CI runners
        # without a sound device, more than 0.3 s later.
        deadline = time.monotonic() + 2
        while sound.get_pos() <= 0 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert sound.get_pos() > 0
        sound.stop()
        assert sound.state == "stop"
        assert sound.get_pos() == 0
    finally:
        sound.unload()


@_needs_avfoundation
@_needs_audio
def test_real_unload_cycles_release_the_delegates():
    from kivy.core.audio_output import audio_avplayer

    delegates = []
    for _ in range(50):
        sound = audio_avplayer.SoundAvplayer(
            source=str(_FIXTURES / "short1.wav"), volume=0.1)
        sound.play()
        delegates.append(weakref.ref(sound._delegate))
        sound.unload()
    _drain()
    del sound
    # The queue releases a finished operation, and the references its block
    # holds, a little after waitUntilAllOperationsAreFinished returns; and
    # AVFoundation may still hold a delegate in a block on the main queue,
    # which only runs with the main run loop.
    from rubicon.objc import ObjCClass
    run_loop = ObjCClass("NSRunLoop").currentRunLoop
    NSDate = ObjCClass("NSDate")
    deadline = time.monotonic() + 5
    while True:
        gc.collect()
        alive = [ref for ref in delegates if ref() is not None]
        if not alive or time.monotonic() > deadline:
            break
        run_loop.runUntilDate(NSDate.dateWithTimeIntervalSinceNow(0.02))
    assert alive == []
