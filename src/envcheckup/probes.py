"""Low-level system probes used by checks and fixes.

Everything that touches the operating system lives here so checks can be
tested with lightweight fakes (a custom ``runner``, ``which`` or ``user_store``).
"""

from __future__ import annotations

import ntpath
import os
import platform as platform_module
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

VersionTuple = tuple[int, ...]

_AUTO = object()
_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
_ENV_KEY = "Environment"


class ProbeError(RuntimeError):
    """Raised when a write operation (Git config or user environment) fails."""


def env_get(env: Mapping[str, str], name: str) -> str | None:
    """Look up an environment variable case-insensitively."""
    if name in env:
        return env[name]
    lowered = name.lower()
    for key, value in env.items():
        if key.lower() == lowered:
            return value
    return None


def env_set(env: dict[str, str], name: str, value: str) -> None:
    """Set *name* in *env*, keeping existing key casing when possible."""
    for key in list(env):
        if key.lower() == name.lower():
            env[key] = value
            return
    env[name] = value


def env_delete(env: dict[str, str], name: str) -> None:
    """Delete *name* from *env* regardless of casing."""
    for key in [k for k in env if k.lower() == name.lower()]:
        del env[key]


def expand_vars(value: str, env: Mapping[str, str]) -> str:
    """Expand ``%VAR%`` and ``$VAR`` / ``${VAR}`` references using *env*."""

    def repl_percent(match: re.Match[str]) -> str:
        return env_get(env, match.group(1)) or match.group(0)

    def repl_dollar(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2)
        return env_get(env, name) or match.group(0)

    result = re.sub(r"%([^%]+)%", repl_percent, value)
    return re.sub(r"\$\{([^}]+)\}|\$([A-Za-z_][A-Za-z0-9_]*)", repl_dollar, result)


def parse_version(text: str | None) -> VersionTuple | None:
    """Extract the first ``major.minor[.patch]`` version from *text*."""
    if not text:
        return None
    match = _VERSION_RE.search(text)
    if not match:
        return None
    return tuple(int(part) for part in match.groups() if part is not None)


def version_str(version: VersionTuple | None) -> str:
    """Render a parsed version tuple as ``a.b.c``."""
    return ".".join(str(part) for part in version) if version else "unknown"


def _path_module(platform_name: str) -> Any:
    return ntpath if platform_name == "win32" else posixpath


def normalize_path_entry(entry: str, env: Mapping[str, str], platform_name: str) -> str:
    """Return a comparison key for a PATH entry (empty string for empty entries)."""
    cleaned = entry.strip().strip('"').strip()
    if not cleaned:
        return ""
    expanded = expand_vars(cleaned, env)
    norm = _path_module(platform_name).normpath(expanded)
    if platform_name == "win32":
        norm = norm.lower()
    return norm


def dedupe_path_entries(
    entries: list[str], env: Mapping[str, str], platform_name: str
) -> tuple[list[str], int]:
    """Drop empty and duplicate PATH entries, preserving order and original text."""
    kept: list[str] = []
    seen: set[str] = set()
    removed = 0
    for raw in entries:
        key = normalize_path_entry(raw, env, platform_name)
        if not key:
            removed += 1
            continue
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        kept.append(raw)
    return kept, removed


def _broadcast_environment_change() -> None:
    """Tell Windows applications that environment variables changed (best effort)."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        send = user32.SendMessageTimeoutW
        send.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPCWSTR,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        send.restype = ctypes.c_size_t
        result = ctypes.c_size_t()
        send(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(result))
    except Exception:
        # Broadcasting is a convenience; failing to notify is never fatal.
        pass


class WindowsUserEnvStore:
    """Read and write per-user environment variables in ``HKCU\\Environment``."""

    def __init__(self, key_path: str = _ENV_KEY) -> None:
        self.key_path = key_path

    def read(self, name: str) -> tuple[str, int] | None:
        try:
            import winreg
        except ImportError:  # pragma: no cover - non-Windows
            return None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key_path) as key:
                value, reg_type = winreg.QueryValueEx(key, name)
        except OSError:
            return None
        return str(value), int(reg_type)

    def write(self, name: str, value: str, reg_type: int | None = None) -> None:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, name, 0, reg_type or winreg.REG_SZ, value)
        _broadcast_environment_change()

    def delete(self, name: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) == 2:
                return
            raise
        _broadcast_environment_change()


class Probe:
    """Collects OS facts and runs subprocesses.

    Tests can replace ``which``, ``run``, ``user_store`` or the individual
    probe methods without touching the real system.
    """

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        home: str | os.PathLike[str] | None = None,
        platform_name: str | None = None,
        user_store: Any = _AUTO,
        runner: Callable[[list[str], int], Any] | None = None,
    ) -> None:
        self.env: dict[str, str] = dict(os.environ if env is None else env)
        self.home = Path.home() if home is None else Path(home)
        self.platform = sys.platform if platform_name is None else platform_name
        if user_store is _AUTO:
            self.user_store = WindowsUserEnvStore() if self.platform == "win32" else None
        else:
            self.user_store = user_store
        self._runner = runner
        self._git_overrides: dict[str, str] = {}

    # -- basic properties --------------------------------------------------
    @property
    def is_windows(self) -> bool:
        return self.platform == "win32"

    @property
    def path_sep(self) -> str:
        return ";" if self.is_windows else ":"

    def os_label(self) -> str:
        return platform_module.platform()

    def python_label(self) -> str:
        return platform_module.python_version()

    def terminal_name(self) -> str:
        if env_get(self.env, "WT_SESSION"):
            return "Windows Terminal"
        for key in ("TERM_PROGRAM", "TERM"):
            value = env_get(self.env, key)
            if value and value.strip().lower() != "dumb":
                return value
        if self.is_windows:
            return "Windows console"
        shell = env_get(self.env, "SHELL")
        return Path(shell).name if shell else "unknown"

    # -- command execution -------------------------------------------------
    def which(self, name: str) -> str | None:
        return shutil.which(name, path=env_get(self.env, "PATH") or "")

    def run(self, cmd: list[str], timeout: int = 5) -> Any | None:
        """Run *cmd* and return a CompletedProcess-like object, or None on failure."""
        if self._runner is not None:
            try:
                return self._runner(cmd, timeout)
            except Exception:
                return None
        try:
            return subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def tool_version(self, commands: list[str]) -> tuple[VersionTuple, str] | None:
        """Try *commands* in order and return ``(version, command)`` for the first hit."""
        for name in commands:
            resolved = self.which(name)
            if not resolved:
                continue
            result = self.run([resolved, "--version"], timeout=8)
            if result is None or result.returncode != 0:
                continue
            text = f"{result.stdout or ''}\n{result.stderr or ''}"
            version = parse_version(text)
            if version is not None:
                return version, name
        return None

    # -- git ---------------------------------------------------------------
    def git_config_get(self, key: str) -> str | None:
        if key in self._git_overrides:
            return self._git_overrides[key]
        if not self.which("git"):
            return None
        result = self.run(["git", "config", "--global", "--get", key], timeout=6)
        if result is None or result.returncode != 0:
            return None
        value = (result.stdout or "").strip()
        return value or None

    def set_git_config_global(self, key: str, value: str) -> None:
        result = self.run(["git", "config", "--global", key, value], timeout=6)
        if result is None or result.returncode != 0:
            detail = (
                (getattr(result, "stderr", "") or "") if result else "git not available"
            ).strip()
            raise ProbeError(detail.splitlines()[0] if detail else "git config failed")
        self._git_overrides[key] = value

    def unset_git_config_global(self, key: str) -> None:
        result = self.run(["git", "config", "--global", "--unset", key], timeout=6)
        # git exits with 5 when the key is not set; treat that as success.
        if result is None or result.returncode not in (0, 5):
            detail = (
                (getattr(result, "stderr", "") or "") if result else "git not available"
            ).strip()
            raise ProbeError(detail.splitlines()[0] if detail else "git config --unset failed")
        self._git_overrides.pop(key, None)

    # -- per-user environment (Windows registry or injected store) ---------
    def read_user_env(self, name: str) -> str | None:
        if self.user_store is None:
            return None
        entry = self.user_store.read(name)
        return entry[0] if entry else None

    def read_user_path_entry(self) -> tuple[str, int] | None:
        if self.user_store is None:
            return None
        entry = self.user_store.read("Path")
        return (entry[0], int(entry[1])) if entry else None

    def write_user_env(self, name: str, value: str, reg_type: int | None = None) -> None:
        if self.user_store is None:
            raise ProbeError("no user environment store on this platform")
        self.user_store.write(name, value, reg_type)

    def delete_user_env(self, name: str) -> None:
        if self.user_store is None:
            raise ProbeError("no user environment store on this platform")
        self.user_store.delete(name)

    # -- Windows specific probes -------------------------------------------
    def console_output_cp(self) -> int | None:
        if not self.is_windows:
            return None
        try:
            import ctypes

            code_page = int(ctypes.windll.kernel32.GetConsoleOutputCP())
            return code_page or None
        except Exception:
            return None

    def system_acp(self) -> int | None:
        if not self.is_windows:
            return None
        try:
            import ctypes

            return int(ctypes.windll.kernel32.GetACP()) or None
        except Exception:
            return None

    def long_paths_enabled(self) -> bool | None:
        if not self.is_windows:
            return None
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\FileSystem",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "LongPathsEnabled")
            return bool(int(value))
        except Exception:
            return None

    def powershell_policy(self) -> str | None:
        if not self.is_windows:
            return None
        resolved = self.which("powershell")
        if not resolved:
            return None
        result = self.run(
            [resolved, "-NoProfile", "-NonInteractive", "-Command", "Get-ExecutionPolicy"],
            timeout=12,
        )
        if result is None or result.returncode != 0:
            return None
        lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
        return lines[-1] if lines else None
