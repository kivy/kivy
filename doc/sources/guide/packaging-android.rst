.. _packaging_android:

Create a package for Android
============================


You can create a package for android using the `python-for-android
<https://github.com/kivy/python-for-android>`_ project. This page explains how
to download and use it directly on your own machine (see
:ref:`Packaging your application into APK or AAB`) or
use the :ref:`buildozer` tool to automate the entire process. You can also see
:ref:`Packaging your application for Kivy Launcher` to run kivy
programs without compiling them.

For new users, we recommend using :ref:`Buildozer` as the easiest way
to make a full APK or AAB. You can also run your Kivy app without a
compilation step with the :ref:`Kivy Launcher <Packaging your
application for Kivy launcher>` app.

Kivy applications can be :ref:`released on an Android market
<release_on_the_market>` such as the Play store, with a few extra
steps to create a fully signed AAB (Android App Bundle).

The Kivy project includes tools for accessing Android APIs to
accomplish vibration, sensor access, texting etc. These, along with
information on debugging on the device, are documented at the
:doc:`main Android page </guide/android>`.

.. _Buildozer:

Buildozer
---------

Buildozer is a tool that automates the entire build process. It
downloads and sets up all the prerequisites for python-for-android,
including the android SDK and NDK, then builds an apk that can be
automatically pushed to the device.

Buildozer currently works only in Linux and macOS (You can still use
it on Windows via WSL), and can significantly simplify the apk build.

Please find the installation instructions `here <https://buildozer.readthedocs.io/en/latest/installation/>`__

Including the "Targeting Android" section.

Afterwards, navigate to your project directory and run::

    buildozer init

This creates a `buildozer.spec` file controlling your build
configuration. You should edit it appropriately with your app name
etc. You can set variables to control most or all of the parameters
passed to python-for-android.

Finally, plug in your android device and run::

    buildozer android debug deploy run

to build, push and automatically run the apk on your device.

Buildozer has many available options and tools to help you, the steps
above are just the simplest way to build and run your
APK. The full documentation is available `here
<https://buildozer.readthedocs.org/en/latest/>`_. You can also check
the Buildozer README at `<https://github.com/kivy/buildozer>`_.

.. _Packaging your application into APK:

Packaging with python-for-android
---------------------------------

You can also package directly with python-for-android, which can give
you more control but requires you to manually download parts of the
Android toolchain.

See the `python-for-android documentation
<https://python-for-android.readthedocs.io/en/latest/>`__
for full details.


.. _Packaging your application for Kivy Launcher:

Packaging your application for the Kivy Launcher
------------------------------------------------

The Kivy launcher is an Android application that runs any Kivy examples
stored on your SD Card.
To install the Kivy launcher, you must:

#. Go on Google Play Store and search for `Kivy Launcher` from `kivy org`
#. Click on Install
#. Select your phone... And you're done!

If you don't have access to the Google Play Store on your phone/tablet,
you can download and install the APK manually from
https://github.com/kivy/kivy-launcher/releases

Once the Kivy launcher is installed, you can put your Kivy
applications in the Kivy directory in your external storage directory
(often available at :code:`/sdcard` even in devices where this memory
is internal), e.g. ::

    /sdcard/kivy/<yourapplication>

:code:`<yourapplication>` should be a directory containing::

    # Your main application file:
    main.py
    # Some info Kivy requires about your app on android:
    android.txt

The file `android.txt` must contain::

    title=<Application Title>
    author=<Your Name>
    orientation=<portrait|landscape>

These options are just a very basic configuration. If you create your
own APK using the tools above, you can choose many other settings.

Installation of Examples
~~~~~~~~~~~~~~~~~~~~~~~~

Kivy comes with many examples, and these can be a great place to start
trying the Kivy launcher. You can run them as below::

#. Download the `Kivy demos for Android <https://storage.googleapis.com/google-code-archive-downloads/v2/code.google.com/kivy/kivydemo-for-android.zip>`_
#. Unzip the contents and go to the folder `kivydemo-for-android`
#. Copy all the subfolders here to

    /sdcard/kivy

#. Run the launcher and select one of the Pictures, Showcase, Touchtracer, Cymunk or other demos...


.. _packaging_android_video:

Playing video
-------------

Kivy's video provider on Android,
:class:`~kivy.core.video.video_android.VideoAndroid`, plays video through
androidx.media3 ExoPlayer. ExoPlayer is a library, not part of Android, so the
app has to add it to its build as a Maven dependency. Without it, every
:class:`~kivy.uix.video.Video` fires ``on_error`` with a message that names the
missing dependency.

Media3 1.11 requires compiling against Android API 36.

With Buildozer, in ``buildozer.spec``:

.. code-block:: ini

    android.api = 36
    android.gradle_dependencies = androidx.media3:media3-exoplayer:1.11.1

Buildozer compiles against the API level the app targets, so this also makes
the app target API 36.

With kivyforge, in ``pyproject.toml``:

.. code-block:: toml

    [tool.kivy.android]
    compile_sdk = 36

    [tool.kivy.android.gradle]
    dependencies = ["androidx.media3:media3-exoplayer:1.11.1"]

Depending on what the app plays, it may need more:

- **HLS, DASH or RTSP streams** (``.m3u8``, ``.mpd``, ``rtsp://``): add
  ``androidx.media3:media3-exoplayer-hls``,
  ``androidx.media3:media3-exoplayer-dash`` or
  ``androidx.media3:media3-exoplayer-rtsp``, at the same version. ExoPlayer
  picks them up by the stream's file extension or URL scheme. ``rtspt://``
  (RTSP over TCP) uses the RTSP module too. See "Network streams" in
  :mod:`kivy.uix.video` for what each provider plays.
- **Network sources** (``http://``, ``https://``): declare the ``INTERNET``
  permission.
- **Unencrypted HTTP** (``http://``, not ``https://``): Android blocks
  cleartext traffic by default, so the stream fails with ``on_error``. Set
  ``android:usesCleartextTraffic="true"`` on the ``<application>`` element.
  With kivyforge, in ``pyproject.toml``:

  .. code-block:: toml

      [tool.kivy.android.manifest.application]
      "android:usesCleartextTraffic" = true

  RTSP isn't HTTP, so it doesn't need this.
- **Release builds with R8** (code shrinking): Python reaches ExoPlayer through
  pyjnius, which R8 can't see, so R8 would remove the classes the provider
  needs. Debug builds still play, but in the release build every video fires
  ``on_error`` with the missing-dependency message. Leave R8 off, or keep
  Media3 with this rule::

      -keep class androidx.media3.** { *; }

  With kivyforge (after 0.1.2), turn R8 on and add the rule in
  ``pyproject.toml``:

  .. code-block:: toml

      [tool.kivy.android.build_settings]
      minify = true

      [tool.kivy.android.proguard]
      keep = ["-keep class androidx.media3.** { *; }"]


.. _packaging_android_audio:

Playing audio
-------------

Kivy's ``android`` audio provider,
:class:`~kivy.core.audio_output.audio_android.SoundAndroidPlayer`, plays local
files and ``content://`` URIs through Android's ``MediaPlayer``, with no extra
dependency.

It plays ``http://`` and ``https://`` sources through androidx.media3
ExoPlayer, which the app adds the same way as for video: the
``androidx.media3:media3-exoplayer`` dependency, Android API 36, the
``INTERNET`` permission, ``android:usesCleartextTraffic`` for unencrypted
HTTP, and the keep rule for release builds with R8 (see
:ref:`packaging_android_video`). HLS (``.m3u8``) and DASH (``.mpd``) streams
also need ``androidx.media3:media3-exoplayer-hls`` or
``androidx.media3:media3-exoplayer-dash``. ``rtsp://`` isn't played as audio.

Without Media3, :meth:`~kivy.core.audio_output.SoundLoader.load` returns
``None`` for an ``http://`` or ``https://`` URL and logs that no provider opens
it; the ``android`` provider logs once which dependency to add. Kivy 2 played
MP3 URLs through ``MediaPlayer``; an app that streams audio needs Media3 in
Kivy 3.


.. _release_on_the_market:

Release on the market
---------------------

If you have built your own APK with Buildozer or with
python-for-android, you can create a release version that may be
released on the Play store or other Android markets.

To do this, you must run Buildozer with the :code:`release` parameter
(e.g. :code:`buildozer android release`), or if using
python-for-android use the :code:`--release` option to build.py. This
creates a release AAB in the :code:`bin` directory, which you must
properly sign and zipalign.
The procedure for doing this is described in the Android documentation
at https://developer.android.com/studio/publish/app-signing.html#signing-manually -
all the necessary tools come with the Android SDK.


.. _targetting_android:

Targeting Android
------------------

Kivy is designed to operate identically across platforms and as a result, makes
some clear design decisions. It includes its own set of widgets and by default,
builds an APK or AAB with all the required core dependencies and libraries.

It is possible to target specific Android features, both directly and
in a (somewhat) cross-platform way. See the `Using Android APIs` section
of the :doc:`Kivy on Android documentation </guide/android>` for more details.
