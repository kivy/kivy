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
import time
import types
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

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

    def getLooper(self):
        return "looper"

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

_TIME_UNSET = -9223372036854775807


class _FakePlayer:
    """androidx.media3.common.Player's constants."""

    STATE_IDLE = 1
    STATE_BUFFERING = 2
    STATE_READY = 3
    STATE_ENDED = 4
    REPEAT_MODE_OFF = 0
    REPEAT_MODE_ONE = 1


class _FakeC:
    USAGE_MEDIA = 1
    AUDIO_CONTENT_TYPE_MUSIC = 2


class _FakeExoPlayer:
    """Records calls, each on the players' thread; tests set its state as
    ExoPlayer would."""

    def __init__(self):
        self.calls = []
        self.state = _FakePlayer.STATE_IDLE
        self.playing = False
        self.position = 0
        self.duration = _TIME_UNSET
        self.live = False
        # Where the live window starts on the stream's timeline (ms).
        self.window_start = 0
        self.error = None

    def __getattr__(self, name):
        # setVolume, setRepeatMode, seekTo, pause, release, ...
        def call(*args):
            assert _FakeHandler.running(), name
            self.calls.append((name,) + args)
        return call

    def _read(self, value):
        assert _FakeHandler.running()
        return value

    def prepare(self):
        assert _FakeHandler.running()
        self.calls.append(("prepare",))
        self.state = _FakePlayer.STATE_BUFFERING

    def getPlayerError(self):
        return self._read(self.error)

    def getPlaybackState(self):
        return self._read(self.state)

    def isPlaying(self):
        return self._read(self.playing)

    def getCurrentPosition(self):
        return self._read(self.position)

    def getDuration(self):
        return self._read(self.duration)

    def isCurrentMediaItemLive(self):
        return self._read(self.live)

    def getCurrentTimeline(self):
        return self._read(_FakeTimeline(self.window_start))

    def getCurrentPeriodIndex(self):
        return self._read(0)


class _FakeTimeline:
    def __init__(self, window_start):
        self.window_start = window_start

    def isEmpty(self):
        return False

    def getPeriod(self, index, period):
        assert index == 0 and isinstance(period, _FakePeriod)
        period.position_in_window = -self.window_start
        return period


class _FakePeriod:
    position_in_window = 0

    def getPositionInWindowMs(self):
        return self.position_in_window


class _FakeExoPlayerBuilder:
    built = []

    def __init__(self, context):
        pass

    def setLooper(self, looper):
        # The players' thread's.
        assert looper == "looper"
        return self

    def setAudioAttributes(self, attributes, handle_focus):
        return self

    def build(self):
        player = _FakeExoPlayer()
        type(self).built.append(player)
        return player


class _FakeMedia3AttributesBuilder:
    def setUsage(self, usage):
        return self

    def setContentType(self, content_type):
        return self

    def build(self):
        return "media3-audio-attributes"


class _FakeMediaItem:
    @staticmethod
    def fromUri(uri):
        return ("media-item", uri)


class _FakePlaybackParameters:
    def __init__(self, speed):
        self.speed = speed


class _FakePlaybackException:
    def getErrorCodeName(self):
        return "ERROR_CODE_IO_BAD_HTTP_STATUS"

    def getMessage(self):
        return "Source error"

    def getCause(self):
        return None


_MEDIA3_CLASSES = {
    "androidx.media3.exoplayer.ExoPlayer$Builder": _FakeExoPlayerBuilder,
    "androidx.media3.common.MediaItem": _FakeMediaItem,
    "androidx.media3.common.AudioAttributes$Builder":
        _FakeMedia3AttributesBuilder,
    "androidx.media3.common.PlaybackParameters": _FakePlaybackParameters,
    "androidx.media3.common.Timeline$Period": _FakePeriod,
    "androidx.media3.common.C": _FakeC,
    "androidx.media3.common.Player": _FakePlayer,
}


@contextmanager
def _fake_environment(get_app_context, media3=False, loop=True):
    """Install fake ``jnius``/backend modules, then load a fresh module.
    Without ``media3``, the Media3 classes don't resolve, as in an app that
    doesn't include it. Calls posted to the players' thread run at once.

    With ``loop``, the module sees Kivy's event loop running: the sound's
    callbacks go through the Clock, which no test ticks, so tests call them
    directly. Without it, as in a background service, they run on the
    module's events thread. With ``loop=None``, the module's own check
    decides."""
    classes = dict(_CLASSES, **(_MEDIA3_CLASSES if media3 else {}))
    jnius_module = types.ModuleType("jnius")
    jnius_module.autoclass = lambda name: classes[name]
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
    _FakeExoPlayerBuilder.built = []

    module = None
    try:
        spec = importlib.util.spec_from_file_location(
            "audio_android", _MODULE_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if loop is not None:
            module._use_clock = lambda: loop
        yield module
    finally:
        # The Clock isn't ticked: stop the events thread watching for it.
        events = getattr(module, "_events", None)
        if events is not None:
            with events._condition:
                events._on_clock.clear()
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


def _next_pass(sound):
    """The other player takes over as the current pass ends, without a
    gap."""
    current, other = sound._cur, 1 - sound._cur
    sound._on_prepared(other)
    sound._players[current].playing = False
    sound._players[other].playing = True
    playing = [False, False]
    playing[other] = True
    sound._on_completion(current, sound._start_seq, playing)


class TestSoundAndroidPlayerLoopPasses:
    """The damaged-loop check counts passes against the time played."""

    SOURCE = "/sdcard/Music/a.wav"

    @contextmanager
    def _looping(self, seconds):
        with _fake_environment(lambda: object()) as module, \
                mock.patch.object(_FakeMediaPlayer, "getDuration",
                                  lambda self: int(seconds * 1000)):
            sound = module.SoundAndroidPlayer(source=self.SOURCE, loop=True)
            sound.events = []
            for name in ("on_eos", "on_error"):
                sound.fbind(name, lambda *args, name=name:
                            sound.events.append(name))
            try:
                yield sound
            finally:
                sound.unload()

    def test_seek_near_the_end_then_the_next_pass(self):
        with self._looping(60) as sound:
            assert sound.length == 60
            _play_until_heard(sound)
            sound.seek(57)
            sound._on_seek_complete(0)
            _next_pass(sound)
            assert sound._mediaplayer is sound._players[1]
            assert sound.state == "play"
            assert sound.events == []

    def test_resume_late_in_a_pass_then_the_next_pass(self):
        with self._looping(60) as sound:
            _play_until_heard(sound)
            sound._mediaplayer.position = 57000
            sound.pause()
            assert sound.get_pos() == 57
            sound.resume()
            _next_pass(sound)
            assert sound.state == "play"
            assert sound.events == []

    def test_passes_that_end_at_once_after_a_seek_fail(self):
        with self._looping(60) as sound:
            _play_until_heard(sound)
            sound.seek(57)
            sound._on_seek_complete(0)
            _next_pass(sound)
            assert sound.events == []
            # 120 s of passes, about 57 s of them played.
            _next_pass(sound)
            assert sound.events == ["on_error"]
            assert sound._players == []

    def test_passes_that_end_at_once_fail(self):
        with self._looping(1) as sound:
            _play_until_heard(sound)
            for _ in range(5):
                _next_pass(sound)
            assert sound.events == []
            _next_pass(sound)
            assert sound.events == ["on_error"]
            assert sound._players == []


class TestSoundAndroidPlayerStreams:
    URL = "https://example.com/a.mp3"

    def test_schemes_need_media3(self):
        with _fake_environment(lambda: object()) as module:
            assert module.SoundAndroidPlayer.schemes() == ("content",)
        with _fake_environment(lambda: object(), media3=True) as module:
            assert module.SoundAndroidPlayer.schemes() == (
                "content", "http", "https")

    def test_missing_media3_is_explained_once(self):
        with _fake_environment(lambda: object()) as module:
            with mock.patch.object(module.Logger, "info") as info:
                module.SoundAndroidPlayer.schemes()
                module.SoundAndroidPlayer.schemes()
            assert info.call_count == 1
            assert "media3-exoplayer" in info.call_args[0][0]

    def test_url_without_media3_raises(self):
        with _fake_environment(lambda: object()) as module:
            with pytest.raises(module.SoundLoadError,
                               match="media3-exoplayer"):
                module.SoundAndroidPlayer(source=self.URL)
            assert _FakeMediaPlayer.created == 0

    def _load(self, module, **kwargs):
        sound = module.SoundAndroidPlayer(source=self.URL, **kwargs)
        events = []
        for name in ("on_play", "on_stop", "on_eos", "on_error"):
            sound.fbind(name, lambda *args, name=name: events.append(name))
        player, = _FakeExoPlayerBuilder.built
        return sound, player, events

    def test_load_returns_at_once_then_length_is_known(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module, loop=True)
            assert ("setMediaItem", ("media-item", self.URL)) in player.calls
            assert ("prepare",) in player.calls
            assert ("setRepeatMode", _FakePlayer.REPEAT_MODE_ONE) in \
                player.calls
            assert _FakeMediaPlayer.created == 0
            assert sound.length == 0
            player.state = _FakePlayer.STATE_READY
            player.duration = 1500
            sound._check_stream(0)
            assert sound.length == 1.5
            assert events == []
            sound.unload()

    def test_play_to_the_end(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.state = _FakePlayer.STATE_READY
            player.duration = 1000
            sound.play()
            assert player.calls[-2:] == [("seekTo", 0), ("play",)]
            assert sound.state == "play"
            player.playing = True
            player.position = 400
            sound._check_stream(0)
            assert sound.get_pos() == pytest.approx(0.4, abs=0.05)
            player.state = _FakePlayer.STATE_ENDED
            player.playing = False
            # The damaged-data check measures from play(); this one played.
            sound._start_mark = (sound._start_mark[0] - 1, 0.)
            sound._check_stream(0)
            assert sound.state == "stop"
            assert events == ["on_play", "on_eos", "on_stop"]
            sound.unload()

    def test_url_that_cannot_be_opened(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.error = _FakePlaybackException()
            sound._check_stream(0)
            sound._check_stream(0)
            assert events == ["on_error"]
            assert sound.state == "stop"
            count = len(player.calls)
            sound.play()
            assert sound.state == "stop"
            assert len(player.calls) == count
            assert events == ["on_error"]
            sound.unload()

    def test_stream_that_drops(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.state = _FakePlayer.STATE_READY
            sound._check_stream(0)
            sound.play()
            player.error = _FakePlaybackException()
            sound._check_stream(0)
            sound._check_stream(0)
            assert events == ["on_play", "on_error"]
            assert sound.state == "stop"
            # play() prepares the player again.
            player.error = None
            player.state = _FakePlayer.STATE_IDLE
            sound.play()
            assert player.calls[-3:] == [
                ("seekToDefaultPosition",), ("prepare",), ("play",)]
            sound._check_stream(0)
            assert events == ["on_play", "on_error", "on_play"]
            sound.unload()

    def test_stopped_stream_failing_dispatches_nothing(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.state = _FakePlayer.STATE_READY
            sound._check_stream(0)
            player.error = _FakePlaybackException()
            sound._check_stream(0)
            assert events == []
            sound.unload()

    def test_pause_goes_back_to_the_reported_position(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.state = _FakePlayer.STATE_READY
            player.duration = 1000
            sound.play()
            player.playing = True
            player.position = 400
            sound._check_stream(0)
            sound.pause()
            paused_at = sound.get_pos()
            assert player.calls[-2] == ("pause",)
            name, target = player.calls[-1]
            assert name == "seekTo"
            assert target == pytest.approx(paused_at * 1000, abs=1)
            player.playing = False
            player.position = target
            sound._check_stream(0)
            assert sound.get_pos() == pytest.approx(paused_at, abs=0.001)
            sound.unload()

    def test_live_position_follows_the_stream_not_the_window(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            player.state = _FakePlayer.STATE_READY
            player.live = True
            sound.play()
            player.playing = True
            player.window_start = 10000
            player.position = 3000
            sound._check_stream(0)
            assert sound.length == 0
            assert sound.get_pos() == pytest.approx(13, abs=0.05)
            # The window moves on by a segment.
            player.window_start = 12000
            player.position = 1500
            sound._check_stream(0)
            assert sound.get_pos() == pytest.approx(13.5, abs=0.05)
            count = len(player.calls)
            sound.seek(0)
            assert len(player.calls) == count
            sound.unload()

    def test_unload_releases_the_player(self):
        with _fake_environment(lambda: object(), media3=True) as module:
            sound, player, events = self._load(module)
            sound.play()
            sound.unload()
            assert player.calls[-1] == ("release",)
            assert events == ["on_play", "on_stop"]
            count = len(player.calls)
            sound.volume = 0.5
            sound.loop = True
            assert len(player.calls) == count


def _wait_for(condition, timeout=2.):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.005)
    return True


class TestSoundAndroidPlayerWithoutEventLoop:
    """kivy/kivy#9609: in a background service nothing ticks the Clock, so
    the sound's callbacks run on the provider's events thread."""

    SOURCE = "/sdcard/Music/a.mp3"
    URL = "https://example.com/a.mp3"

    def test_playback_continues_after_a_seek(self):
        with _fake_environment(lambda: object(), loop=False) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            player = sound._mediaplayer
            del player.calls[:]
            sound.seek(0.5)
            assert not player.playing
            # As MediaPlayer calls it, on the players' thread.
            module._run(lambda: sound._listeners[0].onSeekComplete(player))
            assert _wait_for(lambda: player.playing)
            assert _calls(player, "seekTo", "start") == [
                ("seekTo", 500), ("start",)]
            sound.unload()

    def test_a_held_seek_is_released(self):
        with _fake_environment(lambda: object(), loop=False) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            sound.play()
            player = sound._mediaplayer
            del player.calls[:]
            sound.seek(0.5)
            assert _calls(player, "seekTo") == []
            assert _wait_for(
                lambda: _calls(player, "seekTo") == [("seekTo", 500)])
            module._run(lambda: sound._listeners[0].onSeekComplete(player))
            assert _wait_for(lambda: player.playing)
            sound.unload()

    def test_the_end_dispatches_on_eos_on_the_events_thread(self):
        with _fake_environment(lambda: object(), loop=False) as module:
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            events, threads = [], []

            def on_eos(*args):
                events.append("on_eos")
                threads.append(threading.current_thread().name)

            sound.fbind("on_eos", on_eos)
            sound.fbind("on_stop", lambda *args: events.append("on_stop"))
            sound.play()
            # The damaged-data check measures from play(); this one played.
            sound._start_mark = (sound._start_mark[0] - 1, 0.)
            player = sound._mediaplayer
            module._run(lambda: sound._listeners[0].onCompletion(player))
            assert _wait_for(lambda: events == ["on_eos", "on_stop"])
            assert threads == ["KivyAudioEvents"]
            assert sound.state == "stop"
            sound.unload()

    def test_a_stream_is_polled(self):
        with _fake_environment(
                lambda: object(), media3=True, loop=False) as module:
            sound = module.SoundAndroidPlayer(source=self.URL)
            player, = _FakeExoPlayerBuilder.built
            player.state = _FakePlayer.STATE_READY
            player.duration = 1500
            assert _wait_for(lambda: sound.length == 1.5)
            sound.unload()

    def test_calls_run_in_order_unless_cancelled(self):
        with _fake_environment(lambda: object(), loop=False) as module:
            ran = []
            module._call_later(lambda: ran.append(1))
            module._call_later(lambda: ran.append(2), 0.05).cancel()
            module._call_later(lambda: ran.append(3))
            module._call_later(lambda: ran.append(4), 0.1)
            assert _wait_for(lambda: ran == [1, 3, 4])
            time.sleep(0.1)
            assert ran == [1, 3, 4]

    def test_with_the_event_loop_callbacks_go_through_the_clock(
            self, monkeypatch):
        with _fake_environment(lambda: object(), loop=True) as module:
            scheduled = []

            class _Clock:
                @staticmethod
                def schedule_once(callback, timeout=0):
                    scheduled.append(callback)
                    return mock.Mock()

            monkeypatch.setattr(module, "Clock", _Clock)
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            player = sound._mediaplayer
            sound.seek(0.5)
            module._run(lambda: sound._listeners[0].onSeekComplete(player))
            assert not player.playing
            callback, = scheduled
            callback(0)
            assert player.playing
            sound.unload()


class TestSoundAndroidPlayerClockOrEventsThread:
    """A sound's callbacks go through the Clock, to run on Kivy's thread,
    wherever Kivy's event loop will tick it: in an app, from creating the
    App until it stops. Elsewhere, as in a background service, they run on
    the events thread."""

    def _runs_on(self, monkeypatch, app=None, status=None, paused=False):
        # app: what App.get_running_app() returns, None for no app.
        # status: EventLoop.status, None if kivy.base isn't imported.
        # paused: whether the window is paused.
        with _fake_environment(lambda: object(), loop=None) as module:
            app_module = types.ModuleType("kivy.app")
            app_module.App = types.SimpleNamespace(
                get_running_app=lambda: app)
            monkeypatch.setitem(sys.modules, "kivy.app", app_module)
            if status is None:
                monkeypatch.delitem(sys.modules, "kivy.base", raising=False)
            else:
                base_module = types.ModuleType("kivy.base")
                base_module.EventLoop = types.SimpleNamespace(
                    status=status,
                    window=types.SimpleNamespace(_pause_loop=paused))
                monkeypatch.setitem(sys.modules, "kivy.base", base_module)
            scheduled, ran = [], threading.Event()

            class _Clock:
                @staticmethod
                def schedule_once(callback, timeout=0):
                    scheduled.append(callback)
                    return mock.Mock()

            monkeypatch.setattr(module, "Clock", _Clock)
            module._call_later(ran.set)
            if scheduled:
                return "clock"
            assert ran.wait(1)
            return "events thread"

    def test_an_app_before_its_event_loop_starts(self, monkeypatch):
        # build() and on_start run before EventLoop.start().
        assert self._runs_on(
            monkeypatch, app=object(), status="idle") == "clock"

    def test_an_app_with_its_event_loop_running(self, monkeypatch):
        assert self._runs_on(
            monkeypatch, app=object(), status="started") == "clock"

    def test_an_event_loop_without_an_app(self, monkeypatch):
        # runTouchApp() without an App.
        assert self._runs_on(monkeypatch, status="started") == "clock"

    def test_after_the_app_stops(self, monkeypatch):
        assert self._runs_on(
            monkeypatch, status="stopped") == "events thread"

    def test_a_service(self, monkeypatch):
        assert self._runs_on(monkeypatch) == "events thread"

    def test_an_app_paused_in_the_background(self, monkeypatch):
        # The window waits for the app to resume, and the Clock stops.
        assert self._runs_on(
            monkeypatch, app=object(), status="started",
            paused=True) == "events thread"


@contextmanager
def _paused_app_environment(monkeypatch, media3=False):
    """An app whose window the test pauses and resumes (window._pause_loop).
    The Clock is never ticked, as in an app paused in the background: the
    callbacks given to it collect in ``scheduled``."""
    with _fake_environment(
            lambda: object(), media3=media3, loop=None) as module:
        app_module = types.ModuleType("kivy.app")
        app_module.App = types.SimpleNamespace(
            get_running_app=lambda: object())
        monkeypatch.setitem(sys.modules, "kivy.app", app_module)
        window = types.SimpleNamespace(_pause_loop=False)
        base_module = types.ModuleType("kivy.base")
        base_module.EventLoop = types.SimpleNamespace(
            status="started", window=window)
        monkeypatch.setitem(sys.modules, "kivy.base", base_module)
        scheduled = []

        class _Clock:
            @staticmethod
            def schedule_once(callback, timeout=0):
                scheduled.append(callback)
                return mock.Mock()

        monkeypatch.setattr(module, "Clock", _Clock)
        yield module, window, scheduled


class TestSoundAndroidPlayerPausedApp:
    """kivy/kivy#9609: while an app is paused in the background, its window
    waits for it to resume and the Clock stops, so the sound's callbacks run
    on the provider's events thread, as in a service."""

    SOURCE = "/sdcard/Music/a.mp3"
    URL = "https://example.com/a.mp3"

    def test_playback_continues_after_a_seek(self, monkeypatch):
        # As from a media notification while the app is in the background.
        with _paused_app_environment(monkeypatch) as (
                module, window, scheduled):
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            _play_until_heard(sound)
            window._pause_loop = True
            player = sound._mediaplayer
            sound.seek(0.5)
            assert not player.playing
            module._run(lambda: sound._listeners[0].onSeekComplete(player))
            assert _wait_for(lambda: player.playing)
            assert scheduled == []
            sound.unload()

    def test_the_end_dispatches_on_eos_and_on_stop(self, monkeypatch):
        # An app moving to its next track from on_eos or on_stop.
        with _paused_app_environment(monkeypatch) as (
                module, window, scheduled):
            sound = module.SoundAndroidPlayer(source=self.SOURCE)
            events, threads = [], []

            def on_eos(*args):
                events.append("on_eos")
                threads.append(threading.current_thread().name)

            sound.fbind("on_eos", on_eos)
            sound.fbind("on_stop", lambda *args: events.append("on_stop"))
            sound.play()
            # The damaged-data check measures from play(); this one played.
            sound._start_mark = (sound._start_mark[0] - 1, 0.)
            window._pause_loop = True
            player = sound._mediaplayer
            module._run(lambda: sound._listeners[0].onCompletion(player))
            assert _wait_for(lambda: events == ["on_eos", "on_stop"])
            assert threads == ["KivyAudioEvents"]
            assert sound.state == "stop"
            sound.unload()

    def test_a_call_waiting_on_the_clock_runs_once_the_app_pauses(
            self, monkeypatch):
        with _paused_app_environment(monkeypatch) as (
                module, window, scheduled):
            ran = []
            module._call_later(
                lambda: ran.append(threading.current_thread().name), 0.05)
            callback, = scheduled
            time.sleep(0.2)
            assert ran == []
            window._pause_loop = True
            assert _wait_for(lambda: ran == ["KivyAudioEvents"])
            # The Clock's event, once the app resumes, doesn't run it again.
            callback(0)
            assert ran == ["KivyAudioEvents"]

    def test_a_stream_is_still_polled_once_the_app_pauses(self, monkeypatch):
        # The poll in progress was given to the Clock before the pause.
        with _paused_app_environment(monkeypatch, media3=True) as (
                module, window, scheduled):
            sound = module.SoundAndroidPlayer(source=self.URL)
            assert len(scheduled) == 1
            window._pause_loop = True
            player, = _FakeExoPlayerBuilder.built
            player.state = _FakePlayer.STATE_READY
            player.duration = 1500
            assert _wait_for(lambda: sound.length == 1.5)
            sound.unload()

    def test_a_call_due_after_the_app_resumes_goes_to_the_clock(
            self, monkeypatch):
        with _paused_app_environment(monkeypatch) as (
                module, window, scheduled):
            window._pause_loop = True
            ran = []
            module._call_later(
                lambda: ran.append(threading.current_thread().name), 0.1)
            window._pause_loop = False
            assert _wait_for(lambda: len(scheduled) == 1)
            assert ran == []
            scheduled[0](0)
            assert ran == [threading.current_thread().name]

    def test_a_cancelled_call_doesnt_run_once_the_app_pauses(
            self, monkeypatch):
        with _paused_app_environment(monkeypatch) as (
                module, window, scheduled):
            ran = []
            module._call_later(lambda: ran.append(1), 0.05).cancel()
            window._pause_loop = True
            time.sleep(0.3)
            assert ran == []
