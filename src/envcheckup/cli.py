"""Command line interface for envcheckup."""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path
from typing import Sequence, TextIO

from . import __version__, i18n
from .checks import run_checks
from .fixes import (
    BackupError,
    FixEngine,
    RevertError,
    default_backup_dir,
    latest_backup,
    revert_from_file,
)
from .models import CHECK_IDS, Finding, FixResult, summarize
from .probes import Probe
from .render import (
    render_checks_json,
    render_checks_text,
    render_json,
    render_revert_json,
    render_revert_text,
    render_text,
    sanitize_text,
    should_color,
)


class _UsageError(Exception):
    """Raised for invalid command line combinations; exits with code 2."""


def _prescan_lang(argv: Sequence[str]) -> str:
    """Find --lang before argparse runs so --help can be localized too."""
    value: str | None = None
    for index, item in enumerate(argv):
        if item == "--lang" and index + 1 < len(argv):
            value = argv[index + 1]
        elif item.startswith("--lang="):
            value = item.split("=", 1)[1]
    return i18n.normalize_lang(value)


def build_parser(lang: str) -> argparse.ArgumentParser:
    help_strings = i18n.help_text(lang)
    parser = argparse.ArgumentParser(
        prog="envcheckup",
        description=help_strings["description"],
        epilog=help_strings["epilog"],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"envcheckup {__version__}",
        help=help_strings["version"],
    )
    parser.add_argument("--lang", metavar="LANG", default=None, help=help_strings["lang"])
    parser.add_argument("--json", action="store_true", help=help_strings["json"])
    parser.add_argument("--only", metavar="IDS", help=help_strings["only"])
    parser.add_argument("--skip", metavar="IDS", help=help_strings["skip"])
    parser.add_argument("--list-checks", action="store_true", help=help_strings["list_checks"])
    parser.add_argument("--fix", action="store_true", help=help_strings["fix"])
    parser.add_argument("--dry-run", action="store_true", help=help_strings["dry_run"])
    parser.add_argument(
        "--revert", nargs="?", const="latest", metavar="PATH", help=help_strings["revert"]
    )
    parser.add_argument("--no-color", action="store_true", help=help_strings["no_color"])
    parser.add_argument("--strict", action="store_true", help=help_strings["strict"])
    return parser


def _write_stream(stream: TextIO, text: str) -> None:
    """Write *text* without crashing when the console encoding cannot represent it."""
    try:
        stream.write(text)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        data = text.encode(encoding, errors="replace")
        buffer = getattr(stream, "buffer", None)
        if buffer is not None:
            buffer.write(data)
        else:  # pragma: no cover - very unusual streams
            stream.write(text.encode("ascii", errors="replace").decode("ascii"))
    with contextlib.suppress(Exception):  # pragma: no cover - closed streams
        stream.flush()


def _error(message: str, code: int = 2) -> int:
    _write_stream(sys.stderr, f"envcheckup: error: {sanitize_text(message)}\n")
    return code


def _parse_selection(value: str | None) -> list[str] | None:
    if value is None:
        return None
    return [part.strip().lower() for part in value.split(",") if part.strip()]


def _select_checks(only: str | None, skip: str | None, lang: str) -> list[str]:
    only_list = _parse_selection(only)
    skip_list = _parse_selection(skip) or []
    for item in (only_list or []) + skip_list:
        if item not in CHECK_IDS:
            raise _UsageError(
                i18n.ui("err_unknown_check", lang, value=item, available=", ".join(CHECK_IDS))
            )
    selected = list(CHECK_IDS)
    if only_list is not None:
        wanted = set(only_list)
        selected = [check for check in CHECK_IDS if check in wanted]
    skip_set = set(skip_list)
    selected = [check for check in selected if check not in skip_set]
    if not selected:
        raise _UsageError(i18n.ui("err_no_checks", lang))
    return selected


def _run_revert(args: argparse.Namespace, lang: str, color: bool) -> int:
    probe = Probe()
    backup_root = default_backup_dir(probe.home)
    if args.revert == "latest":
        backup_path = latest_backup(backup_root)
        if backup_path is None:
            return _error(i18n.ui("err_revert_no_backups", lang, dir=str(backup_root)), code=1)
    else:
        backup_path = Path(args.revert).expanduser()
        if not backup_path.is_file():
            return _error(i18n.ui("err_revert_not_found", lang, path=str(backup_path)), code=1)
    try:
        results = revert_from_file(probe, backup_path)
    except BackupError:
        return _error(i18n.ui("err_revert_invalid", lang, path=str(backup_path)), code=1)
    except RevertError as exc:
        return _error(
            i18n.ui("err_revert_failed", lang, target=exc.target, error=exc.error), code=1
        )
    if args.json:
        _write_stream(sys.stdout, render_revert_json(results, backup_path, lang))
    else:
        _write_stream(sys.stdout, render_revert_text(results, backup_path, lang, color=color))
    return 0


def _exit_code(findings: list[Finding], strict: bool = False, fix_failed: bool = False) -> int:
    """Return 1 for failures, --strict warnings, or a failed --fix request."""
    counts = summarize(findings)
    if counts["fail"] > 0 or (strict and counts["warn"] > 0) or fix_failed:
        return 1
    return 0


def _run(argv: list[str]) -> int:
    prescanned_lang = _prescan_lang(argv)
    parser = build_parser(prescanned_lang)
    args = parser.parse_args(argv)

    if args.lang is not None and not i18n.is_supported_lang(args.lang):
        return _error(i18n.ui("err_unsupported_lang", "en", value=args.lang), code=2)
    lang = i18n.normalize_lang(args.lang) if args.lang is not None else prescanned_lang

    if args.list_checks:
        text = render_checks_json(lang) if args.json else render_checks_text(lang)
        _write_stream(sys.stdout, text)
        return 0

    if args.fix and args.revert is not None:
        return _error(i18n.ui("err_fix_revert_conflict", lang), code=2)
    if args.dry_run and not args.fix:
        return _error(i18n.ui("err_dry_run_without_fix", lang), code=2)

    color = should_color(sys.stdout, args.no_color)

    if args.revert is not None:
        return _run_revert(args, lang, color)

    try:
        selected = _select_checks(args.only, args.skip, lang)
    except _UsageError as exc:
        return _error(str(exc), code=2)

    probe = Probe()
    findings: list[Finding] = run_checks(probe, selected)

    fix_results: list[FixResult] | None = None
    backup_path: Path | None = None
    if args.fix:
        fix_ids = [finding.fix_id for finding in findings if finding.fix_id]
        engine = FixEngine(probe, dry_run=args.dry_run)
        fix_results, backup_path = engine.apply([fix_id for fix_id in fix_ids if fix_id])
        if not args.dry_run and any(result.status == "applied" for result in fix_results):
            # Re-run so the report reflects the applied changes.
            findings = run_checks(probe, selected)

    context = {
        "os": probe.os_label(),
        "python": probe.python_label(),
        "terminal": probe.terminal_name(),
    }
    if args.json:
        output = render_json(
            findings,
            context,
            lang,
            fix_results=fix_results,
            backup_path=backup_path,
            dry_run=args.dry_run,
            fix_attempted=args.fix,
        )
    else:
        output = render_text(
            findings,
            context,
            lang,
            color=color,
            fix_results=fix_results,
            backup_path=backup_path,
            dry_run=args.dry_run,
            fix_attempted=args.fix,
        )
    _write_stream(sys.stdout, output)

    fix_failed = any(result.status == "failed" for result in (fix_results or []))
    return _exit_code(findings, strict=args.strict, fix_failed=fix_failed)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the process exit code."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        return _run(raw_argv)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # pragma: no cover - last-resort guard
        lang = _prescan_lang(raw_argv)
        message = i18n.ui("err_internal", lang, error=f"{type(exc).__name__}: {exc}")
        _write_stream(sys.stderr, f"envcheckup: error: {sanitize_text(message)}\n")
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
