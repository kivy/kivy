#
# Kivy - Cross-platform UI framework
# https://kivy.org/
#

import logging
import os
import shutil
import sys
import sysconfig
import tempfile
import textwrap
from collections import OrderedDict
from copy import deepcopy
from os import environ, makedirs, walk
from os.path import basename, dirname, exists, isdir, join, relpath
from pathlib import Path
from time import sleep

import Cython
from packaging import version
from setuptools import Distribution, Extension, find_packages, setup
from setuptools.command.build_ext import build_ext

# sys.argv belongs to setuptools here, so stop Kivy from parsing it on import.
os.environ['KIVY_NO_ARGS'] = '1'

from kivy.tools.packaging.cython_cfg import (  # noqa: E402
    get_cython_msg, get_cython_versions)
from kivy.tools.packaging.factory import FactoryBuild  # noqa: E402
from kivy.tools.packaging.skia_cfg import (  # noqa: E402
    SOURCES as SKIA_SOURCES, find_skia, get_skia_flags)
from kivy.utils import pi_version  # noqa: E402


if sys.version_info[0] == 2:
    logging.critical(
        'Unsupported Python version detected!: Kivy 2.0.0 and higher does not '
        'support Python 2. Please upgrade to Python 3, or downgrade Kivy to '
        '1.11.1 - the last Kivy release that still supports Python 2.')


def ver_equal(self, other):
    return self.version == other


def getoutput(cmd, env=None):
    import subprocess
    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, env=env)
    p.wait()
    if p.returncode:  # if not returncode == 0
        print('WARNING: A problem occurred while running {0} (code {1})\n'
              .format(cmd, p.returncode))
        stderr_content = p.stderr.read()
        if stderr_content:
            print('{0}\n'.format(stderr_content))
        return ""
    return p.stdout.read()


def pkgconfig(*packages, **kw):
    flag_map = {'-I': 'include_dirs', '-L': 'library_dirs', '-l': 'libraries'}
    lenviron = None

    if platform == 'win32':
        pconfig = join(sys.prefix, 'libs', 'pkgconfig')
        if isdir(pconfig):
            lenviron = environ.copy()
            lenviron['PKG_CONFIG_PATH'] = '{};{}'.format(
                environ.get('PKG_CONFIG_PATH', ''), pconfig)

    if KIVY_DEPS_ROOT and platform != 'win32':
        lenviron = environ.copy()
        lenviron["PKG_CONFIG_PATH"] = "{}:{}:{}".format(
            environ.get("PKG_CONFIG_PATH", ""),
            join(
                KIVY_DEPS_ROOT, "dist", "lib", "pkgconfig"
            ),
            join(
                KIVY_DEPS_ROOT, "dist", "lib64", "pkgconfig"
            ),
        )

    cmd = 'pkg-config --libs --cflags {}'.format(' '.join(packages))
    results = getoutput(cmd, lenviron).split()
    for token in results:
        ext = token[:2].decode('utf-8')
        flag = flag_map.get(ext)
        if not flag:
            continue
        kw.setdefault(flag, []).append(token[2:].decode('utf-8'))
    return kw


def check_c_source_compiles(code, include_dirs=None):
    """Check if C code compiles.
    This function can be used to check if a specific feature is available on
    the current platform, and therefore enable or disable some modules.
    """

    def get_compiler():
        """Get the compiler instance used by setuptools.
        This is a bit hacky, but seems the only way to get the compiler
        instance used by setuptools, without using private APIs or the
        deprecated distutils module.
        (See: https://github.com/pypa/setuptools/issues/2806)
        """
        fake_dist_build_ext = Distribution().get_command_obj("build_ext")
        fake_dist_build_ext.finalize_options()
        # register an extension to ensure a compiler is created
        fake_dist_build_ext.extensions = [Extension("ignored", ["ignored.c"])]
        # disable building fake extensions
        fake_dist_build_ext.build_extensions = lambda: None
        # run to populate self.compiler
        fake_dist_build_ext.run()
        return fake_dist_build_ext.compiler

    # Create a temporary file which contains the code
    with tempfile.TemporaryDirectory() as tmpdir:
        temp_file = os.path.join(tmpdir, "test.c")
        build_dir = os.path.join(tmpdir, "build")
        with open(temp_file, "w", encoding="utf-8") as tf:
            tf.write(code)
        try:
            get_compiler().compile(
                [temp_file],
                extra_postargs=[],
                include_dirs=include_dirs,
                output_dir=build_dir,
            )
        except Exception as ex:
            print(ex)
            return False
    return True


# -----------------------------------------------------------------------------

# Determine on which platform we are

platform = sys.platform

# proprietary broadcom video core drivers
if exists('/opt/vc/include/bcm_host.h'):
    used_pi_version = pi_version
    # Force detected Raspberry Pi version for cross-builds, if needed
    if 'KIVY_RPI_VERSION' in environ:
        used_pi_version = int(environ['KIVY_RPI_VERSION'])
    # The proprietary broadcom video core drivers are not available on the
    # Raspberry Pi 4
    if (used_pi_version or 4) < 4:
        platform = 'rpi'
# use mesa video core drivers
if environ.get('VIDEOCOREMESA', None) == '1':
    platform = 'vc'
mali_paths = (
    '/usr/lib/arm-linux-gnueabihf/libMali.so',
    '/usr/lib/arm-linux-gnueabihf/mali-egl/libmali.so',
    '/usr/local/mali-egl/libmali.so')
if any((exists(path) for path in mali_paths)):
    platform = 'mali'

# Needed when cross-compiling
if environ.get('KIVY_CROSS_PLATFORM'):
    platform = environ.get('KIVY_CROSS_PLATFORM')

# If the user has specified a KIVY_DEPS_ROOT, use that as the root for
# (ATM only SDL) dependencies. Otherwise, use the default locations.
KIVY_DEPS_ROOT = os.environ.get('KIVY_DEPS_ROOT', None)

# Windows builds take SDL3, ANGLE and ThorVG from KIVY_DEPS_ROOT, as the
# wheels on PyPI do. KivyBuildExt stops with this message before compiling
# anything without it (an sdist doesn't need it).
WINDOWS_NO_DEPS_MSG = (
    'Building Kivy on Windows needs its native dependencies (SDL3, '
    'ANGLE, ThorVG) in a folder named by KIVY_DEPS_ROOT.' + os.linesep +
    'Build them with tools/build_windows_dependencies.sh from Kivy\'s git '
    'repository (in Git Bash, in an MSVC developer environment), then set '
    'KIVY_DEPS_ROOT to the kivy-dependencies folder it creates.' +
    os.linesep +
    'Kivy wheels on PyPI already include them: "pip install kivy" '
    'uses a wheel when one exists for your Python.')

# The same, for a KIVY_DEPS_ROOT that lacks files the build needs.
WINDOWS_INCOMPLETE_DEPS_MSG = (
    'KIVY_DEPS_ROOT is set to {root}, but these files are missing there:' +
    os.linesep + '{missing}' + os.linesep +
    'Check the path. If it is right, the dependencies build did not finish: '
    'run tools/build_windows_dependencies.sh again and look for its first '
    'error.')

# if KIVY_DEPS_ROOT is None and platform is linux or darwin show a warning
# message, because using a system provided SDL3 is not recommended.
# (will be shown only in verbose mode)
if KIVY_DEPS_ROOT is None and platform in ('linux', 'darwin'):
    print("###############################################")
    print("WARNING: KIVY_DEPS_ROOT is not set, using system provided SDL")
    print("which is not recommended as it may be incompatible with Kivy.")
    print("Please build dependencies from source via the provided script")
    print("and set KIVY_DEPS_ROOT to the root of the dependencies directory.")
    print("###############################################")

plat_options = OrderedDict()

if platform == 'ios':

    from platform import ios_ver
    ios_info = ios_ver()
    plat_arch = (
        "ios-arm64_x86_64-simulator" if ios_info.is_simulator else "ios-arm64"
    )

    ios_data = OrderedDict()

    sdl3_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'SDL3.xcframework')
    sdl3_image_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'SDL3_image.xcframework')
    sdl3_mixer_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'SDL3_mixer.xcframework')
    sdl3_ttf_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'SDL3_ttf.xcframework')

    sdl3_fw = join(sdl3_xc, plat_arch, 'SDL3.framework')
    sdl3_image_fw = join(sdl3_image_xc, plat_arch, 'SDL3_image.framework')
    sdl3_mixer_fw = join(sdl3_mixer_xc, plat_arch, 'SDL3_mixer.framework')
    sdl3_ttf_fw = join(sdl3_ttf_xc, plat_arch, 'SDL3_ttf.framework')

    sdl3_headers = join(sdl3_fw, 'Headers')
    sdl3_image_headers = join(sdl3_image_fw, 'Headers')
    sdl3_mixer_headers = join(sdl3_mixer_fw, 'Headers')
    sdl3_ttf_headers = join(sdl3_ttf_fw, 'Headers')

    egl_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'libEGL.xcframework')
    gles_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'libGLESv2.xcframework')

    egl_fw = join(egl_xc, plat_arch, 'libEGL.framework')
    gles_fw = join(gles_xc, plat_arch, 'libGLESv2.framework')

    egl_headers = join(KIVY_DEPS_ROOT, 'dist', 'include')

    ios_data['frameworks'] = {
        'SDL3': {
            'path': sdl3_fw,
            'headers': sdl3_headers,
            'xc': sdl3_xc,
        },
        'SDL3_image': {
            'path': sdl3_image_fw,
            'headers': sdl3_image_headers,
            'xc': sdl3_image_xc,
        },
        'SDL3_mixer': {
            'path': sdl3_mixer_fw,
            'headers': sdl3_mixer_headers,
            'xc': sdl3_mixer_xc,
        },
        'SDL3_ttf': {
            'path': sdl3_ttf_fw,
            'headers': sdl3_ttf_headers,
            'xc': sdl3_ttf_xc,
        },
        'EGL': {
            'path': egl_fw,
            'headers': egl_headers,
            'xc': egl_xc,
        },
        'GLESv2': {
            'path': gles_fw,
            'headers': "",
            'xc': gles_xc,
        }
    }

    thorvg_xc = join(
        KIVY_DEPS_ROOT, 'dist', 'Frameworks', 'KivyThorVG.xcframework')
    thorvg_fw = join(thorvg_xc, plat_arch, 'KivyThorVG.framework')
    thorvg_headers = join(thorvg_fw, 'Headers')
    ios_data['frameworks']['KivyThorVG'] = {
        'path': thorvg_fw,
        'headers': thorvg_headers,
        'xc': thorvg_xc,
    }

    ios_data['platform_arch'] = plat_arch

    plat_options['ios'] = ios_data

if platform == 'android':
    android_data = OrderedDict()
    root = os.getcwd()

    # Android uses .so files instead of frameworks
    # Assuming SDL3 libraries are in dist/libs/{ABI}/ structure
    android_abis = ['arm64-v8a', 'x86_64']

    android_data['libraries'] = {}

    for abi in android_abis:
        lib_path = join(root, 'dist', 'libs', abi)

        android_data['libraries'][abi] = {
            'SDL3': {
                'path': join(lib_path, 'libSDL3.so'),
                'headers': join(root, 'dist', 'include', 'SDL3'),
            },
            'SDL3_image': {
                'path': join(lib_path, 'libSDL3_image.so'),
                'headers': join(root, 'dist', 'include', 'SDL3_image'),
            },
            'SDL3_mixer': {
                'path': join(lib_path, 'libSDL3_mixer.so'),
                'headers': join(root, 'dist', 'include', 'SDL3_mixer'),
            },
            'SDL3_ttf': {
                'path': join(lib_path, 'libSDL3_ttf.so'),
                'headers': join(root, 'dist', 'include', 'SDL3_ttf'),
            },
            # Built by tools/build_thorvg.sh (THORVG_ANDROID=<abi>), not a
            # python-for-android recipe - a static archive, unlike the .so
            # siblings above, since Kivy's Android wheel pipeline has no
            # wheel-repair step to bundle a separate libthorvg.so (see
            # [tool.cibuildwheel.android] in pyproject.toml).
            'ThorVG': {
                'path': join(lib_path, 'libthorvg.a'),
                'headers': join(root, 'dist', 'include', 'thorvg-1'),
            },
        }

    android_data['abis'] = android_abis

    plat_options['android'] = android_data

# -----------------------------------------------------------------------------
# Detect options
#
c_options = OrderedDict()
c_options['use_rpi_vidcore_lite'] = platform == 'rpi'
c_options['use_egl'] = False
c_options['use_opengl_es2'] = None
c_options['use_opengl_mock'] = environ.get('READTHEDOCS', None) == 'True'
c_options['use_sdl3'] = None
c_options['use_pangoft2'] = None
c_options['use_ios'] = False
c_options['use_android'] = False
c_options['use_mesagl'] = False
c_options['use_x11'] = False
c_options['use_wayland'] = None
c_options['use_gstreamer'] = None
c_options['use_thorvg'] = None
c_options['use_skia'] = None
c_options['use_avfoundation'] = platform in {'darwin', 'ios'}
c_options['use_mediafoundation'] = platform == 'win32'
c_options['use_osx_frameworks'] = platform == 'darwin'
c_options['use_angle_gl_backend'] = platform in {'darwin', 'ios'}
c_options['debug_gl'] = False

# now check if environ is changing the default values
for key in list(c_options.keys()):
    ukey = key.upper()
    if ukey in environ:
        value = bool(int(environ[ukey]))
        print('Environ change {0} -> {1}'.format(key, value))
        c_options[key] = value

# What was asked for. The detection below turns off what it doesn't find.
requested_options = dict(c_options)

use_embed_signature = environ.get('USE_EMBEDSIGNATURE', '0') == '1'
use_embed_signature = use_embed_signature or bool(
    platform not in ('ios', 'android'))


# -----------------------------------------------------------------------------
# Setup classes

# the build path where kivy is being compiled
src_path = build_path = dirname(__file__)
print("Current directory is: {}".format(os.getcwd()))
print("Source and initial build directory is: {}".format(src_path))

# __version__ is imported by exec, but help linter not complain
__version__ = None
with open(join(src_path, 'kivy', '_version.py'), encoding="utf-8") as f:
    exec(f.read())


class KivyBuildExt(build_ext, object):

    def finalize_options(self):
        super().finalize_options()

        # Build the extensions in parallel if the options has not been set
        if hasattr(self, 'parallel') and self.parallel is None:
            # Use a maximum of 4 cores. If cpu_count returns None, then
            # parallel build will be disabled
            self.parallel = min(4, os.cpu_count() or 0)
            if self.parallel:
                print('Building extensions in parallel using {} cores'.format(
                    self.parallel))

        global build_path
        if (self.build_lib is not None and exists(self.build_lib) and
                not self.inplace):
            build_path = self.build_lib
            print("Updated build directory to: {}".format(build_path))

    def build_extensions(self):
        # build files
        config_h_fn = ('include', 'config.h')
        config_pxi_fn = ('include', 'config.pxi')
        config_py_fn = ('setupconfig.py', )

        # generate headers
        config_h = '// Autogenerated file for Kivy C configuration\n'
        config_pxi = '# Autogenerated file for Kivy Cython configuration\n'
        config_py = '# Autogenerated file for Kivy configuration\n'
        config_py += 'CYTHON_MIN = {0}\nCYTHON_MAX = {1}\n'.format(
            repr(MIN_CYTHON_STRING), repr(MAX_CYTHON_STRING))
        config_py += 'CYTHON_BAD = {0}\n'.format(repr(', '.join(map(
            str, CYTHON_UNSUPPORTED))))

        # generate content
        print('Build configuration is:')
        for opt, value in c_options.items():
            value = int(bool(value))
            print(' * {0} = {1}'.format(opt, value))
            opt = opt.upper()
            config_h += '#define __{0} {1}\n'.format(opt, value)
            config_pxi += 'DEF {0} = {1}\n'.format(opt, value)
            config_py += '{0} = {1}\n'.format(opt, value)
        debug = bool(self.debug)
        print(' * debug = {0}'.format(debug))

        config_pxi += 'DEF DEBUG = {0}\n'.format(debug)
        config_py += 'DEBUG = {0}\n'.format(debug)
        config_pxi += 'DEF PLATFORM = "{0}"\n'.format(platform)
        config_py += 'PLATFORM = "{0}"\n'.format(platform)
        # Windows: where the extensions' DLLs (SDL3 and friends) are, for a
        # build that isn't repaired into a wheel with them (in place,
        # editable, or pip installing the sdist). kivy/__init__.py adds it
        # to the DLL search path, like the rpath on Linux and macOS.
        windows_deps_bin = ''
        if platform == 'win32' and KIVY_DEPS_ROOT:
            windows_deps_bin = os.path.abspath(
                join(KIVY_DEPS_ROOT, 'dist', 'bin'))
        config_py += 'WINDOWS_DEPS_BIN = {0!r}\n'.format(windows_deps_bin)
        for fn, content in (
                (config_h_fn, config_h), (config_pxi_fn, config_pxi),
                (config_py_fn, config_py)):
            build_fn = expand(build_path, *fn)
            if self.update_if_changed(build_fn, content):
                print('Updated {}'.format(build_fn))
            src_fn = expand(src_path, *fn)
            if src_fn != build_fn and self.update_if_changed(src_fn, content):
                print('Updated {}'.format(src_fn))

        c = self.compiler.compiler_type
        print('Detected compiler is {}'.format(c))
        if c != 'msvc':
            for e in self.extensions:
                e.extra_link_args += ['-lm']

        super().build_extensions()

        self.copy_skia_data(
            dirname(self.get_ext_fullpath('kivy.lib.skia._skia')))

    def copy_extensions_to_source(self):
        # Called for in-place and editable builds
        super().copy_extensions_to_source()
        self.copy_skia_data(expand(src_path, 'lib', 'skia'))

    def copy_skia_data(self, folder):
        # On Windows, Skia looks for its ICU data next to the extension.
        if c_options['use_skia'] and platform == 'win32':
            shutil.copy(join(skia_dir, 'lib', 'icudtl.dat'), folder)

    def run(self):
        # Here, not in finalize_options: egg_info (and so an sdist)
        # finalizes build_ext too, without compiling anything.
        if (platform == 'win32' and not KIVY_DEPS_ROOT
                and not environ.get('READTHEDOCS')):
            raise SystemExit(WINDOWS_NO_DEPS_MSG)
        missing = find_missing_windows_deps()
        if missing:
            raise SystemExit(WINDOWS_INCOMPLETE_DEPS_MSG.format(
                root=os.path.abspath(KIVY_DEPS_ROOT),
                missing=os.linesep.join('  ' + name for name in missing)))
        super().run()
        self.copy_windows_binary_deps()

    def copy_windows_binary_deps(self):
        # Windows: ANGLE and the native dependencies' licenses ship in
        # the wheel in a fixed folder, kivy/binary_deps
        # (kivy.kivy_binary_deps_dir).
        # Nothing links against ANGLE: the sdl3 window loads it by absolute
        # path for angle_sdl3. The DLLs that the extensions do link against
        # (SDL3 and friends) are added by delvewheel when the wheel is
        # repaired. Both are copied here, not listed as package data, so an
        # sdist never carries them.
        if platform != 'win32' or not KIVY_DEPS_ROOT:
            return
        if self.inplace or getattr(self, 'editable_mode', False):
            root = src_path
        else:
            root = self.build_lib
        dst_root = join(root, 'kivy', 'binary_deps')

        angle_src = join(KIVY_DEPS_ROOT, 'dist', 'angle')
        if isdir(angle_src):
            angle_dst = join(dst_root, 'angle')
            if not isdir(angle_dst):
                makedirs(angle_dst)
            for name in ('libEGL.dll', 'libGLESv2.dll', 'LICENSE'):
                if exists(join(angle_src, name)):
                    shutil.copy(join(angle_src, name), join(angle_dst, name))
            print('Copied ANGLE from {} to {}'.format(angle_src, angle_dst))

        licenses_src = join(KIVY_DEPS_ROOT, 'dist', 'licenses')
        if isdir(licenses_src):
            licenses_dst = join(dst_root, 'licenses')
            shutil.copytree(licenses_src, licenses_dst, dirs_exist_ok=True)
            print('Copied licenses from {} to {}'.format(
                licenses_src, licenses_dst))

    def update_if_changed(self, fn, content):
        need_update = True
        if exists(fn):
            with open(fn) as fd:
                need_update = fd.read() != content
        if need_update:
            directory_name = dirname(fn)
            if not exists(directory_name):
                makedirs(directory_name)
            with open(fn, 'w') as fd:
                fd.write(content)
        return need_update


# -----------------------------------------------------------------------------
print("Python path is:\n{}\n".format('\n'.join(sys.path)))
# extract version (simulate doc generation, kivy will be not imported)
environ['KIVY_DOC_INCLUDE'] = '1'

# Cython check
# on python-for-android and kivy-ios, cython usage is external
CYTHON_REQUIRES_STRING, MIN_CYTHON_STRING, MAX_CYTHON_STRING, \
    CYTHON_UNSUPPORTED = get_cython_versions()
cython_min_msg, cython_max_msg, cython_unsupported_msg = get_cython_msg()


print('\nFound Cython at', Cython.__file__)

cy_version_str = Cython.__version__
cy_ver = version.parse(cy_version_str)
print('Detected supported Cython version {}'.format(cy_version_str))

if cy_ver < version.Version(MIN_CYTHON_STRING):
    print(cython_min_msg)
elif cy_ver in CYTHON_UNSUPPORTED:
    print(cython_unsupported_msg)
elif cy_ver > version.Version(MAX_CYTHON_STRING):
    print(cython_max_msg)
sleep(1)

# extra build commands go in the cmdclass dict {'command-name': CommandClass}
# see tools.packaging.{platform}.build.py for custom build commands for
# portable packages. Also e.g. we use build_ext command from cython if its
# installed for c extensions.
cmdclass = {
    'build_factory': FactoryBuild,
    'build_ext': KivyBuildExt}

try:
    # add build rules for portable packages to cmdclass
    if platform == 'win32':
        from kivy.tools.packaging.win32.build import WindowsPortableBuild
        cmdclass['build_portable'] = WindowsPortableBuild
    elif platform == 'darwin':
        from kivy.tools.packaging.osx.build import OSXPortableBuild
        cmdclass['build_portable'] = OSXPortableBuild
except ImportError:
    print('User distribution detected, avoid portable command.')

# Detect which opengl version headers to use
if platform in ('android', 'darwin', 'ios', 'rpi', 'mali', 'vc'):
    c_options['use_opengl_es2'] = True
elif c_options['use_opengl_es2'] is None:
    c_options['use_opengl_es2'] = \
        environ.get('KIVY_GRAPHICS', '').lower() == 'gles'

print('Using this graphics system: {}'.format(
    ['OpenGL', 'OpenGL ES 2'][int(c_options['use_opengl_es2'] or False)]))

# check if we are in a kivy-ios build
if platform == 'ios':
    print('IOS environment detect, use it.')
    c_options['use_ios'] = True
    c_options['use_sdl3'] = True
elif (not c_options['use_ios'] and 'USE_IOS' not in environ and
      environ.get('IPHONEOS_DEPLOYMENT_TARGET')):
    # kivy-ios cross-builds keep sys.platform == 'darwin'. The toolchain
    # always exports IPHONEOS_DEPLOYMENT_TARGET; turn on USE_IOS so Cython
    # keeps iOS window/chrome paths (fullscreen/status bar). USE_IOS=0/1
    # in the environment still wins via the loop above.
    print('IPHONEOS_DEPLOYMENT_TARGET set, enabling USE_IOS.')
    c_options['use_ios'] = True
elif platform == 'android':
    print('Android environment detect, use it.')
    c_options['use_android'] = True
    c_options['use_sdl3'] = True

# If KIVY_SDL3_PATH is explicitly provided by the caller (e.g. a kivy-ios
# cross-build running on a macOS host), treat it as an unconditional request
# to use SDL3 via that path rather than system frameworks.
# Regression: https://github.com/kivy/kivy/issues/9316
if c_options['use_sdl3'] is None and environ.get('KIVY_SDL3_PATH'):
    print('KIVY_SDL3_PATH set, enabling SDL3 and bypassing framework probe.')
    c_options['use_sdl3'] = True
    c_options['use_osx_frameworks'] = False

# GStreamer is opened at run time (kivy/lib/gstplayer/_gst_loader.h), so
# nothing from it is needed at build time. The module is built on Linux
# (including the Raspberry Pi platforms) and Windows; macOS, iOS and Android
# use their own media frameworks. USE_GSTREAMER=0 opts out.
if c_options['use_gstreamer'] is None:
    c_options['use_gstreamer'] = (
        platform == 'win32' or platform.startswith('linux') or
        platform in ('rpi', 'vc', 'mali'))
gst_flags = {}
if c_options['use_gstreamer'] and platform != 'win32':
    gst_flags = {'libraries': ['dl']}

# detect SDL3, only on desktop and iOS, or android if explicitly enabled
# works if we forced the options or in autodetection
sdl3_flags = {}
sdl3_source = None
if platform == 'win32' and c_options['use_sdl3'] is None:
    c_options['use_sdl3'] = True

can_autodetect_sdl3 = (
    c_options["use_sdl3"] is None
)
if c_options['use_sdl3'] or can_autodetect_sdl3:
    print('Detecting SDL3...')
    sdl3_valid = False
    if c_options['use_osx_frameworks'] and platform == 'darwin' \
            and not environ.get('KIVY_SDL3_PATH'):
        # check the existence of frameworks
        # Guard: skipped when KIVY_SDL3_PATH is set — path-based config takes
        # precedence over the system/vendored framework probe.
        # Regression: https://github.com/kivy/kivy/issues/9316
        if KIVY_DEPS_ROOT:
            default_sdl3_frameworks_search_path = join(
                KIVY_DEPS_ROOT, "dist", "Frameworks"
            )
        else:
            default_sdl3_frameworks_search_path = "/Library/Frameworks"
        sdl3_frameworks_search_path = environ.get(
            "KIVY_SDL3_FRAMEWORKS_SEARCH_PATH",
            default_sdl3_frameworks_search_path
        )
        sdl3_valid = True

        sdl3_flags = {
            'extra_link_args': [
                '-F{}'.format(sdl3_frameworks_search_path),
                '-Xlinker', '-rpath',
                '-Xlinker', sdl3_frameworks_search_path,
                '-Xlinker', '-headerpad',
                '-Xlinker', '190'],
            'include_dirs': [],
            'extra_compile_args': ['-F{}'.format(sdl3_frameworks_search_path)]
        }

        for name in ('SDL3', 'SDL3_ttf', 'SDL3_image', 'SDL3_mixer'):
            f_path = '{}/{}.framework'.format(
                sdl3_frameworks_search_path, name)
            if not exists(f_path):
                print('Missing framework {}'.format(f_path))
                sdl3_valid = False
                continue
            sdl3_flags['extra_link_args'] += ['-framework', name]
            sdl3_flags['include_dirs'] += [join(f_path, 'Headers')]
            print('Found sdl3 frameworks: {}'.format(f_path))

        if not sdl3_valid:
            c_options['use_sdl3'] = False
            print('SDL3 frameworks not found, fallback on pkg-config')
        else:
            c_options['use_sdl3'] = True
            sdl3_source = 'macos-frameworks'
            print('Activate SDL3 compilation')

    if not sdl3_valid and platform not in {"android", "ios"}:
        # use pkg-config approach instead
        sdl3_flags = pkgconfig('sdl3', 'sdl3-ttf', 'sdl3-image', 'sdl3-mixer')
        if 'libraries' in sdl3_flags:
            print('SDL3 found via pkg-config')
            c_options['use_sdl3'] = True
            sdl3_source = 'pkg-config'

    if platform == 'ios':
        ios_data = plat_options['ios']
        ios_frameworks = ios_data['frameworks']

        default_sdl3_frameworks_search_path = join(
            KIVY_DEPS_ROOT, "dist", "Frameworks"
        )
        sdl3_flags = {
            'extra_link_args': [],
            'include_dirs': [],
        }
        for name in ('SDL3', 'SDL3_ttf', 'SDL3_image', 'SDL3_mixer'):
            fw_info = ios_frameworks[name]
            f_path = fw_info['path']
            if not exists(f_path):
                print('Missing framework {}'.format(f_path))
                sdl3_valid = False
                continue
            sdl3_flags['extra_link_args'] += ['-framework',
                                              name, '-F', dirname(f_path)]
            sdl3_flags["include_dirs"] += [
                join(f_path, "Headers"),
                join(KIVY_DEPS_ROOT, "dist", "include"),
            ]
            print('Found sdl3 frameworks: {}'.format(f_path))

        sdl3_source = 'ios-frameworks'

    # if android link against the prebuilt libs in dist/libs
    if platform == 'android':
        root = os.getcwd()
        android_data = plat_options['android']
        android_libs = android_data['libraries']

        # Determine current ABI from CIBW_HOST_TRIPLET
        host_triplet = environ.get('CIBW_HOST_TRIPLET', '')
        if 'aarch64' in host_triplet:
            current_abi = 'arm64-v8a'
        elif 'x86_64' in host_triplet:
            current_abi = 'x86_64'
        else:
            current_abi = 'arm64-v8a'  # default

        sdl3_flags = {
            'extra_link_args': [],
            'include_dirs': [],
            'library_dirs': [],
        }

        # Add base include dir for internal SDL3 includes like
        # <SDL3/SDL_stdinc.h>
        include_base = join(root, 'dist', 'include')
        if exists(include_base):
            sdl3_flags['include_dirs'].append(include_base)

        # Add each library's headers directory for header detection
        for name in ('SDL3', 'SDL3_ttf', 'SDL3_image', 'SDL3_mixer'):
            headers_path = join(root, 'dist', 'include', name)
            if not exists(headers_path):
                print('Missing headers {}'.format(headers_path))
                continue
            sdl3_flags['include_dirs'].append(headers_path)
            print('Found SDL3 headers: {}'.format(headers_path))

        # Add library directory for current ABI only
        lib_dir = join(root, 'dist', 'libs', current_abi)
        if exists(lib_dir):
            sdl3_flags['library_dirs'].append(lib_dir)
            print('Found SDL3 libraries for {}: {}'.format(
                current_abi, lib_dir))

        sdl3_source = 'android-prebuilt'


can_autodetect_wayland = (
    platform == "linux" and c_options["use_wayland"] is None
)

if c_options["use_wayland"] or can_autodetect_wayland:
    c_options["use_wayland"] = check_c_source_compiles(
        textwrap.dedent(
            """
        #include <wayland-client.h>
        int main() {
            struct wl_display *display = wl_display_connect(NULL);
            if (display == NULL) {
                return 1;
            }
            wl_display_disconnect(display);
            return 0;
        }
        """
        ),
        include_dirs=[],
    )

# -----------------------------------------------------------------------------
# declare flags


def expand(root, *args):
    return join(root, 'kivy', *args)


class CythonExtension(Extension):

    def __init__(self, *args, **kwargs):
        Extension.__init__(self, *args, **kwargs)
        self.cython_directives = {
            'c_string_encoding': 'utf-8',
            'profile': 'USE_PROFILE' in environ,
            'embedsignature': use_embed_signature,
            'language_level': 3,
            'unraisable_tracebacks': True,
        }


def merge(d1, *args):
    d1 = deepcopy(d1)
    for d2 in args:
        for key, value in d2.items():
            value = deepcopy(value)
            if key in d1:
                d1[key].extend(value)
            else:
                d1[key] = value
    return d1


def determine_base_flags():
    flags = {
        'libraries': [],
        'include_dirs': [join(src_path, 'kivy', 'include')],
        'library_dirs': [],
        'extra_link_args': [],
        'extra_compile_args': []}
    if platform.startswith('freebsd'):
        flags['include_dirs'] += [join(
            environ.get('LOCALBASE', '/usr/local'), 'include')]
        flags['library_dirs'] += [join(
            environ.get('LOCALBASE', '/usr/local'), 'lib')]
    elif platform == 'darwin' and c_options['use_osx_frameworks']:
        v = os.uname()
        if v[2] >= '13.0.0':
            if 'SDKROOT' in environ:
                sysroot = join(environ['SDKROOT'], 'System/Library/Frameworks')
            else:
                # use xcode-select to search on the right Xcode path
                # XXX use the best SDK available instead of a specific one
                import platform as _platform
                xcode_dev = getoutput('xcode-select -p').splitlines()[0]
                sdk_mac_ver = '.'.join(_platform.mac_ver()[0].split('.')[:2])
                print('Xcode detected at {}, and using OS X{} sdk'.format(
                    xcode_dev, sdk_mac_ver))
                sysroot = join(
                    xcode_dev.decode('utf-8'),
                    'Platforms/MacOSX.platform/Developer/SDKs',
                    'MacOSX{}.sdk'.format(sdk_mac_ver),
                    'System/Library/Frameworks')
        else:
            sysroot = ('/System/Library/Frameworks/'
                       'ApplicationServices.framework/Frameworks')
        flags['extra_compile_args'] += ['-F%s' % sysroot]
        flags['extra_link_args'] += ['-F%s' % sysroot]
    elif platform == 'win32':
        flags['include_dirs'] += [sysconfig.get_path('include')]
        flags['library_dirs'] += [join(sys.prefix, "libs")]
    return flags


def determine_angle_flags():
    flags = {'include_dirs': [], 'libraries': []}

    default_include_dir = ""
    default_lib_dir = ""

    if KIVY_DEPS_ROOT:

        default_include_dir = os.path.join(KIVY_DEPS_ROOT, "dist", "include")
        default_lib_dir = os.path.join(KIVY_DEPS_ROOT, "dist", "lib")

    kivy_angle_include_dir = environ.get(
        "KIVY_ANGLE_INCLUDE_DIR", default_include_dir
    )
    kivy_angle_lib_dir = environ.get(
        "KIVY_ANGLE_LIB_DIR", default_lib_dir
    )

    if platform == "darwin":
        flags['libraries'] = ['EGL', 'GLESv2']
        flags['library_dirs'] = [kivy_angle_lib_dir]
        flags['include_dirs'] = [kivy_angle_include_dir]
        flags['extra_link_args'] = [
            "-Wl,-rpath,{}".format(kivy_angle_lib_dir)
        ]
    elif platform == "ios":
        ios_frameworks = plat_options['ios']['frameworks']
        egl = ios_frameworks.get('EGL')
        gles = ios_frameworks.get('GLESv2')
        sdl3 = ios_frameworks.get('SDL3')
        if not egl or not gles:
            raise Exception("ANGLE frameworks not defined for iOS")

        flags['include_dirs'] = [egl['headers'], sdl3['headers']]
        flags['extra_link_args'] = [
            '-framework', 'Foundation',
            '-framework', 'CoreFoundation',
            '-framework', 'libEGL',
            '-framework', 'libGLESv2',
            '-F', dirname(egl['path']),
            '-F', dirname(gles['path']),
        ]
    elif platform == "android":
        android_libs = plat_options['android']['libraries']
        android_abis = plat_options['android']['abis']

        # Use the first ABI for build configuration
        primary_abi = android_abis[0]
        abi_libs = android_libs[primary_abi]

        sdl3 = abi_libs.get('SDL3')
        if not sdl3:
            raise Exception("SDL3 libraries not defined for Android")

        flags['include_dirs'] = [sdl3['headers']]
        flags['libraries'] = ['EGL', 'GLESv2']

        # Add library paths for all ABIs
        flags["library_dirs"] = [
            dirname(android_libs[abi]["SDL3"]["path"]) for abi in android_abis
        ]
    else:
        raise Exception("ANGLE is not supported on this platform")

    return flags


def determine_thorvg_flags():
    """Compiler / linker flags for the internal ``kivy.lib.thorvg`` Cython
    wrapper. The ThorVG version itself is pinned in
    ``tools/build_thorvg.sh``; this function is version-agnostic and just
    resolves headers + library search paths for whatever was installed
    there.

    Header + library lookup order:

    1. ``KIVY_THORVG_INCLUDE_DIR`` / ``KIVY_THORVG_LIB_DIR`` environment
       variables (set by mobile recipes - p4a, kivy-ios - and by users with
       custom ThorVG installations).
    2. ``$KIVY_DEPS_ROOT/dist/{include,lib,lib64}`` (the standard location
       produced by the desktop CI build scripts and kivy-dependencies).

    Linkage per platform:

    * **Linux** - dynamic: ``libthorvg-1.so.*`` produced by
      ``tools/build_thorvg.sh`` with ``THORVG_SHARED=1`` and bundled into
      ``kivy.libs/`` by ``auditwheel repair`` during cibuildwheel. The
      extension is linked with ``-Wl,-rpath`` set to the ThorVG library
      directory so an in-tree build can load ``libthorvg-1.so`` without
      ``LD_LIBRARY_PATH``. ``auditwheel repair`` replaces that RPATH when
      it vendors the library into a wheel. No ``-lstdc++`` needed - the
      shared library's ``DT_NEEDED`` carries the C++ runtime dependency
      itself.
    * **macOS** - dynamic: links against
      ``KivyThorVG.framework`` (wrapped from ``libthorvg-1.dylib`` by
      ``tools/macos_framework_wrapper.sh``), embedded into the wheel
      by ``delocate-wheel`` at cibuildwheel-repair time. The framework
      branch mirrors SDL3's ``macos-frameworks`` path: ``-F`` +
      ``-framework KivyThorVG`` + an ``@rpath`` entry so delocate can
      rewrite paths to ``@loader_path/../.dylibs/`` in the repaired
      wheel.
    * **Windows** - static: ``thorvg.lib`` normalised by
      ``tools/build_thorvg.sh`` (run by
      ``tools/build_windows_dependencies.sh``), linked into the extension,
      so delvewheel has one DLL fewer to carry.
    * **Android** - static: ``libthorvg.a`` produced by
      ``tools/build_thorvg.sh`` (``THORVG_ANDROID=<abi>``) directly - not
      a python-for-android recipe. Same no-wheel-repair-step rationale as
      Windows (see ``[tool.cibuildwheel.android]`` in ``pyproject.toml``);
      resolved via ``plat_options['android']['libraries'][abi]['ThorVG']``,
      matching the existing SDL3 ``dist/libs/<abi>/`` convention.
    * **iOS** - handled by the xcframework built by
      ``tools/build_thorvg.sh`` (see the framework branch above), not this
      function's fallback path.
    """
    # macOS (desktop): look for ``KivyThorVG.framework`` first. This is
    # the path produced by ``tools/build_macos_dependencies.sh`` and
    # used by every standard macOS wheel build. We short-circuit to
    # framework-style flags here (same shape as SDL3's
    # ``macos-frameworks`` branch above) instead of threading an
    # ``is_framework`` boolean through the rest of this function, so
    # the downstream ``library_dirs`` / ``-l`` logic stays exclusively
    # for dylib + static-archive consumers (Linux / Windows / dev
    # override).
    #
    # If the framework is absent - e.g. a developer pointed
    # ``KIVY_THORVG_LIB_DIR`` at a raw Meson ``dist/lib/``, or
    # ``c_options['use_osx_frameworks']`` was explicitly disabled - we
    # fall through to the generic dylib path, which still produces a
    # working build (just without delocate-wheel's framework-embedding
    # magic).
    if platform == 'ios':
        # iOS: link against the per-slice KivyThorVG.framework from inside
        # KivyThorVG.xcframework.  plat_options['ios']['frameworks'] already
        # resolved the correct slice path (ios-arm64 for device,
        # ios-arm64_x86_64-simulator for simulator) via plat_arch.
        # No TVG_STATIC — the xcframework slice is a shared dylib, not a
        # static archive.  The @executable_path/Frameworks rpath matches
        # Kivy's iOS app bundle layout (same as SDL3 on iOS).
        ios_thorvg = plat_options['ios']['frameworks']['KivyThorVG']
        thorvg_fw_dir = dirname(ios_thorvg['path'])
        return {
            'include_dirs': [ios_thorvg['headers']],
            'library_dirs': [],
            'libraries': [],
            'extra_compile_args': [],
            'extra_link_args': [
                '-F', thorvg_fw_dir,
                '-framework', 'KivyThorVG',
                '-Wl,-rpath,@executable_path/Frameworks',
            ],
            'define_macros': [],
        }

    if platform == 'darwin' and c_options['use_osx_frameworks']:
        if KIVY_DEPS_ROOT:
            thorvg_fw_root = join(KIVY_DEPS_ROOT, 'dist', 'Frameworks')
        else:
            thorvg_fw_root = environ.get(
                'KIVY_THORVG_FRAMEWORKS_SEARCH_PATH',
                '/Library/Frameworks',
            )
        thorvg_fw = join(thorvg_fw_root, 'KivyThorVG.framework')
        if exists(thorvg_fw):
            return {
                'include_dirs': [join(thorvg_fw, 'Headers')],
                'library_dirs': [],
                'libraries': [],
                'extra_compile_args': ['-F{}'.format(thorvg_fw_root)],
                'extra_link_args': [
                    '-F{}'.format(thorvg_fw_root),
                    '-Xlinker', '-rpath',
                    '-Xlinker', thorvg_fw_root,
                    '-Xlinker', '-headerpad',
                    '-Xlinker', '190',
                    '-framework', 'KivyThorVG',
                ],
                'define_macros': [],
            }

    if platform == 'android':
        # Built by tools/build_thorvg.sh (THORVG_ANDROID=<abi>) into
        # dist/libs/<abi>/libthorvg.a - a static archive, not a
        # python-for-android recipe (mirrors the iOS xcframework approach:
        # ThorVG is part of Kivy's own wheel build, not a separate mobile
        # dependency). See the ``ThorVG`` entry added to
        # ``plat_options['android']['libraries']`` above.
        android_libs = plat_options['android']['libraries']
        android_abis = plat_options['android']['abis']

        host_triplet = environ.get('CIBW_HOST_TRIPLET', '')
        if 'aarch64' in host_triplet:
            current_abi = 'arm64-v8a'
        elif 'x86_64' in host_triplet:
            current_abi = 'x86_64'
        else:
            current_abi = android_abis[0]

        thorvg = android_libs[current_abi]['ThorVG']
        return {
            'include_dirs': [thorvg['headers']],
            'library_dirs': [dirname(thorvg['path'])],
            'libraries': ['thorvg'],
            'extra_compile_args': [],
            'extra_link_args': [],
            # Static archive linked directly into _thorvg.so - see the
            # TVG_STATIC rationale below (Android now genuinely matches
            # the "links statically" case, unlike before this archive
            # existed).
            'define_macros': [('TVG_STATIC', '1')],
        }

    # ThorVG's Meson build declares the library as ``thorvg-<MAJOR>``,
    # which produces ``libthorvg-1.so.*`` (Linux), ``libthorvg-1.a``
    # (static), and ``libthorvg-1.dylib`` (macOS). On Windows the static
    # archive is normalised to ``thorvg.lib`` by ``build_thorvg.sh`` so
    # the bare name ``thorvg`` resolves.
    if platform == 'win32':
        thorvg_lib = 'thorvg'
    else:
        thorvg_lib = 'thorvg-1'

    flags = {
        'include_dirs': [],
        'library_dirs': [],
        'libraries': [thorvg_lib],
        'extra_compile_args': [],
        'extra_link_args': [],
        'define_macros': [],
    }

    # ``TVG_STATIC`` makes ``thorvg_capi.h`` drop the Windows
    # __declspec(dllimport) annotations and the Unix visibility attributes.
    # It is required when linking a static archive; when linking a shared
    # library it must be omitted so the visibility attributes stay active
    # and dynamic symbol resolution works.
    #
    # Windows stays static (Kivy has no wheel-repair step there). Android
    # is also static, but returns early above with its own TVG_STATIC
    # (same rationale, different lib layout) so it never reaches here.
    # macOS desktop is shared via the framework branch above - the
    # fallback dylib path reaches this branch only when the framework
    # is absent, in which case we treat it as shared too (no TVG_STATIC).
    # iOS returns early above via the framework path (shared dylib —
    # no TVG_STATIC).
    if platform == 'win32':
        flags['define_macros'].append(('TVG_STATIC', '1'))

    explicit_include = environ.get('KIVY_THORVG_INCLUDE_DIR')
    explicit_lib = environ.get('KIVY_THORVG_LIB_DIR')
    if explicit_include:
        flags['include_dirs'].append(explicit_include)
    if explicit_lib:
        flags['library_dirs'].append(explicit_lib)

    if KIVY_DEPS_ROOT:
        dist = join(KIVY_DEPS_ROOT, 'dist')
        # ThorVG's meson install places headers under
        # ``include/thorvg-1/thorvg_capi.h`` (versioned subdir). Add both
        # that and the parent ``include`` so a user who flattens the
        # install, or a custom prefix layout, still resolves the header.
        flags['include_dirs'].append(join(dist, 'include', 'thorvg-1'))
        flags['include_dirs'].append(join(dist, 'include'))
        flags['library_dirs'].append(join(dist, 'lib'))
        flags['library_dirs'].append(join(dist, 'lib64'))

    # ThorVG is C++. A static archive needs the C++ runtime linked
    # explicitly on Unix-like systems. On Linux a shared libthorvg-1.so
    # already carries ``libstdc++.so.6`` in its own ``DT_NEEDED``, so the
    # flag is redundant for the default shared path - but we keep it so
    # a user who supplies a static ThorVG via ``KIVY_THORVG_LIB_DIR``
    # still gets a working link. auditwheel / manylinux treats
    # ``libstdc++.so.6`` as a system-provided library (not vendored), so
    # the extra ``DT_NEEDED`` entry is free. Windows (MSVC) pulls the
    # runtime in automatically. Android returns early above (its own NDK
    # clang++ link driver pulls in libc++ automatically via the
    # ``language='cpp'`` Extension, same as this ``-lstdc++`` flag does on
    # Linux). iOS also returns early above via the framework path.
    if platform == 'darwin':
        flags['extra_link_args'].append('-lc++')
    elif platform not in ('win32', 'ios'):
        flags['extra_link_args'].append('-lstdc++')

    # -L is only a link-time search path. On Linux libthorvg-1.so lives in
    # the kivy-dependencies tree, which the dynamic loader will not search.
    # Embed those directories as RPATH so importing the extension does not
    # depend on LD_LIBRARY_PATH. auditwheel repair replaces this RPATH when
    # it vendors the library into a wheel.
    if platform != 'win32':
        for lib_dir in flags['library_dirs']:
            flags['extra_link_args'].append(
                '-Wl,-rpath,{}'.format(os.path.abspath(lib_dir)))

    return flags


def find_missing_windows_deps():
    """The files that a Windows build needs and KIVY_DEPS_ROOT lacks, as
    paths relative to it. Without this check, the build leaves out what it
    doesn't find (the SDL3 providers, ThorVG or ANGLE) and still succeeds.

    USE_SDL3=0 and USE_THORVG=0 leave out their files, and libraries that
    come from KIVY_SDL3_PATH or KIVY_THORVG_*_DIR aren't looked for here.
    """
    if platform != 'win32' or not KIVY_DEPS_ROOT:
        return []

    needed = []
    if requested_options['use_sdl3'] is not False:
        if not environ.get('KIVY_SDL3_PATH'):
            for name in ('SDL3', 'SDL3_image', 'SDL3_mixer', 'SDL3_ttf'):
                header = name.replace('SDL3', 'SDL') + '.h'
                needed += [
                    'dist/bin/{}.dll'.format(name),
                    'dist/lib/{}.lib'.format(name),
                    'dist/include/{}/{}'.format(name, header)]
        # Only the sdl3 window uses ANGLE.
        needed += ['dist/angle/libEGL.dll', 'dist/angle/libGLESv2.dll']
    missing = [name for name in needed if not exists(
        join(KIVY_DEPS_ROOT, name))]

    if requested_options['use_thorvg'] is not False:
        for name, folders in (
                ('dist/lib/thorvg.lib', thorvg_flags['library_dirs']),
                ('dist/include/thorvg-1/thorvg_capi.h',
                 thorvg_flags['include_dirs'])):
            if not any(exists(join(d, basename(name))) for d in folders):
                missing.append(name)
    return [os.path.normpath(name) for name in missing]


def determine_gl_flags():
    kivy_graphics_include = join(src_path, 'kivy', 'include')
    flags = {'include_dirs': [kivy_graphics_include], 'libraries': []}
    base_flags = {'include_dirs': [kivy_graphics_include], 'libraries': []}
    cross_sysroot = environ.get('KIVY_CROSS_SYSROOT')

    if c_options['use_opengl_mock']:
        return flags, base_flags

    if c_options['use_angle_gl_backend']:
        return determine_angle_flags(), base_flags

    if platform == 'win32':
        flags['libraries'] = ['opengl32']
    elif platform == 'ios':
        ios_data = plat_options['ios']
        ios_frameworks = ios_data['frameworks']
        egl = ios_frameworks.get('EGL')
        gles = ios_frameworks.get('GLESv2')
        if not egl or not gles:
            raise Exception("EGL and GLESv2 frameworks not defined for iOS")

        # flags['libraries'] = ['GLESv2']

        flags['extra_link_args'] = [
            '-framework', 'libGLESv2',
            '-framework', 'libEGL',
            '-F', dirname(egl['path']),
            '-F', dirname(gles['path']),
        ]

    elif platform == 'darwin':
        flags['extra_link_args'] = ['-framework', 'OpenGL']
    elif platform.startswith('freebsd'):
        flags['libraries'] = ['GL']
    elif platform.startswith('openbsd'):
        flags['include_dirs'] = ['/usr/X11R6/include']
        flags['library_dirs'] = ['/usr/X11R6/lib']
        flags['libraries'] = ['GL']
    elif platform == 'android':
        # For modern cibuildwheel Android builds, OpenGL ES libraries
        # are provided by the NDK toolchain automatically
        flags['libraries'] = ['GLESv2', 'EGL']
        # NDK headers are automatically included by the toolchain
    elif platform == 'rpi':

        if not cross_sysroot:
            flags['include_dirs'] = [
                '/opt/vc/include',
                '/opt/vc/include/interface/vcos/pthreads',
                '/opt/vc/include/interface/vmcs_host/linux']
            flags['library_dirs'] = ['/opt/vc/lib']
            brcm_lib_files = (
                '/opt/vc/lib/libbrcmEGL.so',
                '/opt/vc/lib/libbrcmGLESv2.so')

        else:
            print("KIVY_CROSS_SYSROOT: " + cross_sysroot)
            flags['include_dirs'] = [
                cross_sysroot + '/usr/include',
                cross_sysroot + '/usr/include/interface/vcos/pthreads',
                cross_sysroot + '/usr/include/interface/vmcs_host/linux']
            flags['library_dirs'] = [cross_sysroot + '/usr/lib']
            brcm_lib_files = (
                cross_sysroot + '/usr/lib/libbrcmEGL.so',
                cross_sysroot + '/usr/lib/libbrcmGLESv2.so')

        if all((exists(lib) for lib in brcm_lib_files)):
            print('Found brcmEGL and brcmGLES library files '
                  'for rpi platform at ' + dirname(brcm_lib_files[0]))
            gl_libs = ['brcmEGL', 'brcmGLESv2']
        else:
            print(
                'Failed to find brcmEGL and brcmGLESv2 library files '
                'for rpi platform, falling back to EGL and GLESv2.')
            gl_libs = ['EGL', 'GLESv2']
        flags['libraries'] = ['bcm_host'] + gl_libs
    elif platform in {'mali', 'vc'}:
        flags['include_dirs'] = ['/usr/include/']
        flags['library_dirs'] = ['/usr/lib/arm-linux-gnueabihf']
        flags['libraries'] = ['GLESv2']
        c_options['use_x11'] = True
        c_options['use_egl'] = True
    else:
        flags['libraries'] = ['GL']
    return flags, base_flags


def determine_sdl3():
    flags = {}
    if not c_options['use_sdl3']:
        return flags

    # If darwin has already been configured with frameworks, don't
    # configure sdl3 via libs.
    # TODO: Move framework configuration here.
    if sdl3_source == "macos-frameworks":
        return sdl3_flags

    if platform == "ios":
        return sdl3_flags

    default_sdl3_path = None

    if KIVY_DEPS_ROOT:

        default_sdl3_path = os.pathsep.join(
            [
                join(KIVY_DEPS_ROOT, "dist", "lib"),
                join(KIVY_DEPS_ROOT, "dist", "lib64"),
                join(KIVY_DEPS_ROOT, "dist", "include"),
                join(KIVY_DEPS_ROOT, "dist", "include", "SDL3"),
                join(KIVY_DEPS_ROOT, "dist", "include", "SDL3_image"),
                join(KIVY_DEPS_ROOT, "dist", "include", "SDL3_mixer"),
                join(KIVY_DEPS_ROOT, "dist", "include", "SDL3_ttf"),
            ]
        )

    kivy_sdl3_path = environ.get('KIVY_SDL3_PATH', default_sdl3_path)

    # no pkgconfig info, or we want to use a specific sdl3 path, so perform
    # manual configuration
    flags['libraries'] = ['SDL3', 'SDL3_ttf', 'SDL3_image', 'SDL3_mixer']

    sdl3_paths = kivy_sdl3_path.split(os.pathsep) if kivy_sdl3_path else []

    if not sdl3_paths:
        # Try to find sdl3 in default locations if we don't have a custom path
        sdl3_paths = []
        for include in [
            join(sys.prefix, 'include'),
            '/usr/local/include',
            '/usr/include',
        ]:
            for _sdl_sub in ['SDL3', 'SDL3_image', 'SDL3_mixer', 'SDL3_ttf']:
                sdl_inc = join(include, _sdl_sub)
                if isdir(sdl_inc):
                    sdl3_paths.append(sdl_inc)

    flags['include_dirs'] = sdl3_paths
    flags['extra_link_args'] = []
    flags['extra_compile_args'] = []
    flags['library_dirs'] = (
        sdl3_paths if sdl3_paths else
        ['/usr/local/lib/'])

    if kivy_sdl3_path and platform != 'win32':
        # If we have a custom path, we need to add the rpath to the linker
        # so that the libraries can be found and loaded without having to
        # set LD_LIBRARY_PATH every time. Windows loads the DLLs via
        # PATH / add_dll_directory / delvewheel instead.
        flags["extra_link_args"] = [
            '-Wl,-rpath,{}'.format(l_path)
            for l_path in sdl3_paths
            if l_path.endswith("lib")
        ]

    if sdl3_flags:
        flags = merge(flags, sdl3_flags)

    # ensure headers for all the SDL3 and sub libraries are available
    libs_to_check = ['SDL', 'SDL_mixer', 'SDL_ttf', 'SDL_image']
    can_compile = True
    for lib in libs_to_check:
        found = False
        for d in flags['include_dirs']:
            fn = join(d, '{}.h'.format(lib))
            if exists(fn):
                found = True
                print('SDL3: found {} header at {}'.format(lib, fn))
                break

        if not found:
            print('SDL3: missing sub library {}'.format(lib))
            can_compile = False

    if not can_compile:
        c_options['use_sdl3'] = False
        return {}

    return flags


base_flags = determine_base_flags()
gl_flags, gl_flags_base = determine_gl_flags()

# -----------------------------------------------------------------------------
# sources to compile
# all the dependencies have been found manually with:
# grep -inr -E '(cimport|include)' kivy/graphics/context_instructions.{pxd,pyx}
graphics_dependencies = {
    'boxshadow.pxd': ['fbo.pxd', 'context_instructions.pxd',
                      'vertex_instructions.pxd', 'instructions.pxd'],
    'boxshadow.pyx': ['fbo.pxd', 'context_instructions.pxd',
                      'instructions.pyx'],
    'buffer.pyx': ['common.pxi'],
    'context.pxd': ['instructions.pxd', 'texture.pxd', 'vbo.pxd', 'cgl.pxd'],
    'cgl.pxd': ['common.pxi', 'config.pxi', 'gl_redirect.h'],
    'compiler.pxd': ['instructions.pxd'],
    'compiler.pyx': ['context_instructions.pxd'],
    'cgl.pyx': ['cgl.pxd'],
    'cgl_mock.pyx': ['cgl.pxd'],
    'cgl_sdl3.pyx': ['cgl.pxd'],
    'cgl_gl.pyx': ['cgl.pxd'],
    'context_instructions.pxd': [
        'transformation.pxd', 'instructions.pxd', 'texture.pxd'],
    'fbo.pxd': ['cgl.pxd', 'instructions.pxd', 'texture.pxd'],
    'fbo.pyx': [
        'config.pxi', 'opcodes.pxi', 'transformation.pxd', 'context.pxd'],
    'gl_instructions.pyx': [
        'config.pxi', 'opcodes.pxi', 'cgl.pxd', 'instructions.pxd'],
    'instructions.pxd': [
        'vbo.pxd', 'context_instructions.pxd', 'compiler.pxd', 'shader.pxd',
        'texture.pxd', '../_event.pxd'],
    'instructions.pyx': [
        'config.pxi', 'opcodes.pxi', 'cgl.pxd',
        'context.pxd', 'common.pxi', 'vertex.pxd', 'transformation.pxd'],
    'opengl.pyx': [
        'config.pxi', 'common.pxi', 'cgl.pxd', 'gl_redirect.h'],
    'opengl_utils.pyx': [
        'opengl_utils_def.pxi', 'cgl.pxd', ],
    'shader.pxd': ['cgl.pxd', 'transformation.pxd', 'vertex.pxd'],
    'shader.pyx': [
        'config.pxi', 'common.pxi', 'cgl.pxd',
        'vertex.pxd', 'transformation.pxd', 'context.pxd',
        'gl_debug_logger.pxi'],
    'stencil_instructions.pxd': ['instructions.pxd'],
    'stencil_instructions.pyx': [
        'config.pxi', 'opcodes.pxi', 'cgl.pxd',
        'gl_debug_logger.pxi'],
    'scissor_instructions.pyx': [
        'config.pxi', 'opcodes.pxi', 'cgl.pxd'],
    'texture.pxd': ['cgl.pxd'],
    'texture.pyx': [
        'config.pxi', 'common.pxi', 'opengl_utils_def.pxi', 'context.pxd',
        'cgl.pxd', 'opengl_utils.pxd',
        'img_tools.pxi', 'gl_debug_logger.pxi'],
    'vbo.pxd': ['buffer.pxd', 'cgl.pxd', 'vertex.pxd'],
    'vbo.pyx': [
        'config.pxi', 'common.pxi', 'context.pxd',
        'instructions.pxd', 'shader.pxd', 'gl_debug_logger.pxi'],
    'vertex.pxd': ['cgl.pxd'],
    'vertex.pyx': ['config.pxi', 'common.pxi'],
    'vertex_instructions.pyx': [
        'config.pxi', 'common.pxi', 'vbo.pxd', 'vertex.pxd',
        'instructions.pxd', 'vertex_instructions.pxd',
        'cgl.pxd', 'texture.pxd', 'vertex_instructions_line.pxi'],
    'vertex_instructions_line.pxi': ['stencil_instructions.pxd']}

sources = {
    '_event.pyx': merge(base_flags, {'depends': ['properties.pxd']}),
    '_clock.pyx': {},
    'weakproxy.pyx': {},
    'properties.pyx': merge(
        base_flags, {'depends': ['_event.pxd', '_metrics.pxd']}),
    '_metrics.pyx': merge(base_flags, {'depends': ['_event.pxd']}),
    'graphics/buffer.pyx': merge(base_flags, gl_flags_base),
    'graphics/context.pyx': merge(base_flags, gl_flags_base),
    'graphics/compiler.pyx': merge(base_flags, gl_flags_base),
    'graphics/context_instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/fbo.pyx': merge(base_flags, gl_flags_base),
    'graphics/gl_instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/opengl.pyx': merge(base_flags, gl_flags_base),
    'graphics/opengl_utils.pyx': merge(base_flags, gl_flags_base),
    'graphics/shader.pyx': merge(base_flags, gl_flags_base),
    'graphics/stencil_instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/scissor_instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/texture.pyx': merge(base_flags, gl_flags_base),
    'graphics/transformation.pyx': merge(base_flags, gl_flags_base),
    'graphics/vbo.pyx': merge(base_flags, gl_flags_base),
    'graphics/vertex.pyx': merge(base_flags, gl_flags_base),
    'graphics/vertex_instructions.pyx': merge(base_flags, gl_flags_base),
    'graphics/cgl.pyx': merge(base_flags, gl_flags_base),
    'graphics/cgl_backend/cgl_mock.pyx': merge(base_flags, gl_flags_base),
    'graphics/cgl_backend/cgl_gl.pyx': merge(base_flags, gl_flags),
    'graphics/cgl_backend/cgl_sdl3.pyx': merge(base_flags, gl_flags_base),
    'graphics/cgl_backend/cgl_angle.pyx': merge(base_flags, gl_flags),
    'graphics/cgl_backend/cgl_debug.pyx': merge(base_flags, gl_flags_base),
    'graphics/egl_backend/egl_angle.pyx': merge(base_flags, gl_flags),
    'core/text/text_layout.pyx': base_flags,
    'core/window/window_info.pyx': base_flags,
    'graphics/tesselator.pyx': merge(base_flags, {
        'include_dirs': ['kivy/lib/libtess2/Include'],
        'c_depends': [
            'lib/libtess2/Source/bucketalloc.c',
            'lib/libtess2/Source/dict.c',
            'lib/libtess2/Source/geom.c',
            'lib/libtess2/Source/mesh.c',
            'lib/libtess2/Source/priorityq.c',
            'lib/libtess2/Source/sweep.c',
            'lib/libtess2/Source/tess.c'
        ]
    }),
    'graphics/boxshadow.pyx': merge(base_flags, gl_flags_base)
}

if c_options["use_sdl3"]:
    sdl3_flags = determine_sdl3()

if c_options['use_sdl3'] and sdl3_flags:
    sources['graphics/cgl_backend/cgl_sdl3.pyx'] = merge(
        sources['graphics/cgl_backend/cgl_sdl3.pyx'], sdl3_flags)
    sdl3_depends = {'depends': ['lib/sdl3.pxi']}
    if platform in ('ios', 'darwin'):
        _extra_args_c = {
            'extra_compile_args': ['-ObjC'],
        }
        _extra_args_cpp = {
            'extra_compile_args': ['-ObjC++'],
        }
    else:
        _extra_args_c = {}
        _extra_args_cpp = {}
    for source_file in ('core/window/_window_sdl3.pyx',
                        'core/text/_text_sdl3.pyx',
                        'core/system_tray/_system_tray_sdl3.pyx',
                        'core/audio_output/audio_sdl3.pyx',
                        'core/clipboard/_clipboard_sdl3.pyx'):

        sources[source_file] = merge(
            base_flags, sdl3_flags, sdl3_depends, _extra_args_c
        )

    sources["core/image/_img_sdl3.pyx"] = merge(
        base_flags, sdl3_flags, sdl3_depends, _extra_args_cpp
    )

if c_options['use_pangoft2'] in (None, True) and platform not in (
        'android', 'ios', 'win32'):
    pango_flags = pkgconfig('pangoft2')
    if pango_flags and 'libraries' in pango_flags:
        print('Pango: pangoft2 found via pkg-config')
        c_options['use_pangoft2'] = True
        pango_depends = {'depends': [
            'lib/pango/pangoft2.pxi',
            'lib/pango/pangoft2.h']}
        sources['core/text/_text_pango.pyx'] = merge(
            base_flags, pango_flags, pango_depends)
        print(sources['core/text/_text_pango.pyx'])

if platform in ('darwin', 'ios'):
    # activate ImageIO provider for our core image
    if platform == 'ios':

        osx_flags = {'extra_link_args': [
            '-framework', 'Foundation',
            '-framework', 'CoreFoundation',
            '-framework', 'CoreGraphics',
            '-framework', 'ImageIO',
            '-framework', 'Accelerate',
            '-framework', 'UniformTypeIdentifiers',
            '-framework', 'CoreServices'
        ]}
    else:
        osx_flags = {'extra_link_args': [
            '-framework', 'ApplicationServices']}
    osx_flags['extra_compile_args'] = ['-ObjC++']
    sources['core/image/img_imageio.pyx'] = merge(
        base_flags, osx_flags)

    sources['core/window/window_info.pyx'] = merge(
        sources['core/window/window_info.pyx'], osx_flags)

if c_options['use_avfoundation']:
    # ios app we need xcode >=16.0 for app store support which
    # requires macos >=14.5
    mac_ver_ok = True
    if platform == 'darwin':
        import platform as _platform
        mac_ver = [int(x) for x in _platform.mac_ver()[0].split('.')[:2]]
        mac_ver_ok = mac_ver >= [10, 7]

    if not mac_ver_ok:
        print('AVFoundation cannot be used, OSX >= 10.7 is required')
    else:
        extra_link_args = [
            '-framework', 'AVFoundation'
        ]
        include_dirs = []

        if platform == 'ios':
            extra_link_args += [
                '-framework', 'Foundation',
                '-framework', 'UIKit',
                '-framework', 'CoreGraphics',
                '-framework', 'CoreMedia',
                '-framework', 'CoreVideo'
            ]
            ios_data = plat_options['ios']
            ios_frameworks = ios_data['frameworks']
            egl_headers = ios_frameworks['EGL']['headers']
            include_dirs += [
                egl_headers
            ]

        avf_flags = {
            'include_dirs': include_dirs,
            'extra_link_args': extra_link_args,
            'extra_compile_args': ['-ObjC++']
        }
        sources['core/camera/camera_avfoundation.pyx'] = merge(
            base_flags, avf_flags)

        # Video provider needs the same Apple media frameworks on all
        # platforms (CoreMedia / CoreVideo / CoreGraphics / Foundation are
        # already added for the iOS camera build above, but on macOS the
        # camera only links -framework AVFoundation; the video pipeline
        # uses CMTime, CVPixelBufferRef, CGImage and NSAutoreleasePool so
        # we add them explicitly here so the same flag block works for
        # both macOS and iOS).
        video_extra_link_args = list(extra_link_args)
        if platform == 'darwin':
            for fw in ('Foundation', 'CoreFoundation', 'CoreGraphics',
                       'CoreMedia', 'CoreVideo'):
                if fw not in video_extra_link_args:
                    video_extra_link_args += ['-framework', fw]

        video_compile_args = ['-ObjC++']

        # The video pipeline uses the ANGLE EGL extension
        # EGL_ANGLE_iosurface_client_buffer to deliver zero-copy
        # IOSurface -> GL_TEXTURE_2D frames. The same ANGLE EGL headers
        # are already a hard build-time dependency for the rest of the
        # Kivy 3.0 Apple-platform build (kivy.graphics.egl_backend.*
        # and kivy.graphics.cgl_backend.cgl_angle), so we just merge in
        # gl_flags unconditionally here. If ANGLE deps are missing the
        # AVFoundation provider build fails with the same "EGL/egl.h
        # not found" error as the rest of the GL stack, which is the
        # honest signal to point the user at KIVY_DEPS_ROOT.
        video_avf_flags = merge({
            'include_dirs': list(include_dirs),
            'extra_link_args': video_extra_link_args,
            'extra_compile_args': video_compile_args,
            'depends': [
                'core/video/video_avfoundation_implem.h',
                'core/video/video_avfoundation_implem.mm',
            ],
        }, gl_flags)
        sources['core/video/video_avfoundation.pyx'] = merge(
            base_flags, video_avf_flags)

if c_options['use_mediafoundation']:
    # Unlike video_avfoundation_implem.mm (textually #include'd via
    # cdef extern from, safe on macOS because EGL/GLES headers don't
    # pollute the translation unit with macros), the Media Foundation
    # implementation needs <windows.h>/<d3d11.h>/<mfapi.h>, whose macros
    # (interface, IN, OUT, small, ...) could corrupt Cython-generated
    # C++ code sharing the same translation unit. So
    # video_mediafoundation_implem.cpp is a genuinely separate
    # compiled/linked source file -- it must keep the literal .cpp
    # extension for get_extensions_from_sources()'s f_depends filter to
    # pick it up as such, rather than just a tracked dependency.
    mf_flags = merge({
        'libraries': ['d3d11', 'dxgi', 'mfplat', 'mf', 'mfuuid',
                      'ole32', 'oleaut32', 'user32', 'windowscodecs'],
        'depends': [
            'core/video/video_mediafoundation_implem.h',
            'core/video/video_mediafoundation_implem.cpp',
        ],
    }, gl_flags)
    sources['core/video/video_mediafoundation.pyx'] = merge(
        base_flags, mf_flags)
    # Same separate-translation-unit rule as the video provider above;
    # audio-only, so no Direct3D or GL.
    sources['core/audio_output/audio_mediafoundation.pyx'] = merge(
        base_flags, {
            'libraries': ['mfplat', 'mf', 'mfuuid', 'ole32', 'oleaut32'],
            'depends': [
                'core/audio_output/audio_mediafoundation_implem.h',
                'core/audio_output/audio_mediafoundation_implem.cpp',
            ],
        })


if c_options["use_angle_gl_backend"]:

    # kivy.graphics.egl_backend.egl_angle is always compiled,
    # but it only acts as a proxy to the real implementation.

    if platform in ("darwin", "ios"):

        sources["graphics/egl_backend/egl_angle_metal.pyx"] = merge(
            base_flags,
            merge(
                gl_flags,
                {
                    "extra_compile_args": ["-ObjC++"],
                }
            )
        )
        sources["graphics/egl_backend/egl_angle.pyx"] = merge(
            sources["graphics/egl_backend/egl_angle.pyx"],
            {
                "extra_compile_args": ["-ObjC++"],
            }
        )

if c_options['use_rpi_vidcore_lite']:

    # DISPMANX is only available on old versions of Raspbian (Buster).
    # For this reason, we need to be sure that EGL_DISPMANX_* is available
    # before compiling the vidcore_lite module, even if we're on a RPi.
    HAVE_DISPMANX = check_c_source_compiles(
        textwrap.dedent(
            """
        #include <bcm_host.h>
        #include <EGL/eglplatform.h>
        int main(int argc, char **argv) {
            EGL_DISPMANX_WINDOW_T window;
            bcm_host_init();
        }
        """
        ),
        include_dirs=gl_flags["include_dirs"],
    )
    if HAVE_DISPMANX:
        sources['lib/vidcore_lite/egl.pyx'] = merge(
            base_flags, gl_flags)
        sources['lib/vidcore_lite/bcm.pyx'] = merge(
            base_flags, gl_flags)

if c_options['use_x11']:
    libs = ['Xrender', 'X11']
    if c_options['use_egl']:
        libs += ['EGL']
    else:
        libs += ['GL']
    sources['core/window/window_x11.pyx'] = merge(
        base_flags, gl_flags, {
            # FIXME add an option to depend on them but not compile them
            # cause keytab is included in core, and core is included in
            # window_x11
            #
            # 'depends': [
            #    'core/window/window_x11_keytab.c',
            #    'core/window/window_x11_core.c'],
            'libraries': libs})

if c_options['use_gstreamer']:
    sources['lib/gstplayer/_gstplayer.pyx'] = merge(
        base_flags, gst_flags, {
            'depends': ['lib/gstplayer/_gst_loader.h']})

# ThorVG wrapper (kivy.lib.thorvg._thorvg). Version is pinned in
# tools/build_thorvg.sh.
#
# Matches the auto-detection pattern used by ``use_gstreamer`` /
# ``use_sdl3``: if ``use_thorvg`` is left at ``None`` we probe for
# ``thorvg_capi.h`` under the search paths returned by
# ``determine_thorvg_flags()`` and only enable the wrapper when found.
# This keeps tree-ish dev builds and the existing Kivy CI workflows
# (which do not yet build ThorVG as a dep) working: the wrapper simply
# doesn't get compiled if ThorVG isn't installed.
#
# Users / mobile recipes / the lightweight wrapper gate opt in explicitly
# by setting ``USE_THORVG=1`` / ``KIVY_THORVG_INCLUDE_DIR`` /
# ``KIVY_THORVG_LIB_DIR`` so the detect succeeds.
thorvg_flags = determine_thorvg_flags()
if c_options['use_thorvg'] is None:
    header_found = any(
        exists(join(inc, 'thorvg_capi.h'))
        for inc in thorvg_flags['include_dirs']
    )
    if header_found:
        print('ThorVG headers detected - building kivy.lib.thorvg wrapper')
        c_options['use_thorvg'] = True
    else:
        print(
            'ThorVG headers not found; skipping kivy.lib.thorvg wrapper. '
            'Set KIVY_THORVG_INCLUDE_DIR / KIVY_THORVG_LIB_DIR (direct '
            'paths), KIVY_DEPS_ROOT (expects '
            '$KIVY_DEPS_ROOT/dist/include/thorvg-1/thorvg_capi.h), or '
            'USE_THORVG=1 to force a build attempt.'
        )
        c_options['use_thorvg'] = False

if c_options['use_thorvg']:
    sources['lib/thorvg/_thorvg.pyx'] = merge(
        base_flags, thorvg_flags, {
            'depends': ['lib/thorvg/thorvg.pxd'],
            # Compile as C++ so the ThorVG C API header's `bool` return
            # types (`#include <stdbool.h>` vs C++ `bool`) have a
            # consistent ABI with the ThorVG library, which is itself
            # compiled as C++.
            'language': 'c++',
        })

# Skia wrapper (kivy.lib.skia._skia). The version is pinned in
# tools/fetch_skia.sh. Like ThorVG, it's only built when the libraries are
# found, unless use_skia is set.
skia_dir = find_skia(
    # Android's libraries are in the dist folder here. See plat_options.
    platform, os.getcwd() if platform == 'android' else KIVY_DEPS_ROOT)
if c_options['use_skia'] is None:
    c_options['use_skia'] = skia_dir is not None
    if skia_dir:
        print('Skia found in {} - building kivy.lib.skia'.format(skia_dir))
    else:
        print(
            'Skia not found; skipping kivy.lib.skia. To build it, run '
            'tools/fetch_skia.sh and set KIVY_SKIA_DIR or KIVY_DEPS_ROOT.')
elif c_options['use_skia'] and skia_dir is None:
    raise Exception(
        'USE_SKIA=1, but Skia was not found. Run tools/fetch_skia.sh and set '
        'KIVY_SKIA_DIR or KIVY_DEPS_ROOT.')

if c_options['use_skia']:
    sources['lib/skia/_skia.pyx'] = merge(
        base_flags,
        get_skia_flags(platform, skia_dir, expand(src_path, 'lib', 'skia')),
        {'depends': ['lib/skia/' + name for name in SKIA_SOURCES + [
            'skia_glue.h', 'fontconfig_shim.h']]})

# -----------------------------------------------------------------------------
# extension modules


def get_dependencies(name, deps=None):
    if deps is None:
        deps = []
    for dep in graphics_dependencies.get(name, []):
        if dep not in deps:
            deps.append(dep)
            get_dependencies(dep, deps)
    return deps


def resolve_dependencies(fn, depends):
    fn = basename(fn)
    deps = []
    get_dependencies(fn, deps)
    get_dependencies(fn.replace('.pyx', '.pxd'), deps)

    deps_final = []
    paths_to_test = ['graphics', 'include']
    for dep in deps:
        found = False
        for path in paths_to_test:
            filename = expand(src_path, path, dep)
            if exists(filename):
                deps_final.append(filename)
                found = True
                break
        if not found:
            print('ERROR: Dependency for {} not resolved: {}'.format(
                fn, dep
            ))

    return deps_final


def get_extensions_from_sources(sources):

    ext_modules = []
    if environ.get('KIVY_FAKE_BUILDEXT'):
        print('Fake build_ext asked, will generate only .h/.c')
        return ext_modules
    for pyx, flags in sources.items():
        is_graphics = pyx.startswith('graphics')
        pyx_path = expand(src_path, pyx)
        depends = [expand(src_path, x) for x in flags.pop('depends', [])]
        c_depends = [expand(src_path, x) for x in flags.pop('c_depends', [])]
        if is_graphics:
            depends = resolve_dependencies(pyx_path, depends)
        f_depends = [x for x in depends if x.rsplit('.', 1)[-1] in (
            'c', 'cpp', 'm')]
        module_name = '.'.join(['kivy'] + pyx[:-4].split('/'))
        # setuptools' wheel/editable-wheel builders require ext_modules source
        # and depends paths to be relative to the project root (the setup.py
        # directory). Under PEP 517/660 builds __file__ is absolute,
        # which would otherwise make these paths absolute and abort the
        # build.
        flags_clean = {'depends': [relpath(x, src_path) for x in depends]}
        for key, value in flags.items():
            if len(value):
                flags_clean[key] = value
        sources_list = [
            relpath(x, src_path)
            for x in [pyx_path] + f_depends + c_depends
        ]
        ext_modules.append(CythonExtension(
            module_name, sources_list, **flags_clean))
    return ext_modules


ext_modules = get_extensions_from_sources(sources)


# -----------------------------------------------------------------------------
# automatically detect data files
split_examples = int(environ.get('KIVY_SPLIT_EXAMPLES', '0'))
data_file_prefix = 'share/kivy-'
examples = {}
examples_allowed_ext = ('readme', 'py', 'wav', 'png', 'jpg', 'svg', 'json',
                        'avi', 'gif', 'txt', 'ttf', 'obj', 'mtl', 'kv', 'mp4',
                        'jsa', 'glsl', 'zip')
for root, subFolders, files in walk('examples'):
    for fn in files:
        ext = fn.split('.')[-1].lower()
        if ext not in examples_allowed_ext:
            continue
        filename = join(root, fn)
        directory = '%s%s' % (data_file_prefix, dirname(filename))
        if directory not in examples:
            examples[directory] = []
        examples[directory].append(filename)

binary_deps = []
binary_deps_path = join(src_path, 'kivy', 'binary_deps')
if isdir(binary_deps_path):
    for root, dirnames, filenames in walk(binary_deps_path):
        for fname in filenames:
            binary_deps.append(
                join(root.replace(binary_deps_path, 'binary_deps'), fname))


def glob_paths(*patterns, excludes=('.pyc', )):
    files = []
    base = Path(join(src_path, 'kivy'))

    for pat in patterns:
        for f in base.glob(pat):
            if f.suffix in excludes:
                continue
            files.append(str(f.relative_to(base)))
    return files


# -----------------------------------------------------------------------------
# setup !
# Project metadata (name, version, description, license, classifiers, urls and
# runtime dependencies) lives in pyproject.toml. Only the dynamic build pieces
# that setuptools cannot express statically are configured here.
setup(
    version=__version__,
    ext_modules=ext_modules,
    cmdclass=cmdclass,
    packages=find_packages(include=['kivy*']),
    package_dir={'kivy': 'kivy'},
    package_data={
        'kivy':
            glob_paths('*.pxd', '*.pxi') +
            glob_paths('**/*.pxd', '**/*.pxi') +
            glob_paths('data/**/*.*') +
            glob_paths('include/**/*.*') +
            glob_paths('tools/**/*.*', excludes=('.pyc', '.enc')) +
            glob_paths('tests/**/*.*') +
            [
                'setupconfig.py',
            ] + binary_deps
    },
    data_files=[] if split_examples else list(examples.items()),
)
