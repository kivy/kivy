'''
Audio Output
=====

Load an audio sound and play it with::

    from kivy.core.audio_output import SoundLoader

    sound = SoundLoader.load('mytest.wav')
    if sound:
        print("Sound found at %s" % sound.source)
        print("Sound is %.3f seconds" % sound.length)
        sound.play()

You should not use the Sound class directly. The class returned by
:func:`SoundLoader.load` will be the best sound provider for that particular
file type, so it might return different Sound classes depending the file type.

Event dispatching and state changes
-----------------------------------

Audio is often processed in parallel to your code. This means you often need to
enter the Kivy :func:`eventloop <kivy.base.EventLoopBase>` in order to allow
events and state changes to be dispatched correctly.

You seldom need to worry about this as Kivy apps typically always
require this event loop for the GUI to remain responsive, but it is good to
keep this in mind when debugging or running in a
`REPL <https://en.wikipedia.org/wiki/Read%E2%80%93eval%E2%80%93print_loop>`_
(Read-eval-print loop).

.. versionchanged:: 1.10.0
    The pygst and gi providers have been removed.

.. versionchanged:: 1.8.0
    There are now 2 distinct Gstreamer implementations: one using Gi/Gst
    working for both Python 2+3 with Gstreamer 1.0, and one using PyGST
    working only for Python 2 + Gstreamer 0.10.

.. note::

    The core audio library does not support recording audio. If you require
    this functionality, please refer to the
    `audiostream <https://github.com/kivy/audiostream>`_ extension.

Provider selection
------------------

.. versionadded:: 3.0.0

By default, Kivy automatically selects an audio provider based on platform
defaults and file type. You can override this to use a specific provider.

Provider order
~~~~~~~~~~~~~~

A file goes to the first provider, in this order, that claims its extension:

- ``sdl3``, on every platform. It plays wav, ogg, flac and mp3 everywhere,
  plus the formats its SDL3_mixer build adds (see
  :class:`~kivy.core.audio_output.audio_sdl3.SoundSDL3`).
- The platform's own provider, for what SDL3 doesn't play: ``avplayer`` on
  macOS and iOS (m4a, aac, caf, aiff), ``android`` on Android (m4a, aac,
  opus, MIDI, ``content://`` URIs).
- ``gstplayer``, where GStreamer is installed (Windows, Linux, Raspberry Pi).
- ``ffpyplayer``, where it's installed.

To change the order, set ``KIVY_AUDIO_OUTPUT`` (see :ref:`environment`) or
pass ``audio_output_provider`` to :meth:`SoundLoader.load`.

On Android, ``sdl3`` sounds pause when the app goes to the background and
resume when it returns. Android only lets an app keep playing in the
background from a foreground service, which Kivy doesn't provide. On iOS,
sounds keep playing in the background only if the app's ``Info.plist``
lists ``audio`` in ``UIBackgroundModes`` and the audio session category
allows it. ``sdl3``'s default category, ``playback``, does; ``ambient`` and
``soloambient`` (see ``KIVY_AUDIO_CATEGORY`` in :ref:`environment`) don't.

.. versionchanged:: 3.0.0
    ``sdl3`` is tried first on every platform.

Querying available providers
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

To see which providers are available on your system::

    from kivy.core.audio_output import SoundLoader
    print(SoundLoader.available_providers())  # e.g., ['sdl3', 'ffpyplayer']

Using ``audio_output_provider`` parameter
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Specify a provider when loading a sound::

    from kivy.core.audio_output import SoundLoader

    # Load with SDL3 provider
    sound = SoundLoader.load('music.mp3', audio_output_provider='sdl3')

    # Load with ffpyplayer provider
    sound = SoundLoader.load('music.mp3', audio_output_provider='ffpyplayer')

Strict mode
~~~~~~~~~~~

By default, if a requested provider is unavailable or fails, Kivy logs a warning
and falls back to other providers. Enable strict mode to raise exceptions instead::

    import os
    os.environ['KIVY_PROVIDER_STRICT'] = '1'
    import kivy

In strict mode:

- Invalid provider names raise ``ValueError``
- Provider load failures raise :class:`SoundLoadError`
- No fallback to other providers occurs

This is useful during development to catch configuration errors immediately.

Errors
------

.. versionadded:: 3.0.0

When a provider can't open a file, :meth:`SoundLoader.load` tries the next
provider that claims the file's extension. If none can open it, one warning
names every provider tried and its reason, and :meth:`SoundLoader.load`
returns ``None`` (or raises :class:`SoundLoadError` in strict mode)::

    Audio: Unable to load song.m4a: sdl3: <reason>; gstplayer: <reason>

A sound that loaded but can't be played dispatches ``on_error`` with a
message, after setting :attr:`Sound.state` to ``'stop'``. ``on_stop`` is not
dispatched in that case. Typical causes: playback fails because the file's
audio data is damaged, the audio device is lost, a stream drops, or a new
:attr:`Sound.source` set on an existing sound can't be opened. Without a
handler, the error is only logged.

Some damaged files can't be told apart from real ones: a provider may play
their data as noise, then end normally.

End of stream
-------------

.. versionadded:: 3.0.0

When a sound reaches its end and :attr:`Sound.loop` is ``False``,
``on_eos`` is dispatched, then ``on_stop``. ``on_stop`` alone means the
sound was stopped (by :meth:`Sound.stop`, :meth:`Sound.unload` or a new
:attr:`Sound.source`) before reaching its end.

``on_play`` and :attr:`Sound.state` change as soon as :meth:`Sound.play` is
called. How long the sound then takes to be heard, and how long after its
end ``on_eos`` is dispatched, depend on the provider and the platform.

Pausing
-------

.. versionadded:: 3.0.0

:meth:`Sound.pause` keeps the position and sets :attr:`Sound.state` to
``'pause'``; :meth:`Sound.resume` continues from there. No event is
dispatched; bind :attr:`Sound.state` to follow it. :meth:`Sound.play` always
starts from the beginning, also from ``'pause'``.

Stopping and unloading
----------------------

.. versionchanged:: 3.0.0

- :meth:`Sound.play` on a playing or paused sound restarts it from the
  beginning: ``on_stop``, then ``on_play``.
- :meth:`Sound.stop` on a stopped sound does nothing.
- :meth:`Sound.unload`, and setting :attr:`Sound.source`, stop a playing or
  paused sound with exactly one ``on_stop`` and leave :attr:`Sound.state` at
  ``'stop'``. On a stopped sound they dispatch nothing.
- After :meth:`Sound.unload`, no event arrives for the old source, and the
  provider releases its native player at once rather than at garbage
  collection.

Sources
-------

.. versionadded:: 3.0.0

:meth:`SoundLoader.load` accepts a local path, a ``file://`` URL (converted
to a local path) or another URL. A URL goes to the provider that opens its
scheme on that platform (see :meth:`Sound.schemes`), and only that provider
is tried:

===================  ==========================================================
Platform             URL schemes (provider)
===================  ==========================================================
macOS, iOS           ``http``, ``https`` (``avplayer``)
Android              ``content`` (``android``); ``http``, ``https``
                     (``android``, when the app includes Media3)
Windows              ``http``, ``https`` (``mediafoundation``); ``rtsp``,
                     ``rtspt`` (``gstplayer``, if GStreamer is installed)
Linux, Raspberry Pi  ``http``, ``https``, ``rtsp``, ``rtspt`` (``gstplayer``)
===================  ==========================================================

Without GStreamer, ``ffpyplayer`` (if installed) opens the ``http``, ``https``
and ``rtsp`` URLs no provider above opens.

The provider returns a URL's sound at once and opens it in the background:
:attr:`Sound.length` is 0 until it is known, and a URL that can't be opened
dispatches ``on_error``.

'''

__all__ = ('Sound', 'SoundLoader', 'SoundLoadError')

import os
import re
import time
import traceback
from urllib.parse import urlsplit, unquote

from kivy.clock import Clock
from kivy.logger import Logger
from kivy.event import EventDispatcher
from kivy.core import core_register_libs, load_with_provider_selection, \
    _is_strict_mode, get_provider_modules, make_provider_tuple
from kivy.resources import resource_find
from kivy.properties import StringProperty, NumericProperty, OptionProperty, \
    AliasProperty, BooleanProperty, BoundedNumericProperty
from kivy.utils import platform, path_to_str
from kivy.setupconfig import USE_SDL3

from sys import float_info


class SoundLoadError(Exception):
    '''Raised by a provider's :meth:`Sound.load` when it can't open the
    source. The message names the cause; :class:`SoundLoader` adds the
    provider name and the source.

    In strict mode (``KIVY_PROVIDER_STRICT=1``), :meth:`SoundLoader.load`
    raises it when no provider can open a file.

    .. versionadded:: 3.0.0
    '''


_AUDIO_CATEGORIES = {
    'ambient': 'AVAudioSessionCategoryAmbient',
    'soloambient': 'AVAudioSessionCategorySoloAmbient',
    'playback': 'AVAudioSessionCategoryPlayback',
    'playandrecord': 'AVAudioSessionCategoryPlayAndRecord',
}


def _audio_category():
    # The iOS audio session category KIVY_AUDIO_CATEGORY names, or None
    # for the default.
    category = os.environ.get('KIVY_AUDIO_CATEGORY')
    if not category:
        return None
    name = _AUDIO_CATEGORIES.get(category.lower())
    if name is None:
        Logger.warning(
            'Audio: Ignoring unknown KIVY_AUDIO_CATEGORY {!r}, expected one '
            'of {}'.format(category, ', '.join(_AUDIO_CATEGORIES)))
    return name


_URL_RE = re.compile(r'^([A-Za-z][A-Za-z0-9+.-]*)://')
_DRIVE_RE = re.compile(r'^[A-Za-z]:')


def _file_url_to_path(url):
    # Returns the local path for a file:// URL, or None if its host can't be
    # a local file on this platform.
    parts = urlsplit(url)
    host = parts.netloc
    path = unquote(parts.path)
    if platform == 'win':
        if _DRIVE_RE.match(host):
            # file://C:/Music/a.wav
            path, host = host + path, ''
        if host in ('', 'localhost'):
            if path.startswith('/') and _DRIVE_RE.match(path[1:]):
                path = path[1:]
            return path.replace('/', '\\')
        return '\\\\' + host + path.replace('/', '\\')
    if host in ('', 'localhost'):
        return path
    return None


def _failure_message(exc):
    return str(exc) or type(exc).__name__


def _try_construct(classobj, source, failures):
    # Constructs classobj for source; on failure records (name, message) and
    # returns None. Only the message is kept: the exception's traceback
    # would keep the failed Sound and its native objects alive.
    try:
        return classobj(source=source)
    except Exception as e:
        failures.append((classobj._provider_name, _failure_message(e)))
        if not isinstance(e, SoundLoadError):
            Logger.debug('Audio: %s raised while loading <%s>:\n%s' % (
                classobj._provider_name, source, traceback.format_exc()))
        return None


def _give_up(message):
    if _is_strict_mode():
        raise SoundLoadError(message)
    Logger.warning(message)
    return None


class SoundLoader:
    '''Load a sound, using the best loader for the given file type.
    '''

    _classes = []
    _loaders_by_name = {}  # O(1) lookup by provider name

    @staticmethod
    def register(classobj):
        '''Register a new class to load the sound.'''
        Logger.debug('Audio: register %s' % classobj.__name__)

        # Require explicit _provider_name attribute (validate BEFORE adding to list)
        name = getattr(classobj, '_provider_name', None)
        if name is None:
            raise ValueError(
                f'{classobj.__name__} must define a _provider_name class attribute'
            )

        SoundLoader._classes.append(classobj)
        SoundLoader._loaders_by_name[name.lower()] = classobj

    @staticmethod
    def available_providers():
        '''Return a list of available audio provider names.

        The returned names can be used with the ``audio_provider`` parameter.

        .. versionadded:: 3.0.0

        :returns: List of provider name strings (e.g., ['sdl3', 'ffpyplayer'])
        '''
        return list(SoundLoader._loaders_by_name.keys())

    @staticmethod
    def load(filename, audio_output_provider=None) -> "Sound":
        '''Load a sound, and return a Sound() instance.

        :param filename: Path to the audio file to load, a ``file://`` URL,
            or a URL whose scheme a provider opens (see :meth:`Sound.schemes`).
        :param audio_output_provider: Optional provider name (e.g., 'sdl3',
            'ffpyplayer'), tried first. If it's unknown, doesn't claim the
            file, or fails to load it, a warning is logged and the other
            providers are tried in the default order. Use
            :meth:`available_providers` to get a list of available providers.

            .. versionadded:: 3.0.0

        :returns: A Sound instance, or None if no provider could open the
            source.
        :raises ValueError: If ``audio_output_provider`` is specified but not
            found or doesn't support the file format (when KIVY_PROVIDER_STRICT=1).
        :raises SoundLoadError: If no provider could open the source (when
            KIVY_PROVIDER_STRICT=1).

        .. versionchanged:: 3.0.0
            `filename` may be a :class:`os.PathLike` (e.g. :class:`pathlib.Path`)
            in addition to a ``str``.

        .. versionchanged:: 3.0.0
            If a provider fails to load the file, the next provider that
            claims its extension is tried. URLs go to the provider that opens
            their scheme (``content://`` to ``android``), without checking
            the extension. ``file://`` URLs are converted to local paths.
        '''
        # Coerce os.PathLike -> str so extension parsing below is safe even
        # when resource_find does not resolve the file.
        filename = path_to_str(filename)

        match = _URL_RE.match(filename)
        if match:
            scheme = match.group(1).lower()
            if scheme != 'file':
                return SoundLoader._load_url(
                    filename, scheme, audio_output_provider)
            path = _file_url_to_path(filename)
            if path is None:
                return _give_up('Audio: Unsupported file URL host %r (%s)' % (
                    urlsplit(filename).netloc, filename))
            filename = path

        rfn = resource_find(filename)
        if rfn is not None:
            filename = rfn
        ext = filename.split('.')[-1].lower()
        if '?' in ext:
            ext = ext.split('?')[0]

        failures = []
        skip = audio_output_provider.lower() if audio_output_provider else None

        def check_compatibility(provider_class, extension):
            """Check if provider supports the given extension."""
            return extension in provider_class.extensions()

        def try_load(provider_class, fname):
            """Try to load sound with the given provider."""
            return _try_construct(provider_class, fname, failures)

        def fallback_load():
            """Load using default provider priority, skipping the provider
            already tried as the preference."""
            candidates = [
                c for c in SoundLoader._classes
                if check_compatibility(c, ext)
                and c._provider_name.lower() != skip]
            if not candidates and not failures:
                return _give_up('Audio: No provider plays %r files (%s)' % (
                    ext, filename))
            for classobj in candidates:
                sound = _try_construct(classobj, filename, failures)
                if sound is not None:
                    for name, message in failures:
                        Logger.debug('Audio: %s could not load %s: %s' % (
                            name, filename, message))
                    return sound
            return _give_up('Audio: Unable to load %s: %s' % (
                filename,
                '; '.join('%s: %s' % failure for failure in failures)))

        return load_with_provider_selection(
            filename=filename,
            extension=ext,
            provider_name=audio_output_provider,
            providers_by_name=SoundLoader._loaders_by_name,
            category_name='Audio',
            check_compatibility=check_compatibility,
            try_load=try_load,
            fallback_load=fallback_load,
            failure_detail=lambda: failures[-1][1] if failures else None,
            load_error=SoundLoadError,
        )

    @staticmethod
    def _load_url(source, scheme, audio_output_provider):
        # A URL has one owner: the requested provider if it declares the
        # scheme, otherwise the first provider in priority order that does.
        # Only the owner is tried.
        owner = None
        if audio_output_provider:
            requested = SoundLoader._loaders_by_name.get(
                audio_output_provider.lower())
            if requested is None:
                message = 'Audio: Provider %r not found. Available: %s' % (
                    audio_output_provider, SoundLoader.available_providers())
            elif scheme in requested.schemes():
                owner = requested
            else:
                message = 'Audio: Provider %r does not open %r URLs.' % (
                    audio_output_provider, scheme + '://')
            if owner is None:
                if _is_strict_mode():
                    raise ValueError(message)
                Logger.warning(message + ' Using the default provider.')
        if owner is None:
            for classobj in SoundLoader._classes:
                if scheme in classobj.schemes():
                    owner = classobj
                    break
            else:
                return _give_up('Audio: No provider opens %r URLs (%s)' % (
                    scheme, source))
        failures = []
        sound = _try_construct(owner, source, failures)
        if sound is None:
            return _give_up('Audio: Unable to load %s: %s: %s' % (
                source, failures[0][0], failures[0][1]))
        return sound


class Sound(EventDispatcher):
    '''Represents a sound to play. This class is abstract, and cannot be used
    directly.

    Use SoundLoader to load a sound.

    :Events:
        `on_play`: None
            Fired when the sound is played.
        `on_stop`: None
            Fired when the sound is stopped, and after `on_eos` when it
            reaches its end.
        `on_eos`: None
            Fired when the sound reaches its end and isn't looping, just
            before `on_stop`.

            .. versionadded:: 3.0.0
        `on_error`: str
            Fired when a loaded sound can't be played. The argument is a
            message. :attr:`state` is already ``'stop'``, and `on_stop` is
            not fired.

            .. versionadded:: 3.0.0

    .. rubric:: Implementing a provider

    A provider subclasses :class:`Sound`, sets ``_provider_name`` and
    implements :meth:`extensions`, :meth:`load` and the playback methods.
    The rules every provider follows:

    - :meth:`load` raises :class:`SoundLoadError` when the source can't be
      opened, so :class:`SoundLoader` can try the next provider.
    - :meth:`play` calls :meth:`stop` first when :attr:`state` is ``'play'``
      or ``'pause'``, starts natively from position 0, then calls
      ``super().play()``. :meth:`stop`, :meth:`pause` and :meth:`resume` act
      natively, then call ``super()``.
    - At the end of the sound with :attr:`loop` off, call :meth:`_do_eos`
      (see :meth:`_ended_early` for a provider that restarts a looping
      sound itself); when playback fails, stop natively and call
      :meth:`_do_error`. After a seek, call :meth:`_mark_start`.
    - :meth:`unload` stops natively (calling ``Sound.stop()`` if it was
      playing), cancels its Clock events, detaches native callbacks,
      releases native objects, then calls ``super().unload()``. Set every
      attribute it uses before calling ``super().__init__()``, since it
      also runs when :meth:`load` fails during construction.
    - Deliver callbacks that arrive on other threads through :meth:`_post`.
    '''

    _provider_name = None
    # Internal provider name used for registration.

    # This must be set by provider implementations. Use
    # :meth:`SoundLoader.available_providers` to query available provider names.

    source = StringProperty(None)
    '''Filename / source of your audio file.

    .. versionadded:: 1.3.0

    .. versionchanged:: 3.0.0
        On Android, ``content://`` URIs from a ContentProvider (MediaStore,
        the Storage Access Framework, a share intent) are supported by the
        ``android`` provider. On macOS and iOS, ``http://`` and ``https://``
        URLs are streamed by the ``avplayer`` provider.

    :attr:`source` is a :class:`~kivy.properties.StringProperty` that defaults
    to None and is read-only. Use the :meth:`SoundLoader.load` for loading
    audio.
    '''

    volume = NumericProperty(1.)
    '''Volume, in the range 0-1. 1 means full volume, 0 means mute.

    .. versionadded:: 1.3.0

    :attr:`volume` is a :class:`~kivy.properties.NumericProperty` and defaults
    to 1.
    '''

    pitch = BoundedNumericProperty(1., min=float_info.epsilon)
    '''Playback speed factor: 2 plays twice as fast, .5 half as fast.

    Whether the pitch changes with the speed depends on the provider:
    ``sdl3`` and ``gstplayer`` change both together (2 is an octave
    higher); ``avplayer``, ``mediafoundation`` and ``android`` change the
    speed and keep the pitch. Providers clamp values outside their range
    (``avplayer``: 0.5 to 2).

    .. versionadded:: 1.10.0

    .. versionchanged:: 3.0.0
        Supported by every provider, not only SDL3.

    :attr:`pitch` is a :class:`~kivy.properties.NumericProperty` and defaults
    to 1.
    '''

    state = OptionProperty('stop', options=('stop', 'play', 'pause'))
    '''State of the sound, one of 'stop', 'play' or 'pause'.

    .. versionadded:: 1.3.0

    .. versionchanged:: 3.0.0
        Added 'pause'.

    :attr:`state` is a read-only :class:`~kivy.properties.OptionProperty`.'''

    loop = BooleanProperty(False)
    '''Set to True if the sound should automatically loop when it finishes.

    .. versionadded:: 1.8.0

    :attr:`loop` is a :class:`~kivy.properties.BooleanProperty` and defaults to
    False.'''

    __events__ = ('on_play', 'on_stop', 'on_eos', 'on_error')

    _no_pause_warned = set()

    def __init__(self, **kwargs):
        self._generation = 0
        self._constructed = False
        # (time.monotonic(), position) when playback last started or moved;
        # see _ended_early().
        self._start_mark = None
        super().__init__(**kwargs)
        self._constructed = True

    @staticmethod
    def extensions():
        '''File extensions (lower case, without the dot) this provider
        opens.'''
        return ()

    @staticmethod
    def schemes():
        '''URL schemes this provider opens, besides local files, for
        example ``('http', 'https')``. :class:`SoundLoader` gives a URL to
        the first provider in priority order whose schemes contain the URL's
        scheme.

        .. versionadded:: 3.0.0
        '''
        return ()

    def on_source(self, instance, filename):
        self.unload()
        if filename is None:
            return
        try:
            self.load()
        except Exception as e:
            try:
                self.unload()
            except Exception:
                Logger.debug('Audio: unload() failed after a failed load:\n'
                             + traceback.format_exc())
            if not self._constructed:
                # SoundLoader catches it and tries the next provider.
                raise
            if not isinstance(e, SoundLoadError):
                Logger.debug('Audio: %s raised while loading <%s>:\n%s' % (
                    self._provider_name, filename, traceback.format_exc()))
            self._do_error(_failure_message(e))

    def get_pos(self):
        '''
        Returns the current position of the audio file.
        Returns 0 if not playing.

        .. versionadded:: 1.4.1
        '''
        return 0

    def _get_length(self):
        return 0

    length = property(lambda self: self._get_length(),
                      doc='Get length of the sound (in seconds).')

    def load(self):
        '''Load the file into memory.

        .. versionchanged:: 3.0.0
            Providers raise :class:`SoundLoadError` when the source can't be
            opened.
        '''
        pass

    def unload(self):
        '''Unload the file from memory.

        A playing or paused sound is stopped first, with one `on_stop`.
        After that, no event is dispatched for the unloaded source.

        .. versionchanged:: 3.0.0
            Stops a playing sound with `on_stop`, and nothing else on a
            stopped one.
        '''
        if self.state != 'stop':
            Sound.stop(self)
        self._start_mark = None
        self._generation += 1

    def play(self):
        '''Play the file from the beginning.

        .. versionchanged:: 3.0.0
            On a playing or paused sound, restarts from the beginning
            (`on_stop`, then `on_play`). Use :meth:`resume` to continue a
            paused sound.
        '''
        self.state = 'play'
        self._mark_start()
        self.dispatch('on_play')

    def stop(self):
        '''Stop playback.

        .. versionchanged:: 3.0.0
            Does nothing, and dispatches nothing, on a stopped sound.
        '''
        if self.state == 'stop':
            return
        self._start_mark = None
        self.state = 'stop'
        self.dispatch('on_stop')

    def pause(self):
        '''Pause a playing sound, keeping its position. Does nothing unless
        :attr:`state` is ``'play'``.

        .. versionadded:: 3.0.0
        '''
        if self.state != 'play':
            return
        if type(self).pause is Sound.pause:
            # The provider doesn't pause natively; changing state alone
            # would report 'pause' while the sound keeps playing.
            name = self._provider_name
            if name not in Sound._no_pause_warned:
                Sound._no_pause_warned.add(name)
                Logger.warning(
                    'Audio: the %s provider does not support pause() yet'
                    % name)
            return
        self.state = 'pause'

    def resume(self):
        '''Continue a paused sound from where it was paused. Does nothing
        unless :attr:`state` is ``'pause'``.

        .. versionadded:: 3.0.0
        '''
        if self.state != 'pause':
            return
        self.state = 'play'
        self._mark_start()

    def seek(self, position):
        '''Go to the <position> (in seconds).

        .. note::
            Most sound providers cannot seek when the audio is stopped.
            Play then seek.
        '''
        pass

    def on_play(self):
        pass

    def on_stop(self):
        pass

    def on_eos(self):
        pass

    def on_error(self, error):
        pass

    # Provider helpers

    def _do_eos(self):
        '''For providers: call when playback reached the end with
        :attr:`loop` off. Sets :attr:`state` to ``'stop'``, dispatches
        `on_eos`, then `on_stop`.

        If the sound ended almost as soon as it started (see
        :meth:`_ended_early`), its data is probably damaged: dispatches
        `on_error` instead. Does nothing unless :attr:`state` is ``'play'``,
        so a provider that reports an end twice dispatches the events once.

        .. versionadded:: 3.0.0
        '''
        if self.state != 'play':
            return
        # A damaged file can end at once also with loop on, so this doesn't
        # check loop.
        early = self._ended_early()
        if early is not None:
            played, expected = early
            self._do_error(
                'Playback ended after %.2f s of %.2f s; the audio data may '
                'be damaged' % (played, expected))
            return
        self._start_mark = None
        self.state = 'stop'
        self.dispatch('on_eos')
        self.dispatch('on_stop')

    def _do_error(self, error):
        '''For providers: stop native playback first, then call this.
        Logs `error` once at error level, sets :attr:`state` to ``'stop'``
        without dispatching `on_stop`, then dispatches `on_error`.

        .. versionadded:: 3.0.0
        '''
        error = str(error)
        Logger.error('Audio: %s: %s (%s)' % (
            self._provider_name, error, self.source))
        self._start_mark = None
        self.state = 'stop'
        self.dispatch('on_error', error)

    def _mark_start(self, position=None):
        '''For providers: call after a seek, with the target position if
        :meth:`get_pos` doesn't report it yet. :meth:`play` and
        :meth:`resume` call it already.

        .. versionadded:: 3.0.0
        '''
        if position is None:
            position = self.get_pos()
        self._start_mark = (time.monotonic(), position)

    def _ended_early(self):
        '''For providers: returns ``(played, expected)`` in seconds if
        playback, having just reached the end, took under 10 % of the time
        it should have (``(length - position at the mark) / pitch``), else
        ``None``. A provider that restarts a looping sound itself checks it
        first: restart (and call :meth:`_mark_start`) only if it returns
        ``None``, otherwise call :meth:`_do_eos`, which reports the error.

        Wall time is the measure, since some frameworks move
        :meth:`get_pos` to the end on such an end. It counts the time
        playback takes to start, so a provider whose start or restart is
        slow compared with the sound's length may not catch a damaged
        sound. With an unknown :attr:`length` (0) the rule doesn't apply: a
        sound shorter than any threshold would be reported as damaged.

        .. versionadded:: 3.0.0
        '''
        if self._start_mark is None:
            return None
        length = self.length
        if not length or length <= 0:
            return None
        started, position = self._start_mark
        expected = (length - position) / self.pitch
        played = time.monotonic() - started
        if expected > 0 and played < 0.1 * expected:
            return played, expected
        return None

    def _post(self, callback, *args):
        '''For providers: run ``callback(*args)`` on Kivy's thread, unless
        :meth:`unload` (or a new :attr:`source`) has run in the meantime.
        Safe to call from any thread.

        .. versionadded:: 3.0.0
        '''
        generation = self._generation

        def run(dt):
            if self._generation == generation:
                callback(*args)
        Clock.schedule_once(run)


# The priority order is PROVIDER_CONFIGS['audio_output'] (or
# KIVY_AUDIO_OUTPUT); these lines only decide which providers each platform
# can import.
all_providers = get_provider_modules('audio_output')
audio_libs = []

if USE_SDL3:
    audio_libs.append(make_provider_tuple('sdl3', all_providers))

if platform in ('macosx', 'ios'):
    audio_libs.append(make_provider_tuple('avplayer', all_providers))
elif platform == 'android':
    audio_libs.append(make_provider_tuple('android', all_providers))
elif platform == 'win':
    audio_libs.append(make_provider_tuple('mediafoundation', all_providers))

try:
    from kivy.lib.gstplayer import GstPlayer  # NOQA
    audio_libs.append(make_provider_tuple('gstplayer', all_providers))
except ImportError:
    pass

audio_libs.append(make_provider_tuple('ffpyplayer', all_providers))

libs_loaded = core_register_libs('audio_output', audio_libs)
