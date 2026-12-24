"""Safe, reversible fixes backed by a JSON backup file."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .models import FixResult, RevertResult
from .probes import Probe, ProbeError, dedupe_path_entries, env_delete, env_get, env_set


class BackupError(ValueError):
    """Raised when a backup file is missing, unreadable, or malformed."""


class RevertError(RuntimeError):
    """Raised when restoring a change fails."""

    def __init__(self, target: str, error: str) -> None:
        super().__init__(f"{target}: {error}")
        self.target = target
        self.error = error


@dataclass
class Change:
    """One reversible modification: a user env var or a global Git key."""

    kind: str  # "env" | "git"
    target: str
    had_value: bool
    old_value: str | None
    new_value: str | None
    reg_type: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "had_value": self.had_value,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "reg_type": self.reg_type,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Change:
        kind = data.get("kind")
        target = data.get("target")
        if kind not in ("env", "git") or not isinstance(target, str) or not target:
            raise ValueError("invalid change entry")
        old_value = data.get("old_value")
        new_value = data.get("new_value")
        if old_value is not None and not isinstance(old_value, str):
            raise ValueError("invalid old_value")
        if new_value is not None and not isinstance(new_value, str):
            raise ValueError("invalid new_value")
        reg_type = data.get("reg_type")
        if reg_type is not None and (isinstance(reg_type, bool) or reg_type not in (1, 2)):
            raise ValueError("invalid reg_type")
        return cls(
            kind=kind,
            target=target,
            had_value=bool(data.get("had_value", False)),
            old_value=old_value,
            new_value=new_value,
            reg_type=reg_type,
        )


# Fix ID -> message code describing the change (see i18n).
FIX_DESC_CODES: dict[str, str] = {
    "python_utf8": "fixdesc_python_utf8",
    "user_path_dedupe": "fixdesc_user_path_dedupe",
    "git_longpaths": "fixdesc_git_longpaths",
    "git_quotepath": "fixdesc_git_quotepath",
}

# Only changes produced by envcheckup fixes may be restored from a backup file.
ALLOWED_REVERT_TARGETS: dict[str, frozenset[str]] = {
    "env": frozenset({"pythonutf8", "path"}),
    "git": frozenset({"core.longpaths", "core.quotepath"}),
}


def default_backup_dir(home: Path) -> Path:
    """Return the directory where backups are stored."""
    return home / ".envcheckup" / "backups"


def _clean(error: Any) -> str:
    text = " ".join(str(error).split())
    return (text[:157] + "...") if len(text) > 160 else (text or "unknown error")


def write_backup(backup_dir: Path, changes: list[Change]) -> Path:
    """Write a new timestamped backup file and return its path."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    path = backup_dir / f"envcheckup-{stamp}.json"
    counter = 1
    while path.exists():
        path = backup_dir / f"envcheckup-{stamp}-{counter}.json"
        counter += 1
    _write_payload(path, changes)
    return path


def _write_payload(path: Path, changes: list[Change]) -> None:
    payload = {
        "schema": 1,
        "tool": "envcheckup",
        "version": __version__,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": sys.platform,
        "changes": [change.to_dict() for change in changes],
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    with contextlib.suppress(OSError):
        os.chmod(path, 0o600)


def latest_backup(backup_dir: Path) -> Path | None:
    """Return the most recent backup file in *backup_dir*, if any."""
    if not backup_dir.is_dir():
        return None
    candidates = list(backup_dir.glob("envcheckup-*.json"))
    if not candidates:
        return None

    def sort_key(path: Path) -> tuple[int, str]:
        try:
            return path.stat().st_mtime_ns, path.name
        except OSError:
            return 0, path.name

    return max(candidates, key=sort_key)


def load_backup(path: Path) -> list[Change]:
    """Read and validate a backup file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BackupError(str(exc)) from exc
    except json.JSONDecodeError as exc:
        raise BackupError(f"invalid JSON: {exc.msg}") from exc
    if (
        not isinstance(raw, dict)
        or raw.get("tool") != "envcheckup"
        or not isinstance(raw.get("changes"), list)
    ):
        raise BackupError("missing envcheckup backup fields")
    changes: list[Change] = []
    for item in raw["changes"]:
        if not isinstance(item, dict):
            raise BackupError("change entry is not an object")
        try:
            changes.append(Change.from_dict(item))
        except (TypeError, ValueError) as exc:
            raise BackupError(str(exc)) from exc
    return changes


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------


def _plan_fix(fix_id: str, probe: Probe) -> tuple[list[Change], dict[str, Any]]:
    """Return ``(changes, description_params)`` for *fix_id* (empty if nothing to do)."""
    if fix_id == "python_utf8":
        old = probe.read_user_env("PYTHONUTF8")
        # CPython only accepts exactly "1" or "0"; anything else aborts startup.
        if old == "1":
            return [], {}
        return [Change("env", "PYTHONUTF8", old is not None, old, "1")], {}

    if fix_id == "user_path_dedupe":
        if not probe.is_windows:
            return [], {}
        entry = probe.read_user_path_entry()
        if entry is None:
            return [], {}
        old_value, reg_type = entry
        kept, removed = dedupe_path_entries(old_value.split(";"), probe.env, probe.platform)
        if removed == 0:
            return [], {}
        return (
            [Change("env", "Path", True, old_value, ";".join(kept), reg_type)],
            {"count": removed},
        )

    if fix_id == "git_longpaths":
        if not probe.which("git"):
            return [], {}
        old = probe.git_config_get("core.longpaths")
        if old is not None and old.strip().lower() == "true":
            return [], {}
        return [Change("git", "core.longpaths", old is not None, old, "true")], {}

    if fix_id == "git_quotepath":
        if not probe.which("git"):
            return [], {}
        old = probe.git_config_get("core.quotepath")
        if old is not None and old.strip().lower() == "false":
            return [], {}
        return [Change("git", "core.quotepath", old is not None, old, "false")], {}

    return [], {}


# ---------------------------------------------------------------------------
# Applying and restoring
# ---------------------------------------------------------------------------


def _replace_in_effective_path(probe: Probe, old: str, new: str) -> None:
    current = env_get(probe.env, "PATH")
    if current is None:
        return
    if old and current.endswith(old):
        env_set(probe.env, "PATH", current[: len(current) - len(old)] + new)
    elif old and old in current:
        env_set(probe.env, "PATH", current.replace(old, new, 1))


def _update_probe_after_change(probe: Probe, change: Change) -> None:
    """Keep the in-memory probe in sync so a re-check reflects the applied fix."""
    if change.kind == "env":
        if change.target.lower() == "path":
            _replace_in_effective_path(probe, change.old_value or "", change.new_value or "")
        else:
            env_set(probe.env, change.target, change.new_value or "")
    # Git changes are already reflected by Probe.set_git_config_global.


def apply_change(probe: Probe, change: Change) -> None:
    """Apply one change to the real system."""
    if change.kind == "env":
        probe.write_user_env(change.target, change.new_value or "", change.reg_type)
    elif change.kind == "git":
        probe.set_git_config_global(change.target, change.new_value or "")
    else:
        raise ProbeError(f"unknown change kind: {change.kind}")
    _update_probe_after_change(probe, change)


def restore_change(probe: Probe, change: Change) -> RevertResult:
    """Undo one change, restoring the previous value or deleting a new one."""
    if change.kind == "env":
        if change.had_value:
            probe.write_user_env(change.target, change.old_value or "", change.reg_type)
            if change.target.lower() != "path":
                env_set(probe.env, change.target, change.old_value or "")
            action = "restored"
        else:
            probe.delete_user_env(change.target)
            if change.target.lower() != "path":
                env_delete(probe.env, change.target)
            action = "removed"
        return RevertResult("env", change.target, action)
    if change.kind == "git":
        if change.had_value:
            probe.set_git_config_global(change.target, change.old_value or "")
            action = "restored"
        else:
            probe.unset_git_config_global(change.target)
            action = "removed"
        return RevertResult("git", change.target, action)
    raise ProbeError(f"unknown change kind: {change.kind}")


def _validate_revert_changes(changes: list[Change]) -> None:
    """Reject backup entries that envcheckup would never produce."""
    for change in changes:
        allowed = ALLOWED_REVERT_TARGETS.get(change.kind, frozenset())
        if change.target.lower() not in allowed:
            raise BackupError(f"unsupported change target: {change.kind}:{change.target}")


def revert_from_file(probe: Probe, path: Path) -> list[RevertResult]:
    """Restore every change listed in the backup at *path*."""
    changes = load_backup(path)
    _validate_revert_changes(changes)
    results: list[RevertResult] = []
    for change in changes:
        try:
            results.append(restore_change(probe, change))
        except Exception as exc:
            raise RevertError(change.target, _clean(exc)) from exc
    return results


class FixEngine:
    """Plan, back up, and apply safe fixes; roll back automatically on failure."""

    def __init__(self, probe: Probe, backup_dir: Path | None = None, dry_run: bool = False) -> None:
        self.probe = probe
        self.backup_dir = backup_dir or default_backup_dir(probe.home)
        self.dry_run = dry_run

    def apply(self, fix_ids: list[str]) -> tuple[list[FixResult], Path | None]:
        """Apply fixes for *fix_ids*; returns results and the backup file (if any)."""
        selected: list[str] = []
        for fix_id in fix_ids:
            if fix_id and fix_id not in selected and fix_id in FIX_DESC_CODES:
                selected.append(fix_id)
        if not selected:
            return [], None

        results: list[FixResult] = []
        plans: list[tuple[str, list[Change], dict[str, Any]]] = []
        for fix_id in selected:
            desc_code = FIX_DESC_CODES[fix_id]
            try:
                changes, desc_params = _plan_fix(fix_id, self.probe)
            except Exception as exc:
                results.append(
                    FixResult(
                        fix_id,
                        "fix_failed",
                        {"desc_code": desc_code, "desc_params": {}, "error": _clean(exc)},
                        "failed",
                        _clean(exc),
                    )
                )
                continue
            if not changes:
                results.append(
                    FixResult(
                        fix_id,
                        "fix_skipped",
                        {"desc_code": desc_code, "desc_params": {"count": 0, **desc_params}},
                        "skipped",
                    )
                )
                continue
            plans.append((fix_id, changes, desc_params))

        if not plans:
            return results, None

        if self.dry_run:
            for fix_id, _changes, desc_params in plans:
                results.append(
                    FixResult(
                        fix_id,
                        "fix_planned",
                        {
                            "desc_code": FIX_DESC_CODES[fix_id],
                            "desc_params": {"count": 0, **desc_params},
                        },
                        "planned",
                    )
                )
            return results, None

        all_changes = [change for _fix_id, changes, _params in plans for change in changes]
        try:
            backup_path: Path | None = write_backup(self.backup_dir, all_changes)
        except OSError as exc:
            error = _clean(exc)
            for fix_id, _changes, desc_params in plans:
                results.append(
                    FixResult(
                        fix_id,
                        "fix_failed",
                        {
                            "desc_code": FIX_DESC_CODES[fix_id],
                            "desc_params": {"count": 0, **desc_params},
                            "error": error,
                        },
                        "failed",
                        error,
                    )
                )
            return results, None

        applied: list[Change] = []
        failed = False
        for fix_id, changes, desc_params in plans:
            desc_code = FIX_DESC_CODES[fix_id]
            error: str | None = None
            for change in changes:
                try:
                    apply_change(self.probe, change)
                    applied.append(change)
                except Exception as exc:  # keep applying the remaining independent fixes
                    error = _clean(exc)
                    break
            if error is None:
                results.append(
                    FixResult(
                        fix_id,
                        "fix_applied",
                        {
                            "desc_code": desc_code,
                            "desc_params": {"count": 0, **desc_params},
                        },
                        "applied",
                    )
                )
            else:
                failed = True
                results.append(
                    FixResult(
                        fix_id,
                        "fix_failed",
                        {
                            "desc_code": desc_code,
                            "desc_params": {"count": 0, **desc_params},
                            "error": error,
                        },
                        "failed",
                        error,
                    )
                )

        # Keep the backup limited to changes that really happened.
        if failed:
            if applied:
                with contextlib.suppress(OSError):
                    _write_payload(backup_path, applied)
            else:
                with contextlib.suppress(OSError):
                    backup_path.unlink()
                backup_path = None
        return results, backup_path
