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
import subprocess
import sys
import textwrap
import time
import types
import wave
import weakref
from pathlib import Path

import pytest

from kivy.tests.audio_common import timeout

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
        # At its end, which the main run loop hasn't reported yet.
        self.end_unreported = False
        self.ignores_play = False

    def prepareToPlay(self):
        self.calls.append(("prepareToPlay", self.enableRate))
        return True

    def isPlaying(self):
        return self.playing

    def play(self):
        self.calls.append(("play",))
        if not self.ignores_play:
            self.playing = self.play_result
        return self.play_result

    def pause(self):
        self.calls.append(("pause",))
        self.playing = self.ignores_play = False

    def stop(self):
        self.calls.append(("stop",))
        self.playing = self.ignores_play = False

    def reach_end(self):
        # As measured on macOS 26: until the end is reported, play() does
        # nothing, or after stop() or pause(), plays until the report.
        self.playing = False
        self._current_time = 0.
        self.end_unreported = self.ignores_play = True

    def report_end(self):
        if self.end_unreported:
            self.playing = self.end_unreported = self.ignores_play = False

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


class _FakeStream:
    def __init__(self, url, sound):
        self.url = url
        self.token = sound._generation
        self.calls = []
        self.state = "unknown"
        self.error_text = "Could not connect to the server."
        self.live = False
        self.length = 0.
        self.pos = 0.
        self.volume = None
        self.rate = None
        self.playing = False
        self.seeks = []
        self.closed = False

    def renew(self):
        self.calls.append(("renew",))
        self.state = "unknown"

    def status(self):
        return self.state

    def error(self):
        return self.error_text

    def is_live(self):
        return self.live

    def duration(self):
        return self.length

    def position(self):
        return self.pos

    def play(self, rate):
        self.calls.append(("play", rate))
        self.playing = True
        self.rate = rate

    def pause(self):
        self.calls.append(("pause",))
        self.playing = False

    def set_rate(self, rate):
        self.rate = rate

    def set_volume(self, volume):
        self.volume = volume

    def seek(self, position, seek_id):
        self.seeks.append((position, seek_id))

    def close(self):
        self.closed = True
        self.playing = False


class _FakeObjC:
    def __init__(self):
        self.players = []
        self.streams = []
        self.queue = []
        self.Delegate = _FakeDelegate
        _FakeDelegate.created = []

    def Stream(self, url, sound):
        stream = _FakeStream(url, sound)
        self.streams.append(stream)
        return stream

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


class _FakeClock:
    def schedule_interval(self, callback, interval):
        return types.SimpleNamespace(cancel=lambda: None)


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
            # Tests call the status check themselves; the real Clock would
            # keep calling it after the test.
            module.Clock = _FakeClock()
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
    """A sound the player is playing, and the events from then on."""
    sound = _load(module, media())
    sound.play()
    module.objc.run()
    return sound, _Events(sound)


def _reach_end(sound):
    # The end isn't early (see Sound._ended_early).
    sound._start_mark = None
    sound._avplayer.reach_end()


def _report_end(module, sound, successfully=True):
    sound._avplayer.report_end()
    sound._on_native_end(sound._generation, successfully)
    module.objc.run()


def test_end_of_sound_dispatches_on_eos(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    _report_end(module, sound)
    _report_end(module, sound)
    assert sound.state == "stop"
    assert events == ["on_eos", "on_stop"]


@pytest.mark.parametrize("command, position", [
    (lambda sound: sound.seek(0.2), 0.2),
    (lambda sound: sound.play(), 0.),
    (lambda sound: (sound.stop(), sound.play()), 0.),
    (lambda sound: (sound.pause(), sound.seek(0.2), sound.resume()), 0.2),
])
@pytest.mark.parametrize("apply_each", [False, True])
def test_restart_before_the_end_is_reported(module, media, command, position,
                                            apply_each):
    # The player ends, but the main run loop reports it only after a command
    # has started the sound again. The report used to count as the end of
    # the new start, which looked like damaged audio (on_error).
    sound, events = _played(module, media)
    _reach_end(sound)
    if apply_each:
        schedule = sound._schedule
        sound._schedule = lambda: (schedule(), module.objc.run())
    command(sound)
    module.objc.run()
    del events[:]
    assert sound.get_pos() == position
    _report_end(module, sound)
    assert sound.state == "play"
    assert events == []
    assert sound._avplayer.playing
    assert sound._avplayer.currentTime == position
    # the new start's own end still counts
    _reach_end(sound)
    _report_end(module, sound)
    assert events == ["on_eos", "on_stop"]


def test_stop_before_the_end_is_reported(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    sound.stop()
    module.objc.run()
    _report_end(module, sound)
    assert sound.state == "stop"
    assert events == ["on_stop"]
    assert not sound._avplayer.playing
    sound.play()
    module.objc.run()
    assert sound._avplayer.playing


def test_end_while_a_seek_is_applied(module, media):
    # The player ends between the check whether it plays and the seek.
    sound, events = _played(module, media)
    player = sound._avplayer
    player.currentTime = 2.4
    is_playing = player.isPlaying

    def end_after_this_check():
        player.isPlaying = is_playing
        result = is_playing()
        player.reach_end()
        return result

    player.isPlaying = end_after_this_check
    sound.seek(0.2)
    module.objc.run()
    _report_end(module, sound)
    assert player.playing
    assert player.currentTime == 0.2
    assert events == []


def test_play_after_the_system_stopped_the_player(module, media):
    # A phone call on iOS, for example: no end will be reported.
    sound, events = _played(module, media)
    sound._avplayer.currentTime = 0.7
    sound._avplayer.playing = False
    sound.play()
    module.objc.run()
    assert sound._avplayer.playing
    assert sound._avplayer.currentTime == 0


def test_end_of_an_unloaded_player_does_not_block_the_next(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    sound.play()
    module.objc.run()
    sound.source = media("b.m4a")
    sound.play()
    module.objc.run()
    assert sound._avplayer.playing
    _reach_end(sound)
    del events[:]
    _report_end(module, sound)
    assert events == ["on_eos", "on_stop"]


def test_command_after_the_end_was_checked_wins(module, media):
    # The queue sees the player at its end, but before Kivy's next frame
    # delivers that, a seek arrives.
    sound, events = _played(module, media)
    posted = []
    sound._post = lambda callback, *args: posted.append((callback, args))
    _reach_end(sound)
    _report_end(module, sound)
    assert len(posted) == 1
    sound.seek(0.2)
    module.objc.run()
    callback, args = posted[0]
    callback(*args)
    assert sound.state == "play"
    assert sound._avplayer.playing
    assert events == []


def test_setting_after_the_end_does_not_start_the_player(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    sound.volume = 0.3
    module.objc.run()
    assert not sound._avplayer.playing
    _report_end(module, sound)
    assert events == ["on_eos", "on_stop"]


def test_end_from_an_unloaded_player_is_ignored(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    sound._on_native_end(sound._generation - 1, True)
    module.objc.run()
    assert sound.state == "play"
    assert events == []


def test_unsuccessful_end_dispatches_on_error(module, media):
    sound, events = _played(module, media)
    _reach_end(sound)
    _report_end(module, sound, successfully=False)
    assert sound.state == "stop"
    assert events == ["on_error"]


def test_decode_error_dispatches_on_error(module, media):
    sound, events = _played(module, media)
    sound._on_decode_error(sound._generation, "bad packet")
    module.objc.run()
    assert sound.state == "stop"
    assert events == ["on_error"]
    assert not sound._avplayer.playing


def test_play_after_a_decode_error(module, media):
    # The error may come instead of an end; play() must not wait for one.
    sound, events = _played(module, media)
    sound._avplayer.playing = False
    sound._avplayer._current_time = 0.
    sound._on_decode_error(sound._generation, "bad packet")
    module.objc.run()
    sound.play()
    module.objc.run()
    assert sound._avplayer.playing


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
    sound._on_native_end(delegate.token, True)
    module.objc.run()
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


# Streams

_URL = "https://example.com/a.mp3"


def _open(module, ready=True, **kwargs):
    sound = module.SoundAvplayer(source=_URL, **kwargs)
    sound._post = lambda callback, *args: callback(*args)
    stream = module.objc.streams[-1]
    if ready:
        stream.state = "ready"
        stream.length = 30.
        sound._check_stream_status(0)
    return sound, stream


def _playing(module):
    sound, stream = _open(module)
    sound.play()
    # the end isn't early (see Sound._ended_early)
    sound._start_mark = None
    return sound, stream, _Events(sound)


def test_session_category_is_set_before_a_stream_opens(module,
                                                       monkeypatch):
    monkeypatch.setattr(module, "platform", "ios")
    monkeypatch.setattr(module, "_session_checked", False)
    order = []
    open_stream = module.objc.Stream
    module.objc.set_session_category = lambda *args: order.append("category")
    module.objc.Stream = lambda *args: order.append("stream") or open_stream(
        *args)
    module.SoundAvplayer(source=_URL)
    assert order == ["category", "stream"]


def test_url_opens_a_stream_at_once(module):
    assert module.SoundAvplayer.schemes() == ("http", "https")
    sound, stream = _open(module, ready=False, volume=0.4)
    events = _Events(sound)
    assert sound._stream is stream
    assert stream.url == _URL
    assert stream.volume == 0.4
    assert sound.length == 0
    assert sound.state == "stop"
    assert sound._status_event is not None
    stream.state = "ready"
    stream.length = 30.
    sound._check_stream_status(0)
    assert sound._status_event is None
    assert sound.length == 30.
    assert events == []
    sound.unload()


@pytest.mark.parametrize("play", [False, True])
def test_stream_that_cannot_open_dispatches_on_error(module, play):
    sound, stream = _open(module, ready=False)
    events = _Events(sound)
    errors = []
    sound.bind(on_error=lambda instance, error: errors.append(error))
    if play:
        sound.play()
    stream.state = "failed"
    sound._check_stream_status(0)
    assert sound.state == "stop"
    assert not stream.playing
    assert events == (["on_play", "on_error"] if play else ["on_error"])
    assert errors == [
        "Unable to open the stream: Could not connect to the server."]
    assert sound._status_event is None


def test_play_after_a_failure_reconnects(module):
    sound, stream = _open(module, ready=False)
    stream.state = "failed"
    sound._check_stream_status(0)
    sound.play()
    assert ("renew",) in stream.calls
    assert stream.playing
    assert sound._status_event is not None
    sound.unload()


def test_stream_transport(module):
    sound, stream = _open(module)
    events = _Events(sound)
    sound.play()
    assert stream.playing and stream.rate == 1.0
    assert stream.seeks == []
    stream.pos = 4.0
    sound.pause()
    assert sound.state == "pause" and not stream.playing
    assert sound.get_pos() == 4.0
    sound.resume()
    assert sound.state == "play" and stream.playing
    sound.stop()
    assert sound.state == "stop" and not stream.playing
    assert sound.get_pos() == 0
    assert events == ["on_play", "on_stop"]


@pytest.mark.parametrize("pause", [False, True])
def test_stream_play_restarts_from_the_beginning(module, pause):
    sound, stream = _open(module)
    sound.play()
    stream.pos = 7.0
    if pause:
        sound.pause()
    events = _Events(sound)
    sound.play()
    assert events == ["on_stop", "on_play"]
    assert stream.seeks == [(0., sound._seek_id)]
    assert sound.get_pos() == 0
    # it starts once it's back at 0, not from 7 s meanwhile
    assert not stream.playing
    sound._on_stream_seek_done(sound._generation, sound._seek_id)
    assert stream.playing


def test_stream_seek_reports_the_target_until_done(module):
    sound, stream = _open(module)
    sound.play()
    stream.pos = 3.0
    sound.seek(12)
    sound.seek(14)
    assert stream.seeks == [(12., 1), (14., 2)]
    assert sound.get_pos() == 14.
    # paused until the seek completes
    assert not stream.playing
    sound._on_stream_seek_done(sound._generation, 1)
    assert sound.get_pos() == 14.
    assert not stream.playing
    stream.pos = 14.0
    sound._on_stream_seek_done(sound._generation, 2)
    assert sound.get_pos() == 14.0
    assert sound._seek_to is None
    assert stream.playing


def test_stream_seek_while_paused_stays_paused(module):
    sound, stream = _open(module)
    sound.play()
    sound.pause()
    sound.seek(8)
    sound._on_stream_seek_done(sound._generation, sound._seek_id)
    assert not stream.playing
    sound.resume()
    assert stream.playing


def test_seek_while_opening_waits_for_the_status(module):
    sound, stream = _open(module, ready=False)
    sound.play()
    sound.seek(5)
    assert stream.seeks == []
    assert sound.get_pos() == 5
    stream.state = "ready"
    sound._check_stream_status(0)
    assert stream.seeks == [(5., sound._seek_id)]


def test_live_stream(module):
    sound, stream = _open(module, ready=False)
    sound.play()
    sound.seek(5)
    stream.state = "ready"
    stream.live = True
    sound._check_stream_status(0)
    # the stream turned out to be live: the pending seek is dropped
    assert stream.seeks == []
    assert sound._seek_to is None
    stream.pos = 1234.5
    assert sound.get_pos() == 1234.5
    sound.seek(10)
    assert stream.seeks == []
    # play() after stop() reconnects at the live edge
    sound.stop()
    sound.play()
    assert ("renew",) in stream.calls
    assert stream.playing


def test_stream_end_dispatches_on_eos(module):
    sound, stream, events = _playing(module)
    sound._on_stream_end(sound._generation)
    sound._on_stream_end(sound._generation)
    assert sound.state == "stop"
    assert events == ["on_eos", "on_stop"]


def test_stream_end_with_loop_restarts(module):
    sound, stream, events = _playing(module)
    sound.loop = True
    stream.playing = False
    sound._on_stream_end(sound._generation)
    assert sound.state == "play"
    assert events == []
    assert stream.seeks[-1][0] == 0.
    sound._on_stream_seek_done(sound._generation, sound._seek_id)
    assert stream.playing


def test_stream_end_before_a_pending_seek_is_ignored(module):
    sound, stream, events = _playing(module)
    sound.seek(5)
    # the end pauses the player
    stream.playing = False
    sound._on_stream_end(sound._generation)
    assert sound.state == "play"
    assert events == []
    sound._on_stream_seek_done(sound._generation, sound._seek_id)
    assert stream.playing


def test_stream_end_while_paused_is_reported_on_resume(module):
    sound, stream, events = _playing(module)
    sound.pause()
    sound._on_stream_end(sound._generation)
    assert sound.state == "pause"
    sound.resume()
    assert sound.state == "stop"
    assert events == ["on_eos", "on_stop"]


def test_stream_failure_while_playing_dispatches_on_error(module):
    sound, stream, events = _playing(module)
    errors = []
    sound.bind(on_error=lambda instance, error: errors.append(error))
    sound._on_stream_failed(sound._generation, "connection lost")
    sound._on_stream_failed(sound._generation, "connection lost")
    assert sound.state == "stop"
    assert not stream.playing
    assert events == ["on_error"]
    assert errors == ["The stream failed: connection lost"]


def test_stream_failure_while_stopped_reconnects_on_play(module):
    sound, stream = _open(module)
    events = _Events(sound)
    sound._on_stream_failed(sound._generation, "connection lost")
    assert events == []
    sound.play()
    assert ("renew",) in stream.calls
    assert events == ["on_play"]
    sound.unload()


def test_stream_callbacks_for_an_older_load_are_ignored(module):
    sound, stream, events = _playing(module)
    sound._on_stream_end(sound._generation - 1)
    sound._on_stream_failed(sound._generation - 1, "x")
    assert sound.state == "play"
    assert events == []


def test_unload_closes_the_stream(module):
    sound, stream = _open(module, ready=False)
    sound.play()
    token = sound._generation
    events = _Events(sound)
    sound.unload()
    assert stream.closed
    assert sound._stream is None
    assert sound._status_event is None
    assert events == ["on_stop"]
    sound._on_stream_end(token)
    sound._on_stream_failed(token, "x")
    assert events == ["on_stop"]


def test_stream_volume_and_pitch(module):
    sound, stream = _open(module, pitch=3.0)
    sound.volume = 0.2
    assert stream.volume == 0.2
    sound.play()
    assert stream.rate == 2.0
    sound.pause()
    sound.pitch = 0.75
    # setting the rate of a paused AVPlayer would start it
    assert stream.rate == 2.0
    sound.resume()
    assert stream.rate == 0.75
    sound.pitch = 1.25
    assert stream.rate == 1.25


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
def test_real_seek_after_unnoticed_end_plays_on(kivy_clock):
    # The player ends while nothing runs the main run loop, which delivers
    # the report only after the seek has started the player again. It used
    # to count as the end of the new start: damaged audio (on_error).
    from kivy.core.audio_output import audio_avplayer

    sound = audio_avplayer.SoundAvplayer(
        source=str(_FIXTURES / "short1.mp3"), volume=0.1)
    events = _Events(sound)
    try:
        sound.play()
        _drain()
        deadline = time.monotonic() + timeout(3)
        while sound._avplayer.isPlaying():
            assert time.monotonic() < deadline, "the player did not end"
            time.sleep(0.01)
        assert sound.state == "play"
        sound.seek(0.3)
        _drain()
        # It only ends again if it really plays.
        deadline = time.monotonic() + timeout(3)
        while sound.state == "play" and time.monotonic() < deadline:
            _pump(kivy_clock)
        assert events == ["on_play", "on_eos", "on_stop"]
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


# Nothing listens on port 9 (discard).
_REFUSED = "http://127.0.0.1:9/a.mp3"


def _pump(clock):
    # AVPlayer updates its item on the main run loop, which an app's
    # window runs and a test has to run itself.
    from rubicon.objc import ObjCClass
    ObjCClass("NSRunLoop").currentRunLoop.runUntilDate(
        ObjCClass("NSDate").dateWithTimeIntervalSinceNow(0.01))
    clock.tick()


@_needs_avfoundation
def test_real_refused_stream_dispatches_on_error(kivy_clock):
    from kivy.core.audio_output import audio_avplayer

    sound = audio_avplayer.SoundAvplayer(source=_REFUSED)
    errors = []
    sound.bind(on_error=lambda instance, error: errors.append(error))
    try:
        deadline = time.monotonic() + 5
        while not errors and time.monotonic() < deadline:
            _pump(kivy_clock)
        assert errors == [
            "Unable to open the stream: Could not connect to the server. "
            "(NSURLErrorDomain -1004)"]
        assert sound.state == "stop"
    finally:
        sound.unload()


@_needs_avfoundation
def test_real_stream_uses_a_cmtime_registered_before():
    # In a new process: rubicon-objc keeps the return type of each method
    # it has called, so another CMTime type would leak into later tests.
    import kivy
    code = textwrap.dedent(f"""
        from ctypes import Structure, c_int32, c_int64, c_uint32
        from rubicon.objc import types

        class OtherCMTime(Structure):
            _fields_ = [("v", c_int64), ("ts", c_int32), ("f", c_uint32),
                        ("e", c_int64)]

        types.register_encoding(b"{{?=qiIq}}", OtherCMTime)
        from kivy.core.audio_output import audio_avplayer
        sound = audio_avplayer.SoundAvplayer(source={_REFUSED!r})
        # not ready yet, so not live, though the duration is indefinite
        assert not sound._stream.is_live()
        assert sound.length == 0
        sound._stream.seek(1.5, 1)
        sound.unload()
        print("ok")
    """)
    env = dict(os.environ, KIVY_NO_ARGS="1", KIVY_NO_FILELOG="1",
               PYTHONPATH=os.pathsep.join(filter(None, (
                   str(Path(kivy.__file__).parents[1]),
                   os.environ.get("PYTHONPATH")))))
    result = subprocess.run([sys.executable, "-c", code], env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("ok")


@_needs_avfoundation
def test_real_stream_unload_removes_the_observers():
    from kivy.core.audio_output import audio_avplayer

    streams = []
    for _ in range(50):
        sound = audio_avplayer.SoundAvplayer(source=_REFUSED)
        stream = sound._stream
        assert len(stream._observers) == 4
        sound.play()
        sound.unload()
        assert stream._observers == []
        streams.append(weakref.ref(stream))
    del sound, stream
    gc.collect()
    assert [ref for ref in streams if ref() is not None] == []


@_needs_avfoundation
def test_real_dropped_stream_sound_is_released(kivy_clock):
    from kivy.core.audio_output import audio_avplayer

    sound = audio_avplayer.SoundAvplayer(source=_REFUSED)
    observers = sound._stream._observers
    ref = weakref.ref(sound)
    # After its first call, the Clock holds the status check weakly.
    kivy_clock.tick()
    del sound
    gc.collect()
    assert ref() is None
    assert observers == []
