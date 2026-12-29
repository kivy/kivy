"""
Checks what the ``_skia`` extension shares with the rest of the process. Run it
from the repository root after building in place, or pass the path of an
extension.

- It must export only ``PyInit__skia``. Otherwise its HarfBuzz, FreeType and
  ICU could clash with the copies in other extensions, such as Pillow's.
- It must not contain Chromium's ``allocator_shim``, which can replace
  ``malloc`` in the whole process. Not checked on Windows, where the extension
  has no symbol table.
- Only Python's symbols may be left for the process to provide. The linker
  accepts any missing symbol on Linux and macOS, and the extension then fails to
  load. On Windows the linker already checks this.
"""

import re
import subprocess
import sys
import sysconfig


def run(*args):
    return subprocess.run(
        args, check=True, capture_output=True, text=True).stdout


def nm(*args):
    if sys.platform == 'darwin':
        # Otherwise nm only reads this machine's half of a universal file.
        args = ('-arch', 'all') + args
    return run('nm', *args)


def exported(path):
    if sys.platform == 'win32':
        table = run('dumpbin', '/nologo', '/exports', path)
        # ordinal, hint, address, name
        return re.findall(r'^ +\d+ +[0-9A-F]+ +[0-9A-F]{8} (\S+)', table, re.M)
    if sys.platform == 'darwin':
        table = nm('-gU', path)
    else:
        table = nm('-D', '--defined-only', path)
    names = {line.split()[-1] for line in table.splitlines() if line.strip()}
    # For a universal file, nm also prints a header line for each half.
    return sorted(n for n in names if not n.endswith(':'))


def check(path):
    init = '_PyInit__skia' if sys.platform == 'darwin' else 'PyInit__skia'
    problems = []

    names = exported(path)
    if names != [init]:
        problems.append('exports {} instead of only {}'.format(names, init))

    if sys.platform != 'win32' and 'allocator_shim' in nm(path):
        problems.append('contains allocator_shim')

    if sys.platform == 'darwin':
        missing = re.findall(
            r'external (\S+) \(dynamically looked up\)', nm('-mu', path))
    elif sys.platform == 'win32':
        missing = []
    else:
        # The system's libraries give their symbols a version, after an @.
        # Weak symbols (w) may stay undefined.
        missing = re.findall(r'^ +U ([^@\s]+)$', nm('-D', path), re.M)
    missing = sorted({n for n in missing if not re.match('_*Py', n)})
    if missing:
        problems.append('has undefined symbols: {}'.format(missing))

    return problems


if __name__ == '__main__':
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = 'kivy/lib/skia/_skia' + sysconfig.get_config_var('EXT_SUFFIX')
    problems = check(path)
    for problem in problems:
        print('{} {}'.format(path, problem))
    if problems:
        sys.exit(1)
    print('{}: OK'.format(path))
