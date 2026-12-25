'''
Helpers for the audio tests
===========================

Shared CI runners stall now and then, for a second or more. A test that
waits for something to happen (a sound to load, start, end or report an
error) gets longer to wait when ``CI`` is set, as GitHub Actions does: a
longer wait costs nothing when the event comes on time. Fixed waits, which
check that something does *not* happen, stay as they are.

``KIVY_TEST_AUDIO_REQUIRE`` names the providers that must play, separated
by commas (``sdl3,gstplayer``). Their tests fail where they would otherwise
skip (provider missing, or nothing plays), so a CI job can't lose them
silently.

``KIVY_TEST_AUDIO_FORMATS`` picks the formats the behavior tests play.
Unset, each provider plays one format, plus the few format cases that
check Kivy logic of their own: what Kivy adds to a provider is the same
for every format, and the decoders are the framework's. ``all`` plays every
format a provider claims, which CI does when a change touches the audio
providers, their dependencies or how they are installed
(``.ci/audio_formats.sh``). A list such as ``m4a,aac`` plays only those.

Checks of how fast a provider is (how late it reports an end, how quickly
a seek lands, how far a paused sound drifts) measure the machine as much as
the provider, so on a shared runner they mean nothing. Tests marked
:data:`audio_timing` run only with ``KIVY_TEST_AUDIO_TIMING=1``, which no
CI job sets: run them on a machine with an audio device when you change a
provider.

.. warning::

    Internal to Kivy's tests.
'''

import os

import pytest

__all__ = ('CI_FACTOR', 'timeout', 'required_providers', 'skip_or_fail',
           'TIMING', 'audio_timing', 'formats_wanted')

#: How much longer a wait for a condition is under CI.
CI_FACTOR = 5 if os.environ.get('CI') else 1

#: True when ``KIVY_TEST_AUDIO_TIMING=1``: the timing checks run.
TIMING = os.environ.get('KIVY_TEST_AUDIO_TIMING') == '1'

#: Marks a test that checks how fast a provider is. Skipped unless
#: :data:`TIMING`.
audio_timing = pytest.mark.skipif(
    not TIMING, reason='timing check: run with KIVY_TEST_AUDIO_TIMING=1 on '
    'a machine with an audio device')


def timeout(seconds):
    '''A deadline for waiting on a condition: ``seconds``, times
    :data:`CI_FACTOR`.'''
    return seconds * CI_FACTOR


def formats_wanted():
    '''What ``KIVY_TEST_AUDIO_FORMATS`` asks for: ``None`` when unset (the
    gate formats), ``'all'``, or a set of extensions.'''
    value = os.environ.get('KIVY_TEST_AUDIO_FORMATS', '').strip().lower()
    if not value:
        return None
    if value == 'all':
        return 'all'
    return {ext.strip() for ext in value.split(',') if ext.strip()}


def required_providers():
    '''The provider names in ``KIVY_TEST_AUDIO_REQUIRE``, as a set.'''
    names = os.environ.get('KIVY_TEST_AUDIO_REQUIRE', '').split(',')
    return {name.strip() for name in names if name.strip()}


def skip_or_fail(provider_name, reason):
    '''Skips the test with ``reason``, or fails it if ``provider_name`` is
    required here.'''
    if provider_name in required_providers():
        pytest.fail('%s is in KIVY_TEST_AUDIO_REQUIRE, but: %s' % (
            provider_name, reason), pytrace=False)
    pytest.skip(reason)
