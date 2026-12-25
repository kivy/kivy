'''
Video
=====

The :class:`Video` widget is used to display video files and streams.
Depending on your Video core provider, platform, and plugins, you will
be able to play different formats. Our
:class:`~kivy.core.video.VideoBase` implementation is used under the
hood.

On Linux, including the Raspberry Pi, the ``gstplayer`` provider plays
through the system's GStreamer: local files, HTTP, HLS and DASH, in every
format the installed GStreamer plugins support. Kivy's wheels include it;
only GStreamer's runtime packages are needed. See
:class:`~kivy.core.video.video_gstplayer.VideoGstplayer` for details. On
Windows it is available as an alternative to Media Foundation with
``pip install "kivy[gstreamer]"``.

On macOS and iOS, the default AVFoundation provider plays whatever
AVFoundation can open, such as MP4 and MOV files with H.264 or HEVC
video. See :class:`~kivy.core.video.video_avfoundation.VideoAVFoundation`
for details.

On Windows, the default Media Foundation provider plays whatever the
system's installed decoders support. Standard MP4 (H.264 video, AAC
audio) works out of the box; HEVC, AV1, VP9 and MPEG-2 become playable
once Microsoft's matching video extensions are installed from the
Microsoft Store. Windows "N" and "KN" editions ship without Media
Foundation, so Kivy uses the next installed provider there unless the
Media Feature Pack is installed. See
:class:`~kivy.core.video.video_mediafoundation.VideoMediaFoundation`
for details.

On Android, the ``android`` provider plays video through androidx.media3
ExoPlayer, which the app has to add to its build as a Maven dependency
(see "Playing video" in the Android packaging guide). It plays what the
device's decoders support: H.264 everywhere, HEVC, VP9 and AV1 on most
recent devices, and HLS or DASH streams when the matching Media3 module is
added too. See :class:`~kivy.core.video.video_android.VideoAndroid` for
details.

Video loading is asynchronous - many properties are not available until
the video is loaded (when the texture is created)::

    def on_position_change(instance, value):
        print('The position in the video is', value)

    def on_duration_change(instance, value):
        print('The duration of the video is', value)

    video = Video(source='PandaSneezes.avi')
    video.bind(
        position=on_position_change,
        duration=on_duration_change
    )

One can define a preview image which gets displayed until the video is
started/loaded by passing ``preview`` to the constructor::

    video = Video(
        source='PandaSneezes.avi',
        preview='PandaSneezes_preview.png'
    )

One can display the placeholder image when the video stops by reacting on eos::

    def on_eos_change(self, inst, val):
        if val and self.preview:
            self.set_texture_from_resource(self.preview)

    video.bind(eos=on_eos_change)

If the video can't be loaded or played, for example because its format
has no installed decoder, :attr:`Video.state` changes to ``'stop'`` and
the ``on_error`` event fires with a message. A missing local file is
reported with any provider; other failures are reported by the GStreamer,
Media Foundation (Windows), AVFoundation (macOS, iOS) and Android providers.
Nothing is raised, so an app that doesn't handle it keeps running::

    def on_video_error(instance, error):
        print('Video failed:', error)

    video.bind(on_error=on_video_error)

.. versionadded:: 3.0.0

An observable :attr:`buffering` boolean for loading-overlay UX and a
provider-specific :attr:`options` dict were added in 3.0.0::

    video = Video(
        source='movie.mp4',
        state='play',
        # Provider-specific options forwarded opaquely; each provider
        # documents the keys it honors. AVFoundation example:
        options={'automatically_waits_to_minimize_stalling': False},
    )

    # Drive a loading overlay from a single rule that covers both the
    # initial wait and any mid-stream rebuffer:
    video.bind(
        loaded=lambda v, l: overlay.set_visible(
            not l or v.buffering),
        buffering=lambda v, b: overlay.set_visible(
            not v.loaded or b),
    )

Static thumbnails can be generated without instantiating a widget via
:meth:`Video.generate_thumbnail`::

    texture = Video.generate_thumbnail(
        'movie.mp4', time=5.0, size=(320, 180))
    if texture is not None:
        thumbnail_image.texture = texture

Network streams
---------------

To play a network stream, set :attr:`Video.source` to its URL::

    video = Video(source='rtsp://192.168.1.20:8554/stream', state='play')

Which streams play depends on the video provider:

.. list-table::
    :header-rows: 1

    * - Stream
      - GStreamer (Linux, Raspberry Pi; optional on Windows)
      - Media Foundation (Windows)
      - ExoPlayer (Android)
      - AVFoundation (macOS, iOS)
    * - RTSP, H.264 (``rtsp://``)
      - Yes
      - Yes
      - Yes, with ``media3-exoplayer-rtsp``
      - No
    * - RTSP, H.265
      - Yes
      - No
      - Depends on the device
      - No
    * - RTSP over TCP (``rtspt://``)
      - Yes
      - Yes
      - Yes, with ``media3-exoplayer-rtsp``
      - No
    * - HLS (``.m3u8``)
      - Yes (see below for Windows)
      - No
      - Yes, with ``media3-exoplayer-hls``
      - Yes
    * - DASH (``.mpd``)
      - Yes
      - No
      - Yes, with ``media3-exoplayer-dash``
      - No
    * - MJPEG over HTTP (IP cameras)
      - Yes
      - No
      - No
      - No

So on Windows, use GStreamer (``pip install "kivy[gstreamer-restricted]"``
and ``KIVY_VIDEO=gstplayer``) for HLS, DASH, MJPEG or RTSP H.265. Most HLS
streams use MPEG-TS segments, and GStreamer's MPEG-TS demuxer is in
``gstreamer-plugins-restricted``. The ``gstreamer`` selector alone plays HLS
with fMP4 segments and DASH. On Android, add the Media3 module for each kind
of stream the app plays (see :ref:`packaging_android_video`).

On macOS and iOS, AVFoundation plays HLS, with MPEG-TS or fMP4 segments, and
fires ``on_error`` at once for the other streams. To show an RTSP camera
there, have a server such as
`MediaMTX <https://github.com/bluenviron/mediamtx>`_ repackage the stream as
HLS.

``rtspt://`` asks for RTP over TCP, not UDP. Use it when UDP is blocked or
unreliable, for example through NAT, a firewall or a VPN.

With GStreamer, Media Foundation and ExoPlayer, a live stream (RTSP, or HLS
without an end) has no duration: :attr:`duration` stays at 0 and
:meth:`seek` does nothing. Pausing and resuming work. After
``state = 'stop'``, ``state = 'play'`` joins the stream again where it is
now.

With AVFoundation, a live HLS stream can be seeked. :attr:`duration` is the
end of the part of the stream the server still lists, so it grows as the
stream plays, and :meth:`seek` moves within that part: ``seek(1)`` goes to
the live edge. After a pause, playback carries on from where it paused,
behind the live edge; call ``video.seek(1)`` to catch up. After
``state = 'stop'``, ``state = 'play'`` joins the stream again where it is
now.

If a stream can't be opened, ``on_error`` fires: the host can't be reached,
the path doesn't exist, the connection is refused, or the provider can't
play the format. A stream that stops after it started playing, because the
server or the network went away, may end with ``eos`` instead of
``on_error``. That depends on the provider and on how the connection ended,
and some providers send both. AVFoundation sends only ``on_error``, after
:attr:`buffering` has been ``True`` for about 30 seconds. To reconnect,
watch for either one, then reload the source. Setting ``state`` alone
doesn't reopen a stream that failed::

    def reconnect(dt):
        source = video.source
        video.source = ''
        video.source = source
        video.state = 'play'

    # A trigger runs once, even when eos and on_error both arrive.
    reconnect_later = Clock.create_trigger(reconnect, 3)
    video.bind(on_error=lambda *args: reconnect_later())
    video.bind(eos=lambda instance, value: value and reconnect_later())

On macOS and iOS, App Transport Security can block unencrypted ``http://``
to a host name, such as ``http://camera.example.com/live.m3u8``. Then
``on_error`` fires with a message that names App Transport Security. An IP
address or a ``.local`` name isn't blocked. To allow a host, add an exception for its
domain to the app's ``Info.plist``. With kivyforge, in ``pyproject.toml``:

.. code-block:: toml

    [tool.kivy.ios.info_plist.NSAppTransportSecurity.NSExceptionDomains."example.com"]
    NSExceptionAllowsInsecureHTTPLoads = true
    NSIncludesSubdomains = true

For a macOS app, use ``tool.kivy.macos.info_plist`` instead.
'''

__all__ = ('Video', )

from kivy.clock import Clock
from kivy.uix.image import Image
from kivy.core.video import Video as CoreVideo, VideoBase
from kivy.resources import resource_find
from kivy.properties import (BooleanProperty, DictProperty, NumericProperty,
                             OptionProperty, StringProperty)


class Video(Image):
    '''Video class. See module documentation for more information.

    :Events:
        `on_error`: error
            Fired when the video can't be loaded or played. `error` is a
            message describing the failure. :attr:`state` is already
            ``'stop'`` when it fires.

            .. versionadded:: 3.0.0
    '''

    __events__ = ('on_error', )

    preview = StringProperty(None, allownone=True)
    '''Filename / source of a preview image displayed before video starts.

    :attr:`preview` is a :class:`~kivy.properties.StringProperty` and
    defaults to None.

    If set, it gets displayed until the video is loaded/started.

    .. versionadded:: 2.1.0
    '''

    state = OptionProperty('stop', options=('play', 'pause', 'stop'))
    '''String, indicates whether to play, pause, or stop the video::

        # start playing the video at creation
        video = Video(source='movie.mkv', state='play')

        # create the video, and start later
        video = Video(source='movie.mkv')
        # and later
        video.state = 'play'

    :attr:`state` is an :class:`~kivy.properties.OptionProperty` and defaults
    to 'stop'.
    '''

    eos = BooleanProperty(False)
    '''Boolean, indicates whether the video has finished playing or not
    (reached the end of the stream).

    :attr:`eos` is a :class:`~kivy.properties.BooleanProperty` and defaults to
    False.
    '''

    loaded = BooleanProperty(False)
    '''Boolean, indicates whether the video is loaded and ready for playback
    or not. When it becomes True, :attr:`duration`, :attr:`position` and
    :attr:`~kivy.uix.image.Image.texture` are already set.

    .. versionadded:: 1.6.0

    .. versionchanged:: 3.0.0
        Set after :attr:`duration`, :attr:`position` and the texture, not
        before.

    :attr:`loaded` is a :class:`~kivy.properties.BooleanProperty` and defaults
    to False.
    '''

    position = NumericProperty(-1)
    '''Position of the video between 0 and :attr:`duration`. The position
    defaults to -1 and is set to a real position when the video is loaded.

    Set it to move to a time in seconds::

        video.position = 12.5

    Like :meth:`seek`, this has no effect before the video is loaded, or on a
    live stream that has no duration.

    .. versionchanged:: 3.0.0
        Setting the position moves the video.

    :attr:`position` is a :class:`~kivy.properties.NumericProperty` and
    defaults to -1.
    '''

    duration = NumericProperty(-1)
    '''Duration of the video. The duration defaults to -1, and is set to a real
    duration when the video is loaded.

    :attr:`duration` is a :class:`~kivy.properties.NumericProperty` and
    defaults to -1.
    '''

    volume = NumericProperty(1.)
    '''Volume of the video, in the range 0-1. 1 means full volume, 0
    means mute.

    :attr:`volume` is a :class:`~kivy.properties.NumericProperty` and defaults
    to 1.
    '''

    options = DictProperty(rebind=False, allownone=True)
    '''Provider-specific options forwarded to the underlying core video
    at construction. Each video provider documents the keys it honors on
    its own class (the canonical reference for behavior and defaults);
    the per-provider summary below is a quick lookup for the keys most
    apps reach for.

    Unknown keys for the selected provider are logged as a warning and
    otherwise left untouched in this dict (so apps that stash extra
    metadata in ``options`` keep working across Kivy / provider
    upgrades).

    **Providers that consume options:**

    * AVFoundation (macOS / iOS) -- see
      :class:`~kivy.core.video.video_avfoundation.VideoAVFoundation` for
      full detail:

      - ``automatically_waits_to_minimize_stalling`` (``bool``,
        default ``True``) -- forwards to the ``AVPlayer`` property of
        the same name. The default matches AVPlayer's own and favors
        uninterrupted playback at the cost of start-up latency. Set to
        ``False`` for snappier start (playback begins as soon as the
        first decodable frame is available rather than buffering
        ahead).

    * GStreamer (Linux, Windows) -- see
      :class:`~kivy.core.video.video_gstplayer.VideoGstplayer`:

      - ``render`` (``'auto'``, ``'gl'``, ``'nv12'`` or ``'rgba'``,
        default ``'auto'``) -- how frames reach Kivy. ``'auto'`` draws
        GStreamer's own GL texture when Kivy's GL context allows sharing
        and otherwise uploads the two NV12 planes; ``'rgba'`` is for
        debugging.
      - ``force_sw_decoders`` (``bool``, default ``False``) -- never use
        a hardware decoder.

    Other providers (Media Foundation, Android, FFmpeg /
    ffpyplayer) currently expose no documented ``options`` keys: unknown kwargs in
    ``options`` are also unpacked as keyword arguments to the core video
    for back-compat with apps that put well-known kwargs (e.g.
    ``eos='loop'``) in this dict.

    Example::

        video = Video(
            source='clip.mp4',
            state='play',
            options={'automatically_waits_to_minimize_stalling': False},
        )

    .. versionadded:: 1.0.4

    .. versionchanged:: 3.0.0
        In addition to being unpacked as keyword arguments (as before),
        the full dict is also forwarded to the core video as a single
        ``options=`` kwarg, giving providers a clean, introspectable
        place to look for provider-specific keys. Documented keys for
        the AVFoundation provider added in 3.0.0; see above.

        Reclassified from :class:`~kivy.properties.ObjectProperty` to
        :class:`~kivy.properties.DictProperty` (with ``allownone=True``)
        so the property now validates that the assigned value is either
        a ``dict`` or ``None``, each instance gets its own dict (no
        shared mutable default), and top-level mutations
        (``video.options['k'] = v``) dispatch ``on_options`` instead of
        only full reassignment.

    :attr:`options` is a :class:`~kivy.properties.DictProperty` and
    defaults to ``{}``. ``None`` is accepted and normalized to ``{}``
    before forwarding to the core video.
    '''

    buffering = BooleanProperty(False)
    '''Whether playback is currently delayed/stalled while trying to
    satisfy ``state='play'``. Mirrors
    :attr:`kivy.core.video.VideoBase.buffering` -- ``True`` covers both
    the initial pre-playback wait and any mid-stream rebuffer; always
    ``False`` while paused or stopped. Providers that cannot detect
    stalls leave it ``False``.

    For a single-rule loading overlay::

        overlay.visible = not video.loaded or video.buffering

    .. versionadded:: 3.0.0

    :attr:`buffering` is a :class:`~kivy.properties.BooleanProperty` and
    defaults to ``False``.
    '''

    _video_load_event = None

    # The last position that came from the core video. _seek_to_position
    # compares with it to tell playback progress from a position set by the
    # app.
    _core_position = -1

    def __init__(self, **kwargs):
        self._video = None
        # A string is the action to take at the end of the stream, which is
        # for the core video. The eos property is a boolean: with 'loop' in
        # it, on_state would restart the video instead of resuming it.
        eos_action = None
        if isinstance(kwargs.get('eos'), str):
            eos_action = kwargs.pop('eos')
        super(Video, self).__init__(**kwargs)
        self.fbind('source', self._trigger_video_load)
        # Bound, so that a subclass with its own on_position can still seek.
        self.fbind('position', self._seek_to_position)

        if eos_action is not None:
            self.options = dict(self.options or {}, eos=eos_action)
        if self.source:
            self._trigger_video_load()

    def texture_update(self, *largs):
        if self.preview:
            self.set_texture_from_resource(self.preview)
        else:
            # The source is a video, not something Image can load.
            self._clear_core_image()

    def seek(self, percent, precise=True):
        '''Change the position to a percentage (strictly, a proportion)
           of duration.

        :Parameters:
            `percent`: float or int
                Position to seek as a proportion of the total duration,
                must be between 0-1.
            `precise`: bool, defaults to True
                Precise seeking is slower, but seeks to exact requested
                percent.

        .. warning::
            Calling seek() before the video is loaded has no effect.

        .. versionadded:: 1.2.0

        .. versionchanged:: 1.10.1
            The `precise` keyword argument has been added.
        '''
        if self._video is None:
            raise Exception('Video not loaded.')
        self._video.seek(percent, precise=precise)

    def _trigger_video_load(self, *largs):
        ev = self._video_load_event
        if ev is None:
            ev = self._video_load_event = Clock.schedule_once(
                self._do_video_load, -1)
        ev()

    def _do_video_load(self, *largs):
        if CoreVideo is None:
            return
        self.unload()
        if not self.source:
            self._video = None
            self.texture = None
        else:
            filename = self.source
            # Check if filename is not url
            if '://' not in filename:
                filename = resource_find(filename)
                if filename is None:
                    # No provider ever sees a missing local file, so
                    # report the failed load here, as providers do.
                    self._video = None
                    self.state = 'stop'
                    self.dispatch(
                        'on_error', 'file not found: {}'.format(self.source))
                    return
            # Forward both the dict (for providers that introspect
            # self._options) and the unpacked kwargs (back-compat with
            # apps that put well-known kwargs like 'eos' in options).
            # ``options`` accepts None as a legal value -- normalize it
            # to {} here so kivy.core.video only sees a dict.
            options = self.options if self.options is not None else {}
            core_kwargs = dict(options)
            self._video = CoreVideo(
                filename=filename,
                options=options,
                **core_kwargs)
            self._video.volume = self.volume
            self._video.bind(on_load=self._on_load,
                             on_frame=self._on_video_frame,
                             on_eos=self._on_eos,
                             on_buffering=self._on_buffering,
                             on_error=self._on_error)
            if self.state == 'play':
                self._video.play()
            self.duration = 1.
            self._set_core_position(0.)

    def on_state(self, instance, value):
        if not self._video:
            return
        if value == 'play':
            if self.eos:
                self._video.stop()
                self._video.position = 0.
            self.eos = False
            self._video.play()
        elif value == 'pause':
            self._video.pause()
        else:
            self._video.stop()
            self._video.position = 0

    def _set_core_position(self, position):
        self._core_position = position
        self.position = position

    def _seek_to_position(self, instance, value):
        if self._video and value != self._core_position:
            self._video.position = value

    def _on_video_frame(self, *largs):
        video = self._video
        if not video:
            return
        self.duration = video.duration
        self._set_core_position(video.position)
        self.texture = video.texture
        self.canvas.ask_update()

    def _on_eos(self, *largs):
        if not self._video or self._video.eos != 'loop':
            self.state = 'stop'
            self.eos = True

    def _on_load(self, *largs):
        video = self._video
        self._on_video_frame(largs)
        # A callback on duration, position or texture may have unloaded it.
        if video and self._video is video:
            self.loaded = True

    def _on_buffering(self, instance, value):
        self.buffering = bool(value)

    def _on_error(self, instance, error):
        self.state = 'stop'
        self.dispatch('on_error', error)

    def on_error(self, error):
        pass

    def on_volume(self, instance, value):
        if self._video:
            self._video.volume = value

    @classmethod
    def generate_thumbnail(cls, filename, time, size=None):
        '''Generate a thumbnail :class:`~kivy.graphics.texture.Texture`
        from the given video file at the given timestamp, without
        instantiating a :class:`Video` widget or starting playback.
        Delegates to the currently selected core video provider.

        :Parameters:
            `filename`: str
                Path or URI to the video. Resolved through
                :func:`~kivy.resources.resource_find` when it does not
                look like a URL.
            `time`: float
                Timestamp in seconds at which to grab the thumbnail.
            `size`: tuple of (int, int), optional
                Target ``(width, height)``. When ``None`` the source
                video's native frame size is used.

        :Returns:
            A :class:`~kivy.graphics.texture.Texture`, or ``None`` if no
            provider could generate the thumbnail.

        .. versionadded:: 3.0.0
        '''
        if CoreVideo is None:
            return None
        resolved = filename
        if resolved and '://' not in resolved:
            resolved = resource_find(resolved) or resolved
        # CoreVideo here is a provider class (subclass of VideoBase),
        # so its classmethod is the provider-specific implementation.
        try:
            return CoreVideo.generate_thumbnail(resolved, time, size=size)
        except Exception:
            # Fall back to the base implementation (returns None and logs)
            return VideoBase.generate_thumbnail(resolved, time, size=size)

    def unload(self):
        '''Unload the video. The playback will be stopped.

        .. versionadded:: 1.8.0
        '''
        if self._video:
            self._video.stop()
            self._video.unload()
            self._video = None
        self.loaded = False
        self.buffering = False


if __name__ == '__main__':
    from kivy.app import App
    import sys

    if len(sys.argv) != 2:
        print("usage: %s file" % sys.argv[0])
        sys.exit(1)

    class VideoApp(App):
        def build(self):
            self.v = Video(source=sys.argv[1], state='play')
            self.v.bind(state=self.replay)
            return self.v

        def replay(self, *args):
            if self.v.state == 'stop':
                self.v.state = 'play'

    VideoApp().run()
