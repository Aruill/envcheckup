"""Text and JSON rendering for reports, fixes, and reverts."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, TextIO

from . import __version__, i18n
from .models import CHECK_IDS, Finding, FixResult, RevertResult, fixable_count, summarize

_ANSI = {
    "reset": "\x1b[0m",
    "dim": "\x1b[2m",
    "green": "\x1b[32m",
    "yellow": "\x1b[33m",
    "red": "\x1b[31m",
    "cyan": "\x1b[36m",
}
_SEVERITY_KEYS = {
    "ok": "ui_sev_ok",
    "info": "ui_sev_info",
    "warn": "ui_sev_warn",
    "fail": "ui_sev_fail",
}
_SEVERITY_COLORS = {"ok": "green", "info": "cyan", "warn": "yellow", "fail": "red"}
_STATUS_COLORS = {"applied": "green", "planned": "cyan", "skipped": "dim", "failed": "red"}
_HINT_INDENT = " " * 19


def _paint(text: str, color_key: str | None, color: bool) -> str:
    if not color or not color_key:
        return text
    return f"{_ANSI[color_key]}{text}{_ANSI['reset']}"


def sanitize_text(text: str) -> str:
    """Replace C0/C1 control characters so untrusted values cannot inject terminal escapes."""
    if not any(ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in text):
        return text
    return "".join(" " if (ord(ch) < 32 or 127 <= ord(ch) <= 159) else ch for ch in text)


def _enable_windows_vt() -> bool:
    """Turn on ANSI escape processing for the current Windows console."""
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel32.GetStdHandle.restype = wintypes.HANDLE
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL
        handle = kernel32.GetStdHandle(-11)
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def should_color(stream: TextIO, no_color: bool) -> bool:
    """Decide whether ANSI colors should be used for *stream*."""
    if no_color or os.environ.get("NO_COLOR") is not None:
        return False
    try:
        if not stream.isatty():
            return False
    except Exception:
        return False
    if sys.platform == "win32":
        return _enable_windows_vt()
    return True


def fix_description(result: FixResult, lang: str) -> str:
    """Resolve the localized description of a fix result."""
    code = result.params.get("desc_code")
    if not code:
        return result.fix_id
    desc_params = dict(result.params.get("desc_params") or {})
    desc_params.setdefault("count", 0)
    return i18n.message(str(code), lang, desc_params)[0]


def fix_line(result: FixResult, lang: str) -> tuple[str, str | None]:
    """Return the localized ``(title, hint)`` line for a fix result."""
    desc = fix_description(result, lang)
    return i18n.message(
        result.code,
        lang,
        {"desc": desc, "error": result.error or "unknown error"},
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Findings + context
# ---------------------------------------------------------------------------


def _fixed_section(
    fix_results: list[FixResult],
    backup_path: Any,
    dry_run: bool,
    lang: str,
    color: bool,
) -> list[str]:
    lines: list[str] = []
    header_key = "ui_fixes_header_dry" if dry_run else "ui_fixes_header"
    lines.append(i18n.ui(header_key, lang))
    if not fix_results:
        lines.append("  " + i18n.ui("ui_nothing_to_fix", lang))
    for result in fix_results:
        title, hint = fix_line(result, lang)
        title = sanitize_text(title)
        label = f"[{i18n.ui('ui_status_' + result.status, lang)}]"
        lines.append(f"  {_paint(label, _STATUS_COLORS.get(result.status), color)} {title}")
        if hint and result.status == "failed":
            prefix = i18n.ui("ui_hint_prefix", lang)
            lines.append(_HINT_INDENT + _paint(prefix + sanitize_text(hint), "dim", color))
    if dry_run:
        lines.append("  " + i18n.ui("ui_dry_run", lang))
    elif backup_path is not None:
        lines.append("  " + i18n.ui("ui_backup_saved", lang, path=sanitize_text(str(backup_path))))
    return lines


def render_text(
    findings: list[Finding],
    context: dict[str, str],
    lang: str,
    color: bool = False,
    fix_results: list[FixResult] | None = None,
    backup_path: Any = None,
    dry_run: bool = False,
    fix_attempted: bool = False,
) -> str:
    """Render the human-readable report."""
    lines: list[str] = [
        f"envcheckup {__version__} | {i18n.ui('ui_tagline', lang)}",
        (
            f"{i18n.ui('ui_os', lang)}: {sanitize_text(str(context.get('os', '')))} | "
            f"{i18n.ui('ui_python', lang)}: {sanitize_text(str(context.get('python', '')))} | "
            f"{i18n.ui('ui_terminal', lang)}: {sanitize_text(str(context.get('terminal', '')))}"
        ),
        "",
    ]

    for finding in findings:
        title, hint = i18n.message(finding.code, lang, finding.params)
        title = sanitize_text(title)
        hint = sanitize_text(hint) if hint else None
        label = "[" + i18n.ui(_SEVERITY_KEYS.get(finding.severity, "ui_sev_info"), lang) + "]"
        severity = _paint(label, _SEVERITY_COLORS.get(finding.severity), color)
        check = _paint(f"{finding.check:<8}", "dim", color)
        fixable_tag = (
            " " + _paint("[" + i18n.ui("ui_fixable", lang) + "]", "cyan", color)
            if finding.fix_id
            else ""
        )
        lines.append(f"  {severity} {check}  {title}{fixable_tag}")
        if hint:
            prefix = i18n.ui("ui_hint_prefix", lang)
            lines.append(_HINT_INDENT + _paint(prefix + hint, "dim", color))

    if fix_results is not None:
        lines.append("")
        lines.extend(_fixed_section(fix_results, backup_path, dry_run, lang, color))

    counts = summarize(findings)
    summary = i18n.ui(
        "ui_summary",
        lang,
        ok=counts["ok"],
        info=counts["info"],
        warn=counts["warn"],
        fail=counts["fail"],
    )
    fixable = fixable_count(findings)
    if fixable:
        summary += " | " + i18n.ui("ui_fixable_count", lang, n=fixable)
    lines.append("")
    lines.append(summary)
    if fixable and not fix_attempted:
        lines.append(i18n.ui("ui_fix_hint", lang))
    return "\n".join(lines) + "\n"


def render_json(
    findings: list[Finding],
    context: dict[str, str],
    lang: str,
    fix_results: list[FixResult] | None = None,
    backup_path: Any = None,
    dry_run: bool = False,
    fix_attempted: bool = False,
) -> str:
    """Render the machine-readable JSON report."""
    counts = summarize(findings)
    findings_json = []
    for finding in findings:
        title, hint = i18n.message(finding.code, lang, finding.params)
        findings_json.append(
            {
                "check": finding.check,
                "severity": finding.severity,
                "code": finding.code,
                "title": title,
                "hint": hint,
                "fixable": bool(finding.fix_id),
                "fix_id": finding.fix_id,
            }
        )
    fixes_json = []
    for result in fix_results or []:
        fixes_json.append(
            {
                "fix_id": result.fix_id,
                "status": result.status,
                "description": fix_description(result, lang),
                "error": result.error,
            }
        )
    data = {
        "tool": "envcheckup",
        "version": __version__,
        "generated_at": _utc_now(),
        "language": lang,
        "context": {
            "os": context.get("os", ""),
            "python": context.get("python", ""),
            "terminal": context.get("terminal", ""),
        },
        "summary": {
            "ok": counts["ok"],
            "info": counts["info"],
            "warn": counts["warn"],
            "fail": counts["fail"],
            "fixable": fixable_count(findings),
        },
        "findings": findings_json,
        "fixes": fixes_json,
        "backup": str(backup_path) if backup_path else None,
        "dry_run": bool(dry_run),
        "fix_attempted": bool(fix_attempted),
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------
# Revert output
# ---------------------------------------------------------------------------


def render_revert_text(
    results: list[RevertResult], path: Any, lang: str, color: bool = False
) -> str:
    lines = [i18n.ui("ui_revert_header", lang, path=sanitize_text(str(path)))]
    for result in results:
        action = i18n.ui(
            "ui_action_restored" if result.action == "restored" else "ui_action_removed", lang
        )
        kind = i18n.ui("ui_kind_env" if result.kind == "env" else "ui_kind_git", lang)
        lines.append(
            f"  {_paint('[' + action + ']', 'green' if result.action == 'restored' else 'cyan', color)} {kind} {sanitize_text(result.target)}"
        )
    lines.append(i18n.ui("ui_restored_count", lang, count=len(results)))
    return "\n".join(lines) + "\n"


def render_revert_json(results: list[RevertResult], path: Any, lang: str) -> str:
    data = {
        "tool": "envcheckup",
        "version": __version__,
        "language": lang,
        "reverted_from": str(path),
        "restored": [
            {"kind": result.kind, "target": result.target, "action": result.action}
            for result in results
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------
# --list-checks output
# ---------------------------------------------------------------------------


def render_checks_text(lang: str) -> str:
    lines = [i18n.ui("ui_list_checks_header", lang)]
    width = max(len(check_id) for check_id in CHECK_IDS)
    for check_id in CHECK_IDS:
        title, description = i18n.check_info(check_id, lang)
        lines.append(f"  {check_id:<{width}}  {title} - {description}")
    return "\n".join(lines) + "\n"


def render_checks_json(lang: str) -> str:
    items = []
    for check_id in CHECK_IDS:
        title, description = i18n.check_info(check_id, lang)
        items.append({"id": check_id, "title": title, "description": description})
    return json.dumps(items, ensure_ascii=False, indent=2) + "\n"
