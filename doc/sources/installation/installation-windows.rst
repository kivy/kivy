.. _installation_windows:

Installation on Windows
=======================

To install Kivy on Windows via ``pip``, please follow the main :ref:`installation guide<installation-canonical>`.

Installation components
-----------------------

Following, are additional information linked to from some of the steps in the
main :ref:`installation guide<installation-canonical>`, specific to Windows.

.. _install-python-win:

Installing Python
^^^^^^^^^^^^^^^^^

To install Python on Windows, download it from the main
`Python website <https://www.python.org/downloads/windows/>`_ and follow the
installation steps. You can read about the individual installation options in the
`Python guide <https://docs.python.org/3/using/windows.html#the-full-installer>`_.

If you installed the
`Python launcher <https://docs.python.org/3/using/windows.html#launcher>`_,
you will be more easily able to install multiple Python versions side by side
and select, which to run, at each invocation.

.. _install-source-win:

Source installation Dependencies
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

To install Kivy from source, please follow the :ref:`installation guide<kivy-wheel-install>` until you reach the
:ref:`Kivy install step<kivy-source-install>` and then install the compiler below before continuing.

To install kivy from source, you need a compiler. On Windows, the *Visual Studio Build Tools* are
required, and they are available for free. You can either:

* Download and install the complete *Visual Studio IDE*, which contains the build tools.
  This is the easiest approach and the IDE can be downloaded from `here <https://www.visualstudio.com/downloads/>`_.
* The IDE is very big, so you can also download just the smaller build tools, which are used from the command line.
  The current download (2019) can be found on `this page <https://visualstudio.microsoft.com/downloads/?q=build+tools>`_
  under "Tools for Visual Studio 2019". More info about this topic can be found
  `in the Kivy wiki <https://github.com/kivy/kivy/wiki/Using-Visual-C---Build-Tools-instead-of-Visual-Studio-on-Windows>`_.

In addition to the compiler, Kivy's native dependencies (SDL3 and its satellite libraries,
ANGLE, ThorVG and Skia) are built with ``tools/build_windows_dependencies.sh``, which needs:

* `Git for Windows <https://gitforwindows.org>`_, for Git Bash to run the script in.
* CMake, which comes with Visual Studio's *Desktop development with C++* workload.
* **meson** and **ninja**, both available on PyPI::

    python -m pip install meson ninja

Skia needs Visual Studio 2022 17.10 or newer. With an older version, the script skips it, and
Kivy is built without ``kivy.lib.skia``.

See :ref:`kivy-source-install-windows-deps` for how to run it.

Now that the compiler and build tools are installed, continue to :ref:`install Kivy<kivy-source-install>`.

.. _install-gstreamer-win:

Video with GStreamer (optional)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Windows plays video through Media Foundation by default; nothing needs to be
installed. GStreamer is an alternative, for formats or streams Media Foundation
doesn't handle, selected with ``KIVY_VIDEO=gstplayer``. Install it with::

    python -m pip install "kivy[gstreamer]"

which installs GStreamer's official wheels at one pinned version. HLS streams
packaged as MPEG-TS (most of them) and MPEG-1 or MPEG-2 program streams
(``.mpg`` files) also need upstream's restricted plugins::

    python -m pip install "kivy[gstreamer-restricted]"

Alternatively, install GStreamer with its official installer (1.24 or newer):
Kivy finds it through the installer's ``GSTREAMER_1_0_ROOT_*`` variable, or
``KIVY_GSTREAMER_ROOT`` points at any GStreamer build. The first video played
after installing makes GStreamer scan its plugins, which can take several
seconds; it happens in the background and only once.

.. note::

    Avoid GStreamer 1.28.7 (wheels or installer): it can abort the process
    when an HLS or DASH stream stops, and always does after an HLS stream
    fails for want of the MPEG-TS demuxer (``gstreamer-restricted`` not
    installed). Kivy's extras install 1.28.10, which has the fix, and Kivy
    logs a warning when it loads 1.28.7.

Making Python available anywhere
--------------------------------

There are two methods for launching Python when double clicking on your ``*.py`` files.

Double-click method
^^^^^^^^^^^^^^^^^^^

If you only have one Python installed, and if you installed it using the default options, then ``*.py`` files are already
associated with your Python. You can run them by double clicking them in the file manager, or by just executing their name in a console window (without having to prepend ``python``).

Alternatively, if they are not assigned, you can do it the following way:

#. Right click on the Python file (.py file extension) in the file manager.
#. From the context menu that appears, select *Open With*
#. Browse your hard disk drive and find the ``python.exe`` file that you want
   to use (e.g. in the virtual environment). Select it.
#. Select "Always open the file with..." if you don't want to repeat this
   procedure every time you double click a .py file.
#. You are done. Open the file.

Send-to method
^^^^^^^^^^^^^^

You can launch a .py file with Python using the *Send to* menu:

#. Browse to the ``python.exe`` you want to use. Right click on it and
   copy it.
#. Open Windows Explorer (the file explorer in Windows 8), and to go the address
   'shell:sendto'. You should get the special Windows directory `SendTo`.
#. Paste the previously copied ``python.exe`` file **as a shortcut**.
#. Rename it to python <python-version>. E.g. ``python311``.

You can now execute your application by right clicking on the `.py` file ->
"Send To" -> "python <python-version>".
