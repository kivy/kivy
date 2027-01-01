"""
Checks what the ``_skia`` extension shares with the rest of the process. Run it
from the repository root after building in place, or pass the paths of
extensions or wheels.

- It must export only ``PyInit__skia``. Otherwise its HarfBuzz, FreeType and
  ICU could clash with the copies in other extensions, such as Pillow's.
- It must not contain Chromium's ``allocator_shim``, which can replace
  ``malloc`` in the whole process. Not checked on Windows, where the extension
  has no symbol table.
- Only Python's symbols may be left for the process to provide. The linker
  accepts any missing symbol on Linux and macOS, and the extension then fails to
  load. On Windows the linker already checks this.
- On Android, it must work with memory pages of 16 KB, and it must have the small
  ICU data that ``tools/fetch_skia.sh`` adds instead of the data in Skia's
  library.

``NM`` names the ``nm`` to use, such as the one in Android's NDK.
"""

import os
import re
import struct
import subprocess
import sys
import sysconfig
import tempfile
import zipfile


def run(*args):
    return subprocess.run(
        args, check=True, capture_output=True, text=True).stdout


def platform_of(path):
    """What the extension is for, by its name."""
    name = os.path.basename(path)
    if name.endswith('-android.so'):
        return 'android'
    if name.endswith(('-iphoneos.so', '-iphonesimulator.so')):
        return 'ios'
    return sys.platform


def nm(*args):
    if sys.platform == 'darwin':
        # Otherwise nm only reads this machine's half of a universal file.
        args = ('-arch', 'all') + args
    return run(os.environ.get('NM', 'nm'), *args)


def page_sizes(path):
    """The alignment of each segment that a 64-bit ELF file loads."""
    with open(path, 'rb') as f:
        data = f.read()
    offset, = struct.unpack_from('<Q', data, 32)
    size, count = struct.unpack_from('<HH', data, 54)
    headers = [
        struct.unpack_from('<IIQQQQQQ', data, offset + i * size)
        for i in range(count)]
    return {header[-1] for header in headers if header[0] == 1}  # PT_LOAD


def exported(path):
    platform = platform_of(path)
    if platform == 'win32':
        table = run('dumpbin', '/nologo', '/exports', path)
        # ordinal, hint, address, name
        return re.findall(r'^ +\d+ +[0-9A-F]+ +[0-9A-F]{8} (\S+)', table, re.M)
    if platform in ('darwin', 'ios'):
        table = nm('-gU', path)
    else:
        table = nm('-D', '--defined-only', path)
    names = {line.split()[-1] for line in table.splitlines() if line.strip()}
    # For a universal file, nm also prints a header line for each half.
    return sorted(n for n in names if not n.endswith(':'))


def check(path):
    platform = platform_of(path)
    init = 'PyInit__skia'
    if platform in ('darwin', 'ios'):
        init = '_' + init
    problems = []

    names = exported(path)
    if names != [init]:
        problems.append('exports {} instead of only {}'.format(names, init))

    if platform != 'win32' and 'allocator_shim' in nm(path):
        problems.append('contains allocator_shim')

    if platform == 'android':
        small = sorted(size for size in page_sizes(path) if size % 0x4000)
        if small:
            problems.append('is aligned for smaller pages: {}'.format(small))
        with open(path, 'rb') as f:
            # Sorting rules, which only the full data has
            if b'/coll/ucadata.icu' in f.read():
                problems.append(
                    "has the ICU data of Skia's library. Has the symbol's name "
                    'in skia_glue.cpp changed?')

    if platform == 'darwin':
        missing = re.findall(
            r'external (\S+) \(dynamically looked up\)', nm('-mu', path))
    elif platform in ('win32', 'ios', 'android'):
        missing = []
    else:
        # The system's libraries give their symbols a version, after an @.
        # Weak symbols (w) may stay undefined.
        missing = re.findall(r'^ +U ([^@\s]+)$', nm('-D', path), re.M)
    missing = sorted({n for n in missing if not re.match('_*Py', n)})
    if missing:
        problems.append('has undefined symbols: {}'.format(missing))

    return problems


def check_wheel(path):
    with zipfile.ZipFile(path) as wheel, tempfile.TemporaryDirectory() as tmp:
        names = [
            name for name in wheel.namelist()
            if re.search(r'kivy/lib/skia/_skia\.[^/]*(so|pyd)$', name)]
        if len(names) != 1:
            return ['has {} Skia extensions'.format(len(names))]
        return check(wheel.extract(names[0], tmp))


if __name__ == '__main__':
    paths = sys.argv[1:] or [
        'kivy/lib/skia/_skia' + sysconfig.get_config_var('EXT_SUFFIX')]
    failed = False
    for path in paths:
        problems = (check_wheel if path.endswith('.whl') else check)(path)
        for problem in problems:
            print('{} {}'.format(path, problem))
        if problems:
            failed = True
        else:
            print('{}: OK'.format(path))
    sys.exit(failed)
