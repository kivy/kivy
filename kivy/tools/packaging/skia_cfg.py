'''
Skia build configuration
========================

Finds the Skia static libraries and returns the flags that build
``kivy.lib.skia``. ``setup.py`` and ``.ci/skia_build.py`` share it.
``tools/fetch_skia.sh`` pins the Skia version and downloads the libraries.
'''

import sysconfig
from os import environ
from os.path import exists, join

# sysconfig's platform -> the name tools/fetch_skia.sh uses
PLATFORMS = {
    'win-amd64': 'windows-x64',
    'linux-x86_64': 'linux-x64',
    'linux-aarch64': 'linux-arm64',
}

# The C++ sources of the extension, in kivy/lib/skia
SOURCES = ['skia_glue.cpp', 'fontconfig_shim.cpp']

# The text libraries, each before the ones it uses. They already contain
# HarfBuzz, ICU and FreeType.
LIBRARIES = [
    'skparagraph', 'skshaper', 'skunicode_icu', 'skunicode_core', 'skia']


def get_skia_platform(platform):
    '''The name :file:`tools/fetch_skia.sh` uses for the platform being built,
    or None if Kivy has no Skia build for it.
    '''
    if platform in ('android', 'ios'):
        return None
    if platform == 'darwin':
        return 'macos-universal2'
    return PLATFORMS.get(sysconfig.get_platform())


def find_skia(platform, deps_root=None):
    '''The folder with Skia's headers and its ``lib`` folder, or None.
    ``KIVY_SKIA_DIR`` names it. Otherwise it's looked for in the dependencies
    folder.
    '''
    skia_platform = get_skia_platform(platform)
    if skia_platform is None:
        return None
    path = environ.get('KIVY_SKIA_DIR')
    if not path and deps_root:
        path = join(deps_root, 'dist', 'skia', skia_platform)
    if path and exists(join(path, 'include', 'core', 'SkMilestone.h')):
        return path
    return None


def get_skia_flags(platform, skia_dir, source_dir):
    '''Extension arguments for ``kivy.lib.skia._skia``. ``source_dir`` is the
    path of :file:`kivy/lib/skia`.

    Skia is always linked statically, and the extension exports only its init
    function. Otherwise its HarfBuzz, FreeType and ICU could clash with the
    copies in other extensions, such as Pillow's.
    '''
    flags = {
        'include_dirs': [skia_dir],
        'library_dirs': [join(skia_dir, 'lib')],
        'libraries': list(LIBRARIES),
        'define_macros': [
            ('NDEBUG', None),
            ('SK_RELEASE', None),
            ('SK_UNICODE_AVAILABLE', None),
            ('SK_UNICODE_ICU_IMPLEMENTATION', None),
        ],
        'extra_compile_args': [],
        'extra_link_args': [],
        'language': 'c++',
    }

    if platform == 'win32':
        flags['define_macros'] += [
            ('SK_BUILD_FOR_WIN', None),
            ('NOMINMAX', None),
            ('WIN32_LEAN_AND_MEAN', None),
        ]
        # Skia is built with the static C runtime. No object that belongs to
        # the runtime may cross into Cython code; see skia_glue.h.
        flags['extra_compile_args'] = [
            '/std:c++20', '/utf-8', '/MT', '/GR-']
        flags['libraries'] += [
            # Chromium's smart pointers, which Skia uses here. Never add
            # allocator_shim: it can replace malloc in the whole process.
            'raw_ptr', 'allocator_base', 'allocator_core',
            'user32', 'gdi32', 'ole32', 'advapi32', 'dwrite', 'fontsub',
            'usp10', 'winmm',
        ]
        return flags

    flags['extra_compile_args'] = [
        '-std=c++20', '-fno-rtti', '-fvisibility=hidden']
    if platform == 'darwin':
        flags['define_macros'].append(('SK_BUILD_FOR_MAC', None))
        flags['extra_link_args'] = [
            '-framework', 'CoreFoundation',
            '-framework', 'CoreGraphics',
            '-framework', 'CoreText',
            '-Wl,-dead_strip',
            '-Wl,-exported_symbol,_PyInit__skia',
        ]
    else:
        flags['define_macros'] += [
            ('SK_BUILD_FOR_UNIX', None),
            # The libraries are built with the old std::string ABI.
            ('_GLIBCXX_USE_CXX11_ABI', '0'),
        ]
        flags['libraries'].append('dl')
        flags['extra_link_args'] = [
            '-Wl,--gc-sections',
            '-Wl,--version-script=' + join(source_dir, 'exports.map'),
        ]
    return flags
