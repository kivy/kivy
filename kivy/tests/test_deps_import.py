import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize('bad_name', ('missing_spec', 'missing_loader'))
def test_kivy_import_skips_missing_spec_and_loader(tmp_path, bad_name):
    '''A dep package whose importer returns None from find_spec() or a spec
    without a loader should log a warning and be skipped instead of raising
    AttributeError during import kivy (#8255).'''
    import kivy

    deps = tmp_path / 'kivy_deps'
    deps.mkdir()
    (deps / '__init__.py').write_text('')
    for name in (bad_name, 'good_dep'):
        sub = deps / name
        sub.mkdir()
        body = (
            "import os\nos.environ['GOOD_DEP'] = '1'\n"
            if name == 'good_dep'
            else "raise RuntimeError('should not be imported')\n"
        )
        (sub / '__init__.py').write_text(body)

    script = """
import importlib.machinery
import os
import pkgutil


class _FixedSpecImporter:
    def __init__(self, spec):
        self._spec = spec

    def find_spec(self, fullname, path=None, target=None):
        return self._spec


_orig_iter_modules = pkgutil.iter_modules


def _wrapped_iter_modules(path=None, prefix=''):
    for importer, name, ispkg in _orig_iter_modules(path, prefix):
        if name == 'missing_spec':
            yield _FixedSpecImporter(None), name, ispkg
        elif name == 'missing_loader':
            spec = importlib.machinery.ModuleSpec(name, loader=None)
            yield _FixedSpecImporter(spec), name, ispkg
        else:
            yield importer, name, ispkg


pkgutil.iter_modules = _wrapped_iter_modules
import kivy  # noqa: F401
print('GOOD_DEP', os.environ.get('GOOD_DEP'))
"""
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(
        [str(tmp_path), os.path.dirname(os.path.dirname(kivy.__file__))]
    )
    env.update(
        KIVY_NO_ARGS='1',
        KIVY_NO_FILELOG='1',
        KIVY_HOME=str(tmp_path / 'home'),
    )
    env.pop('GOOD_DEP', None)

    out = subprocess.run(
        [sys.executable, '-c', script],
        env=env,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stderr
    assert 'GOOD_DEP 1' in out.stdout
    log = out.stdout + out.stderr
    assert f'Error importing dependency "kivy_deps.{bad_name}"' in log


@pytest.mark.parametrize('package_name', ('old_deps', 'kivy_deps'))
def test_pyinstaller_add_dep_paths_skips_missing_spec_and_loader(
    tmp_path, monkeypatch, caplog, package_name
):
    '''add_dep_paths() skips dep packages whose find_spec() returns None or
    a spec without a loader and still adds paths from later deps (#8255).'''
    import importlib.machinery
    import logging
    import pkgutil
    import types

    pyinstaller_hooks = pytest.importorskip(
        'kivy.tools.packaging.pyinstaller_hooks'
    )

    deps_dir = tmp_path / 'fake_deps'
    deps_dir.mkdir()
    good_bin = str(tmp_path / 'good_bin')
    for name in ('missing_spec', 'missing_loader', 'good_dep'):
        sub = deps_dir / name
        sub.mkdir()
        body = (
            f'dep_bins = [{good_bin!r}]\n'
            if name == 'good_dep'
            else "raise RuntimeError('should not be imported')\n"
        )
        (sub / '__init__.py').write_text(body)

    fake_pkg = types.ModuleType(package_name)
    fake_pkg.__path__ = [str(deps_dir)]

    class _FixedSpecImporter:
        def __init__(self, spec):
            self._spec = spec

        def find_spec(self, fullname, path=None, target=None):
            return self._spec

    orig_iter_modules = pkgutil.iter_modules

    def _wrapped_iter_modules(path=None, prefix=''):
        for importer, name, ispkg in orig_iter_modules(path, prefix):
            if name == 'missing_spec':
                yield _FixedSpecImporter(None), name, ispkg
            elif name == 'missing_loader':
                spec = importlib.machinery.ModuleSpec(name, loader=None)
                yield _FixedSpecImporter(spec), name, ispkg
            else:
                yield importer, name, ispkg

    other_name = 'kivy_deps' if package_name == 'old_deps' else 'old_deps'
    monkeypatch.setattr(pyinstaller_hooks, package_name, fake_pkg)
    monkeypatch.setattr(pyinstaller_hooks, other_name, None)
    monkeypatch.setattr(pkgutil, 'iter_modules', _wrapped_iter_modules)
    monkeypatch.setattr(sys, 'path', list(sys.path))

    with caplog.at_level(logging.WARNING):
        pyinstaller_hooks.add_dep_paths()

    assert good_bin in sys.path
    assert 'missing_spec' in caplog.text
    assert 'missing_loader' in caplog.text
