"""Shared test helpers (standard library only)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from envcheckup.probes import Probe  # noqa: E402


class MemoryStore:
    """In-memory stand-in for the per-user environment store (HKCU\\Environment)."""

    def __init__(self, values: dict[str, tuple[str, int]] | None = None) -> None:
        self.values: dict[str, tuple[str, int]] = dict(values or {})
        self.writes: list[tuple[str, str, int | None]] = []
        self.deletes: list[str] = []

    def read(self, name: str) -> tuple[str, int] | None:
        return self.values.get(name)

    def write(self, name: str, value: str, reg_type: int | None = None) -> None:
        self.writes.append((name, value, reg_type))
        self.values[name] = (value, reg_type if reg_type is not None else 1)

    def delete(self, name: str) -> None:
        self.deletes.append(name)
        self.values.pop(name, None)


class FakeGit:
    """Fake ``git config --global`` backed by a dictionary."""

    def __init__(
        self,
        initial: dict[str, str] | None = None,
        fail_keys: set[str] | None = None,
    ) -> None:
        self.values: dict[str, str] = dict(initial or {})
        self.fail_keys = set(fail_keys or set())
        self.calls: list[list[str]] = []

    def runner(self, cmd: list[str], timeout: int = 5) -> Any:
        self.calls.append(list(cmd))
        if len(cmd) >= 4 and cmd[:3] == ["git", "config", "--global"]:
            if cmd[3] == "--get" and len(cmd) >= 5:
                key = cmd[4]
                value = self.values.get(key)
                return SimpleNamespace(
                    returncode=0 if value is not None else 1,
                    stdout=(value + "\n") if value is not None else "",
                    stderr="",
                )
            if cmd[3] == "--unset" and len(cmd) >= 5:
                key = cmd[4]
                if key in self.fail_keys:
                    return SimpleNamespace(returncode=1, stdout="", stderr="permission denied\n")
                existed = key in self.values
                self.values.pop(key, None)
                return SimpleNamespace(returncode=0 if existed else 5, stdout="", stderr="")
            if len(cmd) >= 5:
                key, value = cmd[3], cmd[4]
                if key in self.fail_keys:
                    return SimpleNamespace(returncode=1, stdout="", stderr="permission denied\n")
                self.values[key] = value
                return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="unsupported command\n")


def make_probe(
    tmp_path: Path,
    *,
    platform_name: str = "win32",
    env: dict[str, str] | None = None,
    store: Any = None,
    git: FakeGit | None = None,
    which_names: set[str] | None = None,
) -> Probe:
    """Build a Probe with fake home, fake registry store, and fake PATH lookups."""
    base_env = {"PATH": ""}
    if env:
        base_env.update(env)
    probe = Probe(
        env=base_env,
        home=tmp_path,
        platform_name=platform_name,
        user_store=store,
        runner=git.runner if git is not None else None,
    )
    names = set(which_names or set())
    probe.which = lambda name: f"/fake/{name}" if name in names else None  # type: ignore[method-assign]
    return probe
