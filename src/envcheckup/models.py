"""Data models shared across envcheckup modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CHECK_IDS: tuple[str, ...] = (
    "system",
    "encoding",
    "path",
    "tools",
    "git",
    "proxy",
    "agents",
    "shell",
)

SEVERITIES: tuple[str, ...] = ("ok", "info", "warn", "fail")
FIX_IDS: tuple[str, ...] = (
    "python_utf8",
    "user_path_dedupe",
    "git_longpaths",
    "git_quotepath",
)


@dataclass
class Finding:
    """One diagnostic result emitted by a check."""

    check: str
    code: str
    severity: str
    params: dict[str, Any] = field(default_factory=dict)
    fix_id: str | None = None


@dataclass
class FixResult:
    """Outcome of one fix attempt (applied, planned, skipped, or failed)."""

    fix_id: str
    code: str
    params: dict[str, Any] = field(default_factory=dict)
    status: str = "applied"  # applied | planned | skipped | failed
    error: str | None = None


@dataclass
class RevertResult:
    """Outcome of restoring a single backed-up change."""

    kind: str  # "env" | "git"
    target: str
    action: str  # "restored" | "removed"


def summarize(findings: list[Finding]) -> dict[str, int]:
    """Count findings by severity (all severities always present)."""
    counts = {severity: 0 for severity in SEVERITIES}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def fixable_count(findings: list[Finding]) -> int:
    """Count findings that have an automatic fix attached."""
    return sum(1 for finding in findings if finding.fix_id)
