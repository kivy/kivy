"""Tests for kivy.core.audio_output.audio_android.

``audio_android`` does ``from jnius import autoclass, java_method,
JavaException, PythonJavaClass`` and ``from kivy.mobile._platform.android
import get_app_context`` at module scope, so it cannot be imported off-device
by normal means: ``jnius`` is not installed, and importing ``kivy.mobile`` on a
non-mobile platform raises ``ImportError`` (see ``kivy/mobile/__init__.py``).

Like ``test_clipboard_android.py``, this installs fake ``jnius`` and
``kivy.mobile._platform.android`` modules in ``sys.modules`` and loads
``audio_android.py`` directly by file path. The fakes only stand in for what
``SoundAndroidPlayer.load`` touches.
"""

import importlib.util
import sys
import threading
import types
from contextlib import contextmanager
from pathlib import Path

import pytest

_MODULE_PATH = (
    Path(__file__).parent.parent / "core" / "audio_output" / "audio_android.py"
)


class _FakeVersion:
    SDK_INT = 33


class _FakeUri:
    parsed = []

    def __init__(self, value):
        self.value = value

    @classmethod
    def parse(cls, value):
        cls.parsed.append(value)
        return cls(value)


class _FakeAudioManager:
    STREAM_MUSIC = 3


class _FakeAudioAttributes:
    USAGE_MEDIA = 1
    CONTENT_TYPE_MUSIC = 2


class _FakeAudioAttributesBuilder:
    def setUsage(self, usage):
        self.usage = usage
        return self

    def setContentType(self, content_type):
        self.content_type = content_type
        return self

    def build(self):
        return self


class _FakeHandlerThread:
    started = 0

    def __init__(self, name):
        self.name = name

    def start(self):
        type(self).started += 1

    def getLooper(self):
        return "looper"


class _FakeHandler:
    """Runs what is posted at once, marking it as on the players' thread."""

    # A post can run inside another, or on another thread: the garbage
    # collector runs a dropped sound's finalizer, which posts, wherever it
    # happens to run.
    _posts = threading.local()

    def __init__(self, looper):
        assert looper == "looper"

    @classmethod
    def running(cls):
        return getattr(cls._posts, "depth", 0) > 0

    def post(self, runnable):
        posts = type(self)._posts
        posts.depth = getattr(posts, "depth", 0) + 1
        try:
            runnable.run()
        finally:
            posts.depth -= 1
        return True


class _FakeMediaPlayer:
    """Records the calls made to it, each on the players' thread."""

    created = 0

    def __init__(self):
        assert _FakeHandler.running()
        type(self).created += 1
        self.data_source = None
        self.calls = []

    def _record(self, *call):
        assert _FakeHandler.running(), call
        self.calls.append(call)

    def setAudioAttributes(self, attributes):
        self._record("setAudioAttributes", attributes)

    def setAudioStreamType(self, stream_type):
        self._record("setAudioStreamType", stream_type)

    def setDataSource(self, *args):
        self.data_source = args
        self._record("setDataSource", args)

    def setOnCompletionListener(self, listener):
        self._record("setOnCompletionListener", listener)

    def setOnErrorListener(self, listener):
        self._record("setOnErrorListener", listener)

    def setOnPreparedListener(self, listener):
        self._record("setOnPreparedListener", listener)

    def setOnSeekCompleteListener(self, listener):
        self._record("setOnSeekCompleteListener", listener)

    def prepare(self):
        self._record("prepare")

    def prepareAsync(self):
        self._record("prepareAsync")

    def reset(self):
        self._record("reset")

    def setNextMediaPlayer(self, player):
        self._record("setNextMediaPlayer", player)

    def release(self):
        self._record("release")

    def start(self):
        self.playing = True
        self._record("start")

    def pause(self):
        self.playing = False
        self._record("pause")

    def isPlaying(self):
        self._record("isPlaying")
        return getattr(self, "playing", False)

    def seekTo(self, position):
        self.position = position
        self._record("seekTo", position)

    def setVolume(self, left, right):
        self._record("setVolume", left)

    def getDuration(self):
        self._record("getDuration")
        return 1000

    def getCurrentPosition(self):
        self._record("getCurrentPosition")
        return getattr(self, "position", 0)

_CLASSES = {
    "android.os.Build$VERSION": _FakeVersion,
    "android.media.MediaPlayer": _FakeMediaPlayer,
    "android.media.AudioManager": _FakeAudioManager,
    "android.os.Handler": _FakeHandler,
    "android.os.HandlerThread": _FakeHandlerThread,
    "android.media.AudioAttributes": _FakeAudioAttributes,
    "android.media.AudioAttributes$Builder": _FakeAudioAttributesBuilder,
    "android.net.Uri": _FakeUri,
}


def _autoclass(name):
    return _CLASSES[name]


@contextmanager
def _fake_environment(get_app_context):
    """Install fake ``jnius``/backend modules, then load a fresh module."""
    jnius_module = types.ModuleType("jnius")
    jnius_module.autoclass = _autoclass
    jnius_module.java_method = lambda *_a, **_kw: (lambda func: func)
    jnius_module.PythonJavaClass = object
    jnius_module.JavaException = type("JavaException", (Exception,), {})

    android_module = types.ModuleType("kivy.mobile._platform.android")
    android_module.get_app_context = get_app_context

    affected = (
        "jnius",
        "kivy.mobile",
        "kivy.mobile._platform",
        "kivy.mobile._platform.android",
    )
    saved = {name: sys.modules.get(name) for name in affected}

    sys.modules["jnius"] = jnius_module
    sys.modules["kivy.mobile"] = types.ModuleType("kivy.mobile")
    sys.modules["kivy.mobile._platform"] = types.ModuleType(
        "kivy.mobile._platform")
    sys.modules["kivy.mobile._platform.android"] = android_module

    # The module under test registers itself with the global provider
    # registry on import, so put the registry back afterwards.
    from kivy.core.audio_output import SoundLoader

    saved_classes = list(SoundLoader._classes)
    saved_by_name = dict(SoundLoader._loaders_by_name)
    _FakeUri.parsed = []
    _FakeMediaPlayer.created = 0
    _FakeHandlerThread.started = 0

    try:
        spec = importlib.util.spec_from_file_location(
            "audio_android", _MODULE_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        SoundLoader._classes = saved_classes
        SoundLoader._loaders_by_name = saved_by_name
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod


class TestSoundAndroidPlayerDataSource:
    URI = "content://media/external/audio/media/42"

    def test_content_uri_uses_the_context_overload(self):
        context = object()

        with _fake_environment(lambda: context) as module:
            player = module.SoundAndroidPlayer(source=self.URI)

        first, second = player._mediaplayer.data_source
        assert first is context
        assert isinstance(second, _FakeUri)
        assert second.value == self.URI
        assert _FakeUri.parsed == [self.URI]

    def test_plain_path_uses_the_string_overload(self):
        with _fake_environment(lambda: object()) as module:
            player = module.SoundAndroidPlayer(source="/sdcard/Music/a.mp3")

        assert player._mediaplayer.data_source == ("/sdcard/Music/a.mp3",)
        assert _FakeUri.parsed == []

    def test_missing_context_raises_with_an_explanation(self):
        with _fake_environment(lambda: None) as module:
            with pytest.raises(module.SoundLoadError, match="content://"):
                module.SoundAndroidPlayer(source=self.URI)
            assert _FakeMediaPlayer.created == 0


class TestSoundAndroidPlayerExtensions:
    BASE_EXTENSIONS = (
        "mp3", "mp4", "aac", "3gp", "flac", "mkv", "wav", "ogg", "m4a",
        "gsm", "mid", "xmf", "mxmf", "rtttl", "rtx", "ota", "imy",
    )

    @pytest.mark.parametrize("api_version", [20, 21, 22])
    def test_opus_gated_on_api_21(self, api_version, monkeypatch):
        with _fake_environment(lambda: object()) as module:
            monkeypatch.setattr(module, "api_version", api_version)
            extensions = module.SoundAndroidPlayer.extensions()

        assert ("opus" in extensions) == (api_version >= 21)
        assert tuple(e for e in extensions if e != "opus") == \
            self.BASE_EXTENSIONS


class TestSoundAndroidPlayerCompletion:
    def test_completion_of_an_earlier_pass_is_ignored(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source="/sdcard/Music/a.mp3")
            events = []
            for name in ("on_play", "on_stop", "on_eos", "on_error"):
                sound.fbind(name, lambda *args, name=name: events.append(name))
            sound.play()
            # Posted as the previous pass ended, handled after play().
            sound._on_completion(0, sound._start_seq - 1, [False])
            assert sound.state == "play"
            assert events == ["on_play"]
            # The pass ends; the damaged-data check measures from play().
            sound._start_mark = (sound._start_mark[0] - 1, 0.)
            sound._on_completion(0, sound._start_seq, [False])
            assert sound.state == "stop"
            assert events == ["on_play", "on_eos", "on_stop"]
            sound.unload()


def _calls(player, *names):
    return [call for call in player.calls if call[0] in names]


def _play_until_heard(sound):
    """play(), then move the player's position past where it started."""
    sound.play()
    sound._mediaplayer.position = 40


class TestSoundAndroidPlayerTransport:
    SOURCE = "/sdcard/Music/a.mp3"

    def test_media_usage_and_music_content(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            (_, attributes), = _calls(sound._mediaplayer, "setAudioAttributes")
            assert attributes.usage == _FakeAudioAttributes.USAGE_MEDIA
            assert attributes.content_type == \
                _FakeAudioAttributes.CONTENT_TYPE_MUSIC
            sound.unload()

    def test_start_waits_for_the_seek(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            player = sound._mediaplayer
            del player.calls[:]
            sound.seek(0.5)
            assert _calls(player, "seekTo", "start") == [("seekTo", 500)]
            assert not player.playing
            assert sound.get_pos() == 0.5
            sound._on_seek_complete(0)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 500), ("start",)]
            assert player.playing
            sound.unload()

    def test_one_seek_at_a_time(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            player = sound._mediaplayer
            del player.calls[:]
            for position in (0.2, 0.4, 0.6):
                sound.seek(position)
            assert _calls(player, "seekTo", "start") == [("seekTo", 200)]
            sound._on_seek_complete(0)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 200), ("seekTo", 600)]
            sound._on_seek_complete(0)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 200), ("seekTo", 600), ("start",)]
            sound.unload()

    def test_pause_while_seeking_cancels_the_start(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            sound.seek(0.5)
            sound.pause()
            sound._on_seek_complete(0)
            assert not sound._mediaplayer.playing
            sound.resume()
            assert sound._mediaplayer.playing
            sound.unload()

    def test_seek_just_after_the_first_start_is_held(self):
        # Android issue 593149488: a player seeked as its playback begins
        # can stay silent.
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            sound.play()
            player = sound._mediaplayer
            del player.calls[:]
            sound.seek(0.5)
            assert _calls(player, "pause", "seekTo", "start") == [("pause",)]
            assert sound.get_pos() == 0.5
            # Not from this seek.
            sound._on_seek_complete(0)
            sound.seek(0.7)
            assert _calls(player, "seekTo", "start") == []
            sound._release_seek(0)
            assert _calls(player, "seekTo", "start") == [("seekTo", 700)]
            sound._on_seek_complete(0)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 700), ("start",)]
            sound.unload()

    def test_seek_before_the_first_start_is_not_held(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            player = sound._mediaplayer
            sound.seek(0.5)
            assert _calls(player, "seekTo") == [("seekTo", 500)]
            sound.unload()

    def test_stop_just_after_play_holds_the_rewind(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            sound.play()
            player = sound._mediaplayer
            del player.calls[:]
            sound.stop()
            sound.play()
            assert _calls(player, "seekTo", "start") == []
            sound._release_seek(0)
            sound._on_seek_complete(0)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 0), ("start",)]
            sound.unload()

    def test_next_pass_holds_seeks_once_it_takes_over(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE, loop=True)
            _play_until_heard(sound)
            sound._on_prepared(1)
            following = sound._players[1]
            following.playing = True
            sound._on_completion(0, sound._start_seq, [False, True])
            assert sound._mediaplayer is following
            sound.seek(0.2)
            assert _calls(following, "seekTo") == []
            sound._release_seek(0)
            assert _calls(following, "seekTo") == [("seekTo", 200)]
            sound.unload()

    def test_unload_drops_a_held_seek(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            sound.play()
            player = sound._mediaplayer
            sound.seek(0.5)
            sound.unload()
            assert sound._held_seek is None
            assert _calls(player, "seekTo") == []

    def test_completion_while_seeking_is_ignored(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            events = []
            for name in ("on_eos", "on_error"):
                sound.fbind(name, lambda *args, name=name: events.append(name))
            sound.play()
            sound.seek(0.5)
            sound._on_completion(0, sound._start_seq, [False])
            assert sound.state == "play"
            assert events == []
            sound.unload()

    def test_position_doesnt_step_back_while_playing(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            sound.play()
            player = sound._mediaplayer
            player.position = 220
            assert sound.get_pos() == 0.22
            # The player corrects its early position.
            player.position = 170
            assert sound.get_pos() == 0.22
            sound.pause()
            assert sound.get_pos() == 0.22
            sound.resume()
            assert sound.get_pos() == 0.22
            player.position = 260
            assert sound.get_pos() == 0.26
            sound.seek(0.1)
            sound._on_seek_complete(0)
            assert sound.get_pos() == 0.1
            sound.unload()

    def test_volume_waits_for_the_next_player_to_prepare(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE, loop=True)
            following = sound._players[1]
            del following.calls[:]
            sound.volume = 0.5
            assert _calls(following, "setVolume") == []
            assert _calls(sound._mediaplayer, "setVolume")[-1] == \
                ("setVolume", 0.5)
            sound._on_prepared(1)
            assert _calls(following, "setVolume") == [("setVolume", 0.5)]
            sound.unload()

    def test_players_are_created_and_called_on_one_thread(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE, loop=True)
            sound.play()
            sound.seek(0.5)
            sound._on_seek_complete(0)
            sound.get_pos()
            sound.volume = 0.2
            sound.pause()
            sound.unload()
            # Each call to a fake player checks it is on the thread.
            assert _FakeMediaPlayer.created == 2
            assert _FakeHandlerThread.started == 1

    def test_completion_reports_the_start_that_ran(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            completions = []
            sound._post = lambda callback, *args: completions.append(args)
            sound.play()
            listener = sound._listeners[0]
            _FakeHandler("looper").post(
                types.SimpleNamespace(run=lambda: listener.onCompletion(None)))
            assert completions == [(0, sound._start_seq, [True])]
            sound.unload()

    def test_unload_releases_every_player(self):
        with _fake_environment(lambda: object()) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE, loop=True)
            players = list(sound._players)
            assert len(players) == 2
            sound.unload()
            assert sound._players == []
            assert sound._listeners == []
            for player in players:
                assert player.calls[-2:] == [
                    ("setOnSeekCompleteListener", None), ("release",)]
                assert ("setOnCompletionListener", None) in player.calls
