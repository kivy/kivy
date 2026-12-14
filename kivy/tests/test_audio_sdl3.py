'''
SDL3 audio provider tests
=========================

How the sdl3 provider loops, which ``test_audio_behavior.py`` doesn't
check: it repeats a pass from SDL_mixer's stopped callback, and only if the
pass produced audio (see ``audio_sdl3.pyx``).

They skip without the sdl3 provider, and without an audio output device to
play on, unless ``KIVY_TEST_AUDIO_REQUIRE`` names ``sdl3``; see
``kivy/tests/audio_common.py``.
'''

import os
import time

import pytest

from kivy.tests.audio_common import skip_or_fail, timeout

if os.environ.get('KIVY_TEST_AUDIO') == '0':
    pytest.skip('Audio is not available', allow_module_level=True)

FIXTURES = os.path.join(os.path.dirname(__file__), 'audio_fixtures')


@pytest.fixture
def provider():
    try:
        from kivy.core.audio_output import audio_sdl3
    except ImportError as e:
        skip_or_fail('sdl3', 'the sdl3 provider is not available: %s' % e)
    return audio_sdl3.SoundSDL3


@pytest.fixture
def load(provider, kivy_clock):
    from kivy.core.audio_output import SoundLoadError
    sounds = []

    def load(name):
        try:
            sound = provider(source=os.path.join(FIXTURES, name))
        except SoundLoadError as e:
            skip_or_fail('sdl3', 'sdl3 cannot load %s: %s' % (name, e))
        sound.volume = 0.1
        sounds.append(sound)
        return sound
    yield load
    for sound in sounds:
        sound.unload()


def _pump(clock, seconds, until=None):
    # Waiting for a condition: longer under CI. A fixed wait stays fixed.
    if until is not None:
        seconds = timeout(seconds)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        clock.tick()
        if until is not None and until():
            return True
        time.sleep(0.01)
    return False


def _events(sound):
    events = []
    for name in ('on_play', 'on_eos', 'on_stop', 'on_error'):
        sound.bind(**{name: lambda *args, name=name: events.append(name)})
    return events


def test_loop_off_ends_the_pass_playing(load, kivy_clock):
    sound = load('short1.wav')
    events = _events(sound)
    sound.loop = True
    sound.play()
    if sound.state != 'play':
        skip_or_fail('sdl3', 'sdl3 cannot play here (no audio device?)')
    # Past the end of the first pass (1 s): still playing, no end events.
    _pump(kivy_clock, 1.3)
    assert sound.state == 'play'
    assert events == ['on_play']
    sound.loop = False
    assert _pump(kivy_clock, 1.3, lambda: sound.state == 'stop')
    assert events == ['on_play', 'on_eos', 'on_stop']


def test_looping_damaged_file_reports_an_error(load, kivy_clock):
    # Its frames don't decode; looping it must not lock up SDL_mixer.
    sound = load('damaged.flac')
    errors = []
    sound.bind(on_error=lambda sound, error: errors.append(error))
    sound.loop = True
    sound.play()
    assert _pump(kivy_clock, 3, lambda: errors)
    _pump(kivy_clock, 0.2)
    assert len(errors) == 1
    assert sound.state == 'stop'
