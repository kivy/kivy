"""
Audio contract tests
====================

Checks the rules every audio provider follows (loading and fallback,
events and state, damaged data, sources, lifecycle) with fake providers,
so no audio device is needed. Never skipped.
"""

import gc
import os
import threading
import types
import weakref

import pytest


@pytest.fixture
def audio():
    import kivy.core.audio_output as audio_output
    return audio_output


class _Log:
    """Records Logger calls by level."""

    def __init__(self):
        self.records = []

    def _record(self, level):
        def log(msg, *args, **kwargs):
            self.records.append((level, msg % args if args else msg))
        return log

    def __getattr__(self, level):
        return self._record(level)

    def at(self, level):
        return [msg for lvl, msg in self.records if lvl == level]


@pytest.fixture
def log(monkeypatch, audio):
    import kivy.core
    recorder = _Log()
    monkeypatch.setattr(audio, 'Logger', recorder)
    monkeypatch.setattr(kivy.core, 'Logger', recorder)
    return recorder


class _FakeClock:
    """Stands in for kivy.clock.Clock in the audio module."""

    def __init__(self):
        self.pending = []

    def schedule_once(self, callback, timeout=0):
        self.pending.append(callback)

    def run(self):
        pending, self.pending = self.pending, []
        for callback in pending:
            callback(0)


@pytest.fixture
def clock(monkeypatch, audio):
    fake = _FakeClock()
    monkeypatch.setattr(audio, 'Clock', fake)
    return fake


@pytest.fixture
def now(monkeypatch, audio):
    """Patches the clock used for the damaged-data rule; set now[0]."""
    current = [100.0]
    monkeypatch.setattr(
        audio, 'time', types.SimpleNamespace(monotonic=lambda: current[0]))
    return current


@pytest.fixture
def registry(monkeypatch, audio):
    """Replaces the registered providers; call it with provider classes."""
    loader = audio.SoundLoader
    saved = list(loader._classes), dict(loader._loaders_by_name)
    monkeypatch.delenv('KIVY_PROVIDER_STRICT', raising=False)
    audio.Sound._no_pause_warned.clear()

    def install(*classes):
        loader._classes = list(classes)
        loader._loaders_by_name = {
            cls._provider_name: cls for cls in classes}
        return classes

    yield install
    loader._classes, loader._loaders_by_name = saved
    audio.Sound._no_pause_warned.clear()


@pytest.fixture
def strict(monkeypatch):
    monkeypatch.setenv('KIVY_PROVIDER_STRICT', '1')


def make_provider(name, extensions=('mp3', 'ogg'), schemes=(), fail=None,
                  length=10.0):
    """A provider following the contracts, with no native player.

    ``fail`` is an exception instance (or a callable taking the source and
    returning one, or None) that ``load()`` raises.
    """
    from kivy.core.audio_output import Sound

    class FakeSound(Sound):
        _provider_name = name
        loaded = []
        instances = []

        def __init__(self, **kwargs):
            self.pos = 0.0
            self.native = None
            self.events = []
            self.unloads = 0
            self.restarts = 0
            self.fake_length = length
            type(self).instances.append(weakref.ref(self))
            super().__init__(**kwargs)

        @staticmethod
        def extensions():
            return extensions

        @staticmethod
        def schemes():
            return schemes

        def load(self):
            error = fail(self.source) if callable(fail) else fail
            if error is not None:
                raise error
            self.native = 'player'
            FakeSound.loaded.append(self.source)

        def unload(self):
            self.unloads += 1
            self.native = None
            super().unload()

        def play(self):
            if self.state in ('play', 'pause'):
                self.stop()
            self.pos = 0.0
            super().play()

        def pause(self):
            super().pause()

        def resume(self):
            super().resume()

        def seek(self, position):
            self.pos = position
            self._mark_start()

        def get_pos(self):
            return self.pos

        def _get_length(self):
            return self.fake_length

        def reach_end(self):
            """What a provider does at the end of a pass."""
            self.pos = self.fake_length
            if self.loop and self._ended_early() is None:
                self.restarts += 1
                self.pos = 0.0
                self._mark_start()
            else:
                self._do_eos()

        def on_play(self):
            self.events.append('play')

        def on_stop(self):
            self.events.append('stop')

        def on_eos(self):
            self.events.append('eos')

        def on_error(self, error):
            self.events.append(('error', error))

    FakeSound.__name__ = 'FakeSound_' + name
    return FakeSound


def load_error(message='bad data'):
    from kivy.core.audio_output import SoundLoadError
    return SoundLoadError(message)


# C1. Provider order


class TestProviderOrder:

    def test_classes_follow_provider_configs(self, audio):
        from kivy.core import PROVIDER_CONFIGS
        order = [name for name, _ in PROVIDER_CONFIGS['audio_output']]
        names = [cls._provider_name for cls in audio.SoundLoader._classes]
        assert names == sorted(names, key=order.index)

    def test_registration_follows_kivy_options(self, monkeypatch):
        import kivy
        import kivy.core
        imported = []

        def fake_import(name, *args, **kwargs):
            imported.append(name.rsplit('.', 1)[-1])
        monkeypatch.setattr(kivy.core, 'importlib',
                            types.SimpleNamespace(__import__=fake_import))
        monkeypatch.setitem(
            kivy.kivy_options, 'audio_output', ('b', 'c', 'a'))
        monkeypatch.delenv('KIVY_DOC', raising=False)

        loaded = kivy.core.core_register_libs('audio_output', [
            ('a', 'audio_a'), ('c', 'audio_c'), ('b', 'audio_b')])

        assert imported == ['audio_b', 'audio_c', 'audio_a']
        assert loaded == ['audio_b', 'audio_c', 'audio_a']


# C2. Loading and fallback


class TestFallback:

    def test_first_working_provider_wins(self, registry, log, audio):
        one, two, three = registry(
            make_provider('one', fail=load_error('one failed')),
            make_provider('two'),
            make_provider('three'))

        sound = audio.SoundLoader.load('song.mp3')

        assert isinstance(sound, two)
        assert three.loaded == []
        assert log.at('warning') == []
        assert any('one could not load song.mp3: one failed' in msg
                   for msg in log.at('debug'))

    def test_one_warning_names_every_candidate(self, registry, log, audio):
        registry(
            make_provider('one', fail=load_error('bad header')),
            make_provider('other', extensions=('wav',)),
            make_provider('two', fail=ValueError('boom')))

        assert audio.SoundLoader.load('song.mp3') is None

        assert log.at('warning') == [
            'Audio: Unable to load song.mp3: one: bad header; two: boom']

    def test_strict_mode_raises_the_same_message(
            self, registry, log, strict, audio):
        registry(make_provider('one', fail=load_error('bad header')))

        with pytest.raises(audio.SoundLoadError,
                           match='Unable to load song.mp3: one: bad header'):
            audio.SoundLoader.load('song.mp3')

    def test_no_provider_plays_the_extension(self, registry, log, audio):
        registry(make_provider('one'))

        assert audio.SoundLoader.load('song.xyz') is None
        assert log.at('warning') == [
            "Audio: No provider plays 'xyz' files (song.xyz)"]

    def test_exception_without_message_uses_its_type(
            self, registry, log, audio):
        registry(make_provider('one', fail=RuntimeError()))

        audio.SoundLoader.load('song.mp3')

        assert log.at('warning') == [
            'Audio: Unable to load song.mp3: one: RuntimeError']


class TestPreference:

    def test_preference_is_tried_first(self, registry, log, audio):
        one, two = registry(make_provider('one'), make_provider('two'))

        sound = audio.SoundLoader.load(
            'song.mp3', audio_output_provider='TWO')

        assert isinstance(sound, two)
        assert one.loaded == []

    def test_failed_preference_falls_back_without_retry(
            self, registry, log, audio):
        one, two = registry(
            make_provider('one'),
            make_provider('two', fail=load_error('bad header')))

        sound = audio.SoundLoader.load(
            'song.mp3', audio_output_provider='two')

        assert isinstance(sound, one)
        assert len(two.instances) == 1
        assert log.at('warning') == [
            "Audio: Provider 'two' failed to load <song.mp3>: bad header. "
            "Falling back to default priority."]

    def test_failed_preference_is_in_the_aggregate(
            self, registry, log, audio):
        registry(
            make_provider('one', fail=load_error('one failed')),
            make_provider('two', fail=load_error('two failed')))

        assert audio.SoundLoader.load(
            'song.mp3', audio_output_provider='two') is None

        assert log.at('warning')[-1] == (
            'Audio: Unable to load song.mp3: two: two failed; '
            'one: one failed')

    def test_unknown_preference_falls_back(self, registry, log, audio):
        one, = registry(make_provider('one'))

        sound = audio.SoundLoader.load(
            'song.mp3', audio_output_provider='nope')

        assert isinstance(sound, one)
        assert "Provider 'nope' not found" in log.at('warning')[0]

    def test_incompatible_preference_falls_back(self, registry, log, audio):
        one, wav = registry(
            make_provider('one'), make_provider('wav', extensions=('wav',)))

        sound = audio.SoundLoader.load(
            'song.mp3', audio_output_provider='wav')

        assert isinstance(sound, one)
        assert "does not support 'mp3'" in log.at('warning')[0]

    @pytest.mark.parametrize('name, error', [
        ('nope', ValueError),
        ('wav', ValueError),
        ('two', 'SoundLoadError'),
    ])
    def test_strict_mode(self, registry, log, strict, audio, name, error):
        one, wav, two = registry(
            make_provider('one'),
            make_provider('wav', extensions=('wav',)),
            make_provider('two', fail=load_error('bad header')))
        if error == 'SoundLoadError':
            error = audio.SoundLoadError

        with pytest.raises(error):
            audio.SoundLoader.load('song.mp3', audio_output_provider=name)
        assert one.loaded == []


class TestAsyncConfirm:
    """A provider that learns about failures asynchronously confirms in
    load() before returning."""

    @staticmethod
    def make_async(name, outcome, timeout=0.2):
        from kivy.core.audio_output import SoundLoadError
        base = make_provider(name)

        class AsyncSound(base):
            def load(self):
                done = threading.Event()
                result = {}

                def native():
                    if outcome == 'error':
                        result['error'] = 'could not demux'
                    if outcome != 'hang':
                        done.set()
                threading.Thread(target=native, daemon=True).start()
                if not done.wait(timeout):
                    raise SoundLoadError(
                        'no answer within %.1f s' % timeout)
                if 'error' in result:
                    raise SoundLoadError(result['error'])
                super().load()

        return AsyncSound

    @pytest.mark.parametrize('outcome, message', [
        ('error', 'could not demux'),
        ('hang', 'no answer within 0.2 s'),
    ])
    def test_failure_falls_back(self, registry, log, audio, outcome,
                                message):
        async_, sync = registry(
            self.make_async('async', outcome), make_provider('sync'))

        sound = audio.SoundLoader.load('song.mp3')

        assert isinstance(sound, sync)
        assert any('async could not load song.mp3: ' + message in msg
                   for msg in log.at('debug'))

    def test_success_returns_it(self, registry, log, audio):
        async_, sync = registry(
            self.make_async('async', 'ok'), make_provider('sync'))

        assert isinstance(audio.SoundLoader.load('song.mp3'), async_)


class TestSourceChange:

    def test_failure_after_construction_dispatches_on_error(
            self, registry, log, audio):
        one, = registry(make_provider(
            'one', fail=lambda source: (
                load_error('bad header') if 'bad' in source else None)))
        sound = audio.SoundLoader.load('good.mp3')
        sound.play()

        sound.source = 'bad.mp3'

        assert sound.events == ['play', 'stop', ('error', 'bad header')]
        assert sound.state == 'stop'
        assert sound.native is None
        assert log.at('error') == ['Audio: one: bad header (bad.mp3)']
        assert log.at('warning') == []

    def test_other_exception_after_construction(self, registry, log, audio):
        registry(make_provider(
            'one', fail=lambda source: (
                KeyError('x') if 'bad' in source else None)))
        sound = audio.SoundLoader.load('good.mp3')

        sound.source = 'bad.mp3'

        assert sound.events == [('error', "'x'")]
        assert any('Traceback' in msg for msg in log.at('debug'))


class TestFailedConstruction:

    @pytest.mark.parametrize('error', [load_error, KeyError])
    def test_unload_runs_and_instance_is_collected(
            self, registry, log, audio, error):
        from kivy.clock import Clock
        base = make_provider('one')
        events = []

        class Leaky(base):
            def __init__(self, **kwargs):
                self.poll = None
                super().__init__(**kwargs)

            def load(self):
                self.poll = Clock.schedule_interval(self.tick, 1 / 30.)
                events.append(self.poll)
                raise error('bad header')

            def tick(self, dt):
                pass

            def unload(self):
                if self.poll is not None:
                    self.poll.cancel()
                    self.poll = None
                super().unload()

        Leaky.instances = []
        registry(Leaky)

        assert audio.SoundLoader.load('song.mp3') is None

        assert len(events) == 1
        assert not events[0].is_triggered
        events.clear()
        gc.collect()
        assert [ref() for ref in Leaky.instances] == [None]

    def test_unload_runs_once(self, registry, log, audio):
        base = make_provider('one')
        unloads = []

        class Failing(base):
            def load(self):
                raise load_error()

            def unload(self):
                unloads.append(self.source)
                super().unload()

        registry(Failing)
        audio.SoundLoader.load('song.mp3')

        # The first call is on_source's usual unload before loading.
        assert unloads == ['song.mp3', 'song.mp3']

    def test_exception_reaches_the_loader(self, audio):
        cls = make_provider('one', fail=load_error('bad header'))

        with pytest.raises(audio.SoundLoadError, match='bad header'):
            cls(source='song.mp3')


# C3, C4. Events and state


@pytest.fixture
def sound(registry, log, audio):
    registry(make_provider('one'))
    return audio.SoundLoader.load('song.mp3')


class TestTransitions:

    def test_play_from_stop(self, sound):
        sound.play()
        assert (sound.state, sound.events) == ('play', ['play'])

    def test_play_while_playing_restarts(self, sound):
        sound.play()
        sound.pos = 4
        sound.play()
        assert (sound.state, sound.events) == (
            'play', ['play', 'stop', 'play'])
        assert sound.pos == 0

    def test_play_while_paused_restarts(self, sound):
        sound.play()
        sound.pause()
        sound.play()
        assert (sound.state, sound.events) == (
            'play', ['play', 'stop', 'play'])

    def test_pause_and_resume(self, sound):
        sound.play()
        sound.pause()
        assert (sound.state, sound.events) == ('pause', ['play'])
        sound.resume()
        assert (sound.state, sound.events) == ('play', ['play'])

    def test_pause_and_resume_do_nothing_otherwise(self, sound):
        sound.resume()
        sound.pause()
        assert (sound.state, sound.events) == ('stop', [])
        sound.play()
        sound.resume()
        assert sound.state == 'play'
        sound.pause()
        sound.pause()
        assert sound.state == 'pause'

    @pytest.mark.parametrize('paused', [False, True])
    def test_stop(self, sound, paused):
        sound.play()
        if paused:
            sound.pause()
        sound.stop()
        assert (sound.state, sound.events) == ('stop', ['play', 'stop'])

    def test_stop_while_stopped_does_nothing(self, sound):
        sound.stop()
        assert (sound.state, sound.events) == ('stop', [])

    def test_end_without_loop(self, sound, now):
        sound.play()
        now[0] += 10
        sound.reach_end()
        assert (sound.state, sound.events) == (
            'stop', ['play', 'eos', 'stop'])

    def test_end_with_loop(self, sound, now):
        sound.loop = True
        sound.play()
        now[0] += 10
        sound.reach_end()
        assert (sound.state, sound.events, sound.restarts) == (
            'play', ['play'], 1)

    def test_end_reported_twice_dispatches_once(self, sound, now):
        sound.play()
        now[0] += 10
        sound._do_eos()
        sound._do_eos()
        assert sound.events == ['play', 'eos', 'stop']

    def test_eos_while_paused_or_stopped_is_ignored(self, sound):
        sound._do_eos()
        sound.play()
        sound.pause()
        sound._do_eos()
        assert (sound.state, sound.events) == ('pause', ['play'])

    @pytest.mark.parametrize('paused', [False, True])
    def test_failure(self, sound, log, paused):
        sound.play()
        if paused:
            sound.pause()
        sound._do_error('device lost')
        assert (sound.state, sound.events) == (
            'stop', ['play', ('error', 'device lost')])
        assert log.at('error') == ['Audio: one: device lost (song.mp3)']

    @pytest.mark.parametrize('start', ['stop', 'play', 'pause'])
    def test_unload(self, sound, start):
        if start != 'stop':
            sound.play()
            if start == 'pause':
                sound.pause()
            sound.events.clear()
        sound.unload()
        assert sound.state == 'stop'
        assert sound.events == ([] if start == 'stop' else ['stop'])

    def test_source_change_on_stopped_sound_dispatches_nothing(self, sound):
        sound.source = 'other.mp3'
        assert (sound.state, sound.events) == ('stop', [])
        assert sound.native == 'player'

    def test_source_change_while_playing(self, sound):
        sound.play()
        sound.source = 'other.mp3'
        assert (sound.state, sound.events) == ('stop', ['play', 'stop'])


class TestPauseFallback:

    def test_provider_without_pause_warns_once(self, registry, log, audio):
        from kivy.core.audio_output import Sound
        base = make_provider('nopause')

        class NoPause(base):
            pause = Sound.pause
            resume = Sound.resume

        registry(NoPause)
        sound = audio.SoundLoader.load('song.mp3')
        sound.play()

        sound.pause()
        sound.pause()
        sound.resume()

        assert sound.state == 'play'
        assert log.at('warning') == [
            'Audio: the nopause provider does not support pause() yet']


class TestDamagedData:

    def test_end_at_once_is_an_error(self, sound, now, log):
        sound.play()
        now[0] += 0.05
        sound.reach_end()

        assert sound.state == 'stop'
        assert sound.events == ['play', (
            'error', 'Playback ended after 0.05 s of 10.00 s; the audio data '
            'may be damaged')]
        assert log.at('error') == [
            'Audio: one: Playback ended after 0.05 s of 10.00 s; the audio '
            'data may be damaged (song.mp3)']

    def test_end_at_once_does_not_loop(self, sound, now):
        sound.loop = True
        sound.play()
        now[0] += 0.05
        sound.reach_end()

        assert sound.restarts == 0
        assert sound.state == 'stop'
        assert sound.events[-1][0] == 'error'

    def test_end_after_seek_near_the_end(self, sound, now):
        sound.play()
        now[0] += 1
        sound.seek(9.95)
        now[0] += 0.05
        sound.reach_end()

        assert sound.events == ['play', 'eos', 'stop']

    def test_unknown_length_never_matches(self, sound, now):
        sound.fake_length = 0
        sound.play()
        sound.reach_end()

        assert sound.events == ['play', 'eos', 'stop']

    def test_pitch_scales_the_expected_time(self, sound, now):
        sound.pitch = 2
        sound.play()
        now[0] += 0.51
        sound.reach_end()
        assert sound.events == ['play', 'eos', 'stop']

        sound.events.clear()
        sound.play()
        now[0] += 0.49
        sound.reach_end()
        assert sound.events[-1][0] == 'error'
        assert '0.49 s of 5.00 s' in sound.events[-1][1]

    def test_resume_marks_from_the_current_position(self, sound, now):
        sound.play()
        now[0] += 5
        sound.pos = 9.9
        sound.pause()
        now[0] += 100
        sound.resume()
        now[0] += 0.05
        sound.reach_end()

        assert sound.events == ['play', 'eos', 'stop']

    def test_resume_does_not_hide_an_early_end(self, sound, now):
        sound.play()
        sound.pause()
        now[0] += 100
        sound.resume()
        now[0] += 0.05
        sound.reach_end()

        assert sound.events[-1][0] == 'error'


# C6. Sources


class TestFileUrls:

    @pytest.mark.parametrize('plat, url, path', [
        ('linux', 'file:///home/a/b.mp3', '/home/a/b.mp3'),
        ('macosx', 'file://localhost/home/a%20b.mp3', '/home/a b.mp3'),
        ('android', 'file:///sdcard/Music/a.mp3', '/sdcard/Music/a.mp3'),
        ('win', 'file:///C:/Music/a.mp3', 'C:\\Music\\a.mp3'),
        ('win', 'file://localhost/C:/Music/a%20b.mp3', 'C:\\Music\\a b.mp3'),
        ('win', 'file://C:/Music/a.mp3', 'C:\\Music\\a.mp3'),
        ('win', 'file://server/share/a.mp3', '\\\\server\\share\\a.mp3'),
    ])
    def test_conversion(self, registry, log, audio, monkeypatch, plat, url,
                        path):
        monkeypatch.setattr(audio, 'platform', plat)
        one, = registry(make_provider('one'))

        sound = audio.SoundLoader.load(url)

        assert sound.source == path
        assert one.loaded == [path]

    @pytest.mark.parametrize('plat', ['linux', 'macosx', 'android', 'ios'])
    def test_remote_host_is_unsupported(self, registry, log, audio,
                                        monkeypatch, plat):
        monkeypatch.setattr(audio, 'platform', plat)
        one, = registry(make_provider('one'))

        assert audio.SoundLoader.load('file://server/share/a.mp3') is None
        assert log.at('warning') == [
            "Audio: Unsupported file URL host 'server' "
            "(file://server/share/a.mp3)"]
        assert one.loaded == []

    def test_extension_comes_from_the_path(self, registry, log, audio,
                                           monkeypatch):
        monkeypatch.setattr(audio, 'platform', 'linux')
        mp3, wav = registry(
            make_provider('mp3', extensions=('mp3',)),
            make_provider('wav', extensions=('wav',)))

        sound = audio.SoundLoader.load('file:///x/a%2Ewav')

        assert isinstance(sound, wav)


class TestUrlOwners:

    def test_first_declaring_provider_owns_the_scheme(
            self, registry, log, audio):
        # Windows after phase 3: gstplayer also declares http.
        sdl3, mf, gst = registry(
            make_provider('sdl3'),
            make_provider('mediafoundation', schemes=('http', 'https')),
            make_provider('gstplayer', schemes=('http', 'https', 'rtsp')))

        sound = audio.SoundLoader.load('HTTP://example.com/live')

        assert isinstance(sound, mf)
        assert gst.loaded == [] and sdl3.loaded == []

    def test_preference_that_declares_the_scheme_owns_it(
            self, registry, log, audio):
        sdl3, mf, gst = registry(
            make_provider('sdl3'),
            make_provider('mediafoundation', schemes=('http', 'https')),
            make_provider('gstplayer', schemes=('http', 'https', 'rtsp')))

        sound = audio.SoundLoader.load(
            'https://example.com/a.mp3', audio_output_provider='gstplayer')

        assert isinstance(sound, gst)
        assert log.at('warning') == []

    def test_preference_without_the_scheme_warns(self, registry, log, audio):
        sdl3, mf = registry(
            make_provider('sdl3'),
            make_provider('mediafoundation', schemes=('http', 'https')))

        sound = audio.SoundLoader.load(
            'https://example.com/a.mp3', audio_output_provider='sdl3')

        assert isinstance(sound, mf)
        assert log.at('warning') == [
            "Audio: Provider 'sdl3' does not open 'https://' URLs. "
            "Using the default provider."]

    def test_no_fallback_among_url_providers(self, registry, log, audio):
        mf, gst = registry(
            make_provider('mediafoundation', schemes=('http',),
                          fail=load_error('no network')),
            make_provider('gstplayer', schemes=('http',)))

        assert audio.SoundLoader.load('http://example.com/a.mp3') is None

        assert gst.loaded == []
        assert log.at('warning') == [
            'Audio: Unable to load http://example.com/a.mp3: '
            'mediafoundation: no network']

    def test_unknown_scheme(self, registry, log, audio):
        registry(make_provider('one', schemes=('http',)))

        assert audio.SoundLoader.load('rtsp://cam/stream') is None
        assert log.at('warning') == [
            "Audio: No provider opens 'rtsp' URLs (rtsp://cam/stream)"]

    def test_unknown_scheme_strict(self, registry, log, strict, audio):
        registry(make_provider('one'))

        with pytest.raises(audio.SoundLoadError):
            audio.SoundLoader.load('rtsp://cam/stream')

    def test_urls_skip_the_extension_and_resource_find(
            self, registry, log, audio, monkeypatch):
        def unexpected(*args):
            pytest.fail('resource_find() called for a URL')
        monkeypatch.setattr(audio, 'resource_find', unexpected)
        owner, = registry(make_provider(
            'owner', extensions=('mp3',), schemes=('https',)))

        sound = audio.SoundLoader.load('https://example.com/stream?id=4')

        assert isinstance(sound, owner)

    def test_later_failure_is_on_error(self, registry, log, audio, clock):
        owner, = registry(make_provider('owner', schemes=('https',)))
        sound = audio.SoundLoader.load('https://example.com/live')
        sound.play()

        thread = threading.Thread(
            target=sound._post, args=(sound._do_error, 'stream dropped'))
        thread.start()
        thread.join()
        assert sound.events == ['play']
        clock.run()

        assert sound.events == ['play', ('error', 'stream dropped')]
        assert log.at('warning') == []


# C9. Lifecycle


class TestLifecycle:

    def test_post_runs_on_the_clock(self, sound, clock):
        sound._post(sound.events.append, 'posted')
        assert sound.events == []
        clock.run()
        assert sound.events == ['posted']

    def test_post_after_unload_is_dropped(self, sound, clock):
        sound.play()
        sound._post(sound._do_error, 'late')
        sound.unload()
        clock.run()
        assert sound.events == ['play', 'stop']

    def test_post_after_source_change_is_dropped(self, sound, clock, now):
        sound.play()
        sound._post(sound._do_eos)
        sound.source = 'other.mp3'
        sound.play()
        clock.run()
        assert sound.events == ['play', 'stop', 'play']
        assert sound.state == 'play'

    def test_unload_twice_is_harmless(self, sound):
        sound.play()
        sound.unload()
        sound.unload()
        assert (sound.state, sound.events) == ('stop', ['play', 'stop'])

    def test_unload_during_async_load_drops_the_result(self, sound, clock):
        ready = []

        def native_ready():
            sound._post(ready.append, 'ready')
        sound._post(ready.append, 'early')
        clock.run()
        native_ready()
        sound.unload()
        clock.run()
        assert ready == ['early']


# Real providers


# Providers whose load() doesn't raise SoundLoadError yet; each provider's
# PR removes its entry (S3, S4, W3, W4a, W4b, M2).
_NOT_RAISING_YET = {'sdl3', 'avplayer', 'gstplayer', 'android', 'ffpyplayer'}


def _real_providers():
    from kivy.core.audio_output import SoundLoader
    return [
        pytest.param(cls._provider_name, marks=pytest.mark.xfail(
            strict=True, reason='does not raise SoundLoadError yet'))
        if cls._provider_name in _NOT_RAISING_YET else cls._provider_name
        for cls in SoundLoader._classes]


@pytest.mark.parametrize('name', _real_providers())
def test_real_provider_raises_for_a_missing_file(name, audio, tmp_path):
    cls = audio.SoundLoader._loaders_by_name[name]
    missing = os.path.join(str(tmp_path), 'missing.wav')
    with pytest.raises(audio.SoundLoadError):
        cls(source=missing)
