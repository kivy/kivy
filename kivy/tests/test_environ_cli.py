# coding=utf-8

from os import environ
import shlex
import subprocess
import sys

import pytest

ENV_NAME = "KIVY_NO_ARGS"
KIVY_ENVS_TO_EXCLUDE = ("KIVY_UNITTEST", "KIVY_PACKAGING")

EXPECTED_STR = "Kivy Usage"

TRUTHY = {"true", "1", "yes"}
FALSY = {"false", "0", "no", "anything-else"}

SAMPLE_VALUES = {*TRUTHY, *FALSY}


def _patch_env(*filtered_keys, **kw):
    env = {k: v for k, v in environ.items() if k not in filtered_keys}
    env.update(kw)
    return env


def _kivy_subproces_import(env):
    return subprocess.run(
        [sys.executable, "-c", "import kivy", "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    ).stdout.decode("utf8")


@pytest.mark.parametrize("value", SAMPLE_VALUES)
def test_env_exist(value):
    env = _patch_env(*KIVY_ENVS_TO_EXCLUDE, **{ENV_NAME: value})
    stdout = _kivy_subproces_import(env)

    if value in TRUTHY:
        assert EXPECTED_STR not in stdout
    else:
        assert EXPECTED_STR in stdout


def test_env_not_exist():
    env = _patch_env(ENV_NAME, *KIVY_ENVS_TO_EXCLUDE)
    stdout = _kivy_subproces_import(env)
    assert EXPECTED_STR in stdout


# Kernel arguments: Jupyter passes ``-f <file>``, VS Code ``--f=<file>``
KERNEL_ARGS = (["-f", "kernel-1.json"], ["--f=kernel-1.json"])
KERNEL_LAUNCHER = "/site-packages/ipykernel_launcher.py"


def _kivy_import_config(argv, tmp_path, ipykernel_loaded=False):
    """Import Kivy with ``sys.argv`` set to ``argv`` and print its config."""
    code = (
        "import sys, types\n"
        "sys.argv = {!r}\n"
        "if {}:\n"
        "    sys.modules['ipykernel'] = types.ModuleType('ipykernel')\n"
        "import kivy\n"
        "from kivy.config import Config\n"
        "print('fullscreen=' + Config.get('graphics', 'fullscreen'))\n"
        "print('width=' + Config.get('graphics', 'width'))\n"
    ).format(argv, ipykernel_loaded)
    env = _patch_env(ENV_NAME, *KIVY_ENVS_TO_EXCLUDE, KIVY_HOME=str(tmp_path))
    return subprocess.run(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )


@pytest.mark.parametrize("args", KERNEL_ARGS, ids=["jupyter", "vscode"])
def test_kernel_args_ignored(args, tmp_path):
    result = _kivy_import_config([KERNEL_LAUNCHER, *args], tmp_path)
    stdout = result.stdout.decode("utf8")
    assert result.returncode == 0
    assert EXPECTED_STR not in stdout
    assert "fullscreen=0" in stdout


def test_args_parsed_with_ipykernel_loaded(tmp_path):
    # ``%run main.py --size=800x600`` in a kernel, or an app that imports
    # ipykernel itself: sys.argv[0] is the script, so its options apply
    result = _kivy_import_config(
        ["main.py", "-f", "--size=800x600"], tmp_path, ipykernel_loaded=True)
    stdout = result.stdout.decode("utf8")
    assert result.returncode == 0
    assert "fullscreen=1" in stdout
    assert "width=800" in stdout
