"""Read-only diagnostic checks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from .models import CHECK_IDS, Finding
from .probes import (
    Probe,
    dedupe_path_entries,
    env_get,
    expand_vars,
    normalize_path_entry,
    version_str,
)

try:  # Python 3.11+
    import tomllib
except ImportError:  # pragma: no cover - Python 3.9/3.10
    tomllib = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _shorten(text: str, limit: int = 48) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _clean_error(text: str) -> str:
    single = " ".join(str(text).split())
    if len(single) > 160:
        single = single[:157] + "..."
    return single or "unknown error"


def _display_path(path: str, home: Path) -> str:
    home_str = str(home).rstrip("\\/")
    if path == home_str:
        return "~"
    for sep in ("/", "\\"):
        prefix = home_str + sep
        if path.startswith(prefix):
            return "~/" + path[len(prefix) :].replace("\\", "/")
    return path


# ---------------------------------------------------------------------------
# system
# ---------------------------------------------------------------------------


def check_system(probe: Probe) -> list[Finding]:
    if not probe.is_windows:
        return [Finding("system", "system_not_windows", "info")]
    code_page = probe.console_output_cp()
    if code_page is None:
        return [Finding("system", "console_cp_unknown", "info")]
    if code_page == 65001:
        return [Finding("system", "console_utf8_ok", "ok")]
    return [Finding("system", "console_codepage", "warn", {"cp": code_page})]


# ---------------------------------------------------------------------------
# encoding
# ---------------------------------------------------------------------------


def check_encoding(probe: Probe) -> list[Finding]:
    findings: list[Finding] = []
    if probe.is_windows:
        acp = probe.system_acp()
        if acp is not None and acp != 65001:
            findings.append(Finding("encoding", "acp_legacy", "info", {"cp": acp}))

    utf8_value = env_get(probe.env, "PYTHONUTF8")
    stored_utf8 = probe.read_user_env("PYTHONUTF8") if probe.is_windows else None
    if stored_utf8 is not None and stored_utf8 not in ("", "0", "1"):
        # A broken persisted value stops every new Python process from starting.
        findings.append(
            Finding(
                "encoding",
                "utf8_env_invalid",
                "fail",
                {"value": _shorten(stored_utf8, 32)},
                fix_id="python_utf8",
            )
        )
    else:
        effective = utf8_value if utf8_value not in (None, "") else stored_utf8
        if effective == "1":
            code = "utf8_env_ok" if effective == utf8_value else "utf8_env_ok_pending"
            findings.append(Finding("encoding", code, "ok", {"detail": "PYTHONUTF8=1"}))
        elif effective is None or effective == "":
            findings.append(Finding("encoding", "utf8_env_missing", "warn", fix_id="python_utf8"))
        elif effective == "0":
            findings.append(Finding("encoding", "utf8_env_disabled", "warn", fix_id="python_utf8"))
        else:
            # CPython only accepts "1" or "0"; any other non-empty value aborts startup.
            findings.append(
                Finding(
                    "encoding",
                    "utf8_env_invalid",
                    "fail",
                    {"value": _shorten(effective, 32)},
                    fix_id="python_utf8",
                )
            )

    io_encoding = env_get(probe.env, "PYTHONIOENCODING")
    if io_encoding and io_encoding.strip():
        encoding = io_encoding.strip().lower().split(":", 1)[0].strip()
        if encoding and encoding not in ("utf-8", "utf8", "utf_8"):
            findings.append(
                Finding(
                    "encoding",
                    "pythonioencoding_non_utf8",
                    "warn",
                    {"value": _shorten(io_encoding.strip(), 32)},
                )
            )

    if not probe.is_windows:
        locale_value = ""
        for key in ("LC_ALL", "LC_CTYPE", "LANG"):
            value = env_get(probe.env, key)
            if value:
                locale_value = value
                break
        if locale_value and "utf8" in locale_value.lower().replace("-", ""):
            findings.append(Finding("encoding", "locale_utf8", "ok", {"detail": locale_value}))
        else:
            detail = locale_value or "LANG is not set"
            findings.append(Finding("encoding", "locale_non_utf8", "warn", {"detail": detail}))
    return findings


# ---------------------------------------------------------------------------
# path
# ---------------------------------------------------------------------------


def check_path(probe: Probe) -> list[Finding]:
    path_value = env_get(probe.env, "PATH") or ""
    entries = path_value.split(probe.path_sep) if path_value else []
    non_empty = [entry for entry in entries if entry.strip()]
    if not non_empty:
        return [Finding("path", "path_empty_all", "fail")]

    user_fixable = False
    if probe.is_windows:
        user_entry = probe.read_user_path_entry()
        if user_entry is not None:
            _, user_removed = dedupe_path_entries(
                user_entry[0].split(";"), probe.env, probe.platform
            )
            user_fixable = user_removed > 0

    keys = [normalize_path_entry(entry, probe.env, probe.platform) for entry in non_empty]
    duplicate_count = len(keys) - len(set(keys))
    empty_count = len(entries) - len(non_empty)

    findings: list[Finding] = []
    if duplicate_count > 0:
        code = "path_duplicates" if user_fixable else "path_duplicates_manual"
        findings.append(
            Finding(
                "path",
                code,
                "warn",
                {"count": duplicate_count},
                fix_id="user_path_dedupe" if user_fixable else None,
            )
        )
    if empty_count > 0:
        code = "path_empty" if user_fixable else "path_empty_manual"
        findings.append(
            Finding(
                "path",
                code,
                "warn",
                {"count": empty_count},
                fix_id="user_path_dedupe" if user_fixable else None,
            )
        )

    missing: list[str] = []
    for raw in non_empty:
        cleaned = raw.strip().strip('"').strip()
        expanded = expand_vars(cleaned, probe.env)
        if expanded.startswith("~"):
            expanded = str(probe.home) + expanded[1:]
        try:
            exists = Path(expanded).exists()
        except OSError:
            exists = False
        if not exists:
            missing.append(cleaned)
    if missing:
        sample = "; ".join(_shorten(item) for item in missing[:3])
        if len(missing) > 3:
            sample += "; ..."
        findings.append(
            Finding("path", "path_missing", "warn", {"count": len(missing), "sample": sample})
        )

    if len(path_value) > 2047:
        findings.append(Finding("path", "path_too_long", "warn", {"length": len(path_value)}))

    if not findings:
        findings.append(Finding("path", "path_ok", "ok", {"count": len(non_empty)}))
    return findings


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    id: str
    commands: tuple[str, ...]
    missing_severity: str
    install_win: str
    install_unix: str
    min_version: tuple[int, ...] | None = None
    min_label: str | None = None


TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "git",
        ("git",),
        "fail",
        "winget install --id Git.Git -e",
        "https://git-scm.com/downloads",
    ),
    ToolSpec(
        "python",
        ("python", "py"),
        "warn",
        "winget install --id Python.Python.3.13 -e",
        "https://www.python.org/downloads/",
        (3, 10),
        "3.10",
    ),
    ToolSpec(
        "node",
        ("node",),
        "warn",
        "winget install --id OpenJS.NodeJS.LTS -e",
        "https://nodejs.org/",
        (20, 0),
        "20",
    ),
    ToolSpec(
        "npm",
        ("npm",),
        "warn",
        "winget install --id OpenJS.NodeJS.LTS -e",
        "https://nodejs.org/ (bundled with Node.js)",
    ),
    ToolSpec(
        "uv",
        ("uv",),
        "warn",
        "winget install --id astral-sh.uv -e",
        "curl -LsSf https://astral.sh/uv/install.sh | sh",
    ),
    ToolSpec(
        "gh",
        ("gh",),
        "warn",
        "winget install --id GitHub.cli -e",
        "https://cli.github.com/",
    ),
)


def _check_npm_global_bin(probe: Probe) -> list[Finding]:
    """Warn when npm's global bin folder exists but is missing from PATH."""
    resolved = probe.which("npm")
    if not resolved:
        return []
    result = probe.run([resolved, "config", "get", "prefix"], timeout=8)
    if result is None or result.returncode != 0:
        return []
    lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not lines:
        return []
    prefix = lines[-1]
    try:
        if not Path(prefix).is_absolute():
            return []
    except OSError:
        return []
    bin_dir = prefix if probe.is_windows else str(Path(prefix) / "bin")
    try:
        if not Path(bin_dir).is_dir():
            return []
    except OSError:
        return []
    path_value = env_get(probe.env, "PATH") or ""
    path_keys = {
        normalize_path_entry(entry, probe.env, probe.platform)
        for entry in path_value.split(probe.path_sep)
        if entry.strip()
    }
    if normalize_path_entry(bin_dir, probe.env, probe.platform) in path_keys:
        return []
    return [Finding("tools", "npm_bin_not_in_path", "warn", {"dir": _shorten(str(bin_dir), 64)})]


def check_tools(probe: Probe) -> list[Finding]:
    findings: list[Finding] = []
    npm_found = False
    for spec in TOOL_SPECS:
        commands = list(spec.commands)
        if spec.id == "python" and not probe.is_windows:
            commands = ["python3", "python"]
        found = probe.tool_version(commands)
        install = spec.install_win if probe.is_windows else spec.install_unix
        if found is None:
            findings.append(
                Finding(
                    "tools",
                    "tool_missing",
                    spec.missing_severity,
                    {"tool": spec.id, "install": install},
                )
            )
            continue
        if spec.id == "npm":
            npm_found = True
        version, _command = found
        display = version_str(version)
        if spec.min_version and version[: len(spec.min_version)] < spec.min_version:
            findings.append(
                Finding(
                    "tools",
                    "tool_outdated",
                    "warn",
                    {
                        "tool": spec.id,
                        "version": display,
                        "min_version": spec.min_label or version_str(spec.min_version),
                        "install": install,
                    },
                )
            )
        else:
            findings.append(
                Finding("tools", "tool_ok", "ok", {"tool": spec.id, "version": display})
            )
    if npm_found:
        findings.extend(_check_npm_global_bin(probe))
    return findings


# ---------------------------------------------------------------------------
# git
# ---------------------------------------------------------------------------


def check_git(probe: Probe) -> list[Finding]:
    if not probe.which("git"):
        return [Finding("git", "git_unavailable", "info")]

    findings: list[Finding] = []
    name = probe.git_config_get("user.name")
    email = probe.git_config_get("user.email")
    if name and email:
        findings.append(Finding("git", "git_identity_ok", "ok", {"name": name, "email": email}))
    else:
        missing = ", ".join(
            key for key, value in (("user.name", name), ("user.email", email)) if not value
        )
        findings.append(Finding("git", "git_identity_missing", "warn", {"missing": missing}))

    if probe.is_windows:
        longpaths = (probe.git_config_get("core.longpaths") or "").strip().lower()
        if longpaths == "true":
            findings.append(Finding("git", "git_longpaths_on", "ok"))
        else:
            findings.append(Finding("git", "git_longpaths_off", "warn", fix_id="git_longpaths"))

    quotepath = (probe.git_config_get("core.quotepath") or "").strip().lower()
    if quotepath == "false":
        findings.append(Finding("git", "git_quotepath_off", "ok"))
    else:
        findings.append(Finding("git", "git_quotepath_on", "info", fix_id="git_quotepath"))

    autocrlf = probe.git_config_get("core.autocrlf")
    if autocrlf:
        findings.append(Finding("git", "git_autocrlf_set", "info", {"value": autocrlf}))
    else:
        findings.append(Finding("git", "git_autocrlf_unset", "info"))
    return findings


# ---------------------------------------------------------------------------
# proxy
# ---------------------------------------------------------------------------

_ALLOWED_PROXY_SCHEMES = ("http", "https", "socks4", "socks4a", "socks5", "socks5h")
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")
_CA_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS")


def _parse_proxy(value: str) -> tuple[str, bool] | None:
    """Return ``(redacted_display, has_credentials)`` or None for invalid URLs."""
    try:
        parts = urlsplit(value)
        scheme = (parts.scheme or "").lower()
        if scheme not in _ALLOWED_PROXY_SCHEMES:
            return None
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if not host:
        return None
    has_credentials = parts.username is not None or parts.password is not None
    host_display = f"[{host}]" if ":" in host else host
    display = f"{scheme}://{'***@' if has_credentials else ''}{host_display}"
    if port:
        display += f":{port}"
    return display, has_credentials


def _no_proxy_covers_local(no_proxy: str | None) -> bool:
    """Return True when NO_PROXY covers localhost, 127.0.0.1, or ::1 (or '*')."""
    if not no_proxy:
        return False
    for raw in no_proxy.split(","):
        item = raw.strip().lower()
        if not item:
            continue
        if item == "*":
            return True
        for prefix in ("localhost", "127.0.0.1", "::1", "[::1]"):
            if item == prefix or item.startswith(prefix + ":"):
                return True
        if item in (".localhost", "*.localhost"):
            return True
    return False


def check_proxy(probe: Probe) -> list[Finding]:
    findings: list[Finding] = []
    configured: list[str] = []
    credential_vars: list[str] = []

    for var in _PROXY_VARS:
        value = env_get(probe.env, var)
        if not value or not value.strip():
            continue
        parsed = _parse_proxy(value.strip())
        if parsed is None:
            findings.append(Finding("proxy", "proxy_invalid", "warn", {"var": var}))
            continue
        display, has_credentials = parsed
        configured.append(f"{var}={display}")
        if has_credentials:
            credential_vars.append(var)

    if configured:
        findings.append(
            Finding("proxy", "proxy_configured", "info", {"detail": ", ".join(configured)})
        )
        if not _no_proxy_covers_local(env_get(probe.env, "NO_PROXY")):
            findings.append(Finding("proxy", "proxy_no_localhost", "warn"))
    for var in credential_vars:
        findings.append(Finding("proxy", "proxy_credentials", "info", {"var": var}))

    for var in _CA_VARS:
        value = env_get(probe.env, var)
        if not value or not value.strip():
            continue
        raw = value.strip()
        expanded = expand_vars(raw, probe.env)
        if expanded.startswith("~"):
            expanded = str(probe.home) + expanded[1:]
        display = _display_path(expanded, probe.home)
        try:
            exists = Path(expanded).is_file()
        except OSError:
            exists = False
        if exists:
            findings.append(Finding("proxy", "ca_bundle_ok", "ok", {"var": var, "path": display}))
        else:
            findings.append(
                Finding("proxy", "ca_bundle_missing", "fail", {"var": var, "path": display})
            )

    if not findings:
        findings.append(Finding("proxy", "proxy_none", "ok"))
    return findings


# ---------------------------------------------------------------------------
# agents
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentConfigSpec:
    agent: str
    paths: tuple[str, ...]
    fmt: str  # "json" | "jsonc" | "toml"
    mcp_key: str | None


AGENT_CONFIG_SPECS: tuple[AgentConfigSpec, ...] = (
    AgentConfigSpec(
        "OpenCode",
        (".config/opencode/opencode.jsonc", ".config/opencode/opencode.json"),
        "jsonc",
        "mcp",
    ),
    AgentConfigSpec("Codex CLI", (".codex/config.toml",), "toml", "mcp_servers"),
    AgentConfigSpec("Claude Code", (".claude.json",), "json", "mcpServers"),
    AgentConfigSpec("Claude Code", (".claude/settings.json",), "json", None),
)

_FMT_LABELS = {"json": "JSON", "jsonc": "JSONC", "toml": "TOML"}
_AGENT_CLIS = ("opencode", "codex", "claude")


def strip_jsonc(text: str) -> str:
    """Remove ``//`` / ``/* */`` comments and trailing commas from JSONC text."""
    stripped: list[str] = []
    i, n = 0, len(text)
    in_string = False
    escape = False
    while i < n:
        ch = text[i]
        if in_string:
            stripped.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            stripped.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        stripped.append(ch)
        i += 1
    cleaned = "".join(stripped)

    result: list[str] = []
    in_string = False
    escape = False
    j, m = 0, len(cleaned)
    while j < m:
        ch = cleaned[j]
        if in_string:
            result.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            j += 1
            continue
        if ch == '"':
            in_string = True
            result.append(ch)
            j += 1
            continue
        if ch == ",":
            k = j + 1
            while k < m and cleaned[k] in " \t\r\n":
                k += 1
            if k < m and cleaned[k] in "}]":
                j += 1
                continue
        result.append(ch)
        j += 1
    return "".join(result)


def _valid_mcp_entry(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    command = entry.get("command")
    url = entry.get("url")
    has_command = (isinstance(command, str) and bool(command.strip())) or (
        isinstance(command, list) and bool(command)
    )
    has_url = isinstance(url, str) and bool(url.strip())
    if not (has_command or has_url):
        return False
    mcp_type = entry.get("type")
    if mcp_type is not None and mcp_type not in ("local", "remote", "stdio", "http", "sse"):
        return False
    if mcp_type == "local":
        return has_command
    if mcp_type == "remote":
        return has_url
    return True


def _check_agent_config(probe: Probe, spec: AgentConfigSpec, path: Path) -> list[Finding]:
    display = _display_path(str(path), probe.home)
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        return [
            Finding(
                "agents",
                "config_unreadable",
                "fail",
                {"agent": spec.agent, "path": display, "error": _clean_error(str(exc))},
            )
        ]

    fmt_label = _FMT_LABELS[spec.fmt]
    try:
        if spec.fmt == "json":
            data: Any = json.loads(text)
        elif spec.fmt == "jsonc":
            data = json.loads(strip_jsonc(text))
        else:
            if tomllib is None:
                return [
                    Finding(
                        "agents",
                        "toml_parser_unavailable",
                        "info",
                        {"agent": spec.agent, "path": display},
                    )
                ]
            data = tomllib.loads(text)
    except json.JSONDecodeError as exc:
        error = f"{exc.msg} (line {exc.lineno}, column {exc.colno})"
        return [
            Finding(
                "agents",
                "config_invalid",
                "fail",
                {
                    "agent": spec.agent,
                    "path": display,
                    "fmt": fmt_label,
                    "error": _clean_error(error),
                },
            )
        ]
    except Exception as exc:
        return [
            Finding(
                "agents",
                "config_invalid",
                "fail",
                {
                    "agent": spec.agent,
                    "path": display,
                    "fmt": fmt_label,
                    "error": _clean_error(str(exc)),
                },
            )
        ]

    if not isinstance(data, dict):
        return [
            Finding(
                "agents",
                "config_invalid",
                "fail",
                {
                    "agent": spec.agent,
                    "path": display,
                    "fmt": fmt_label,
                    "error": "top-level value must be an object",
                },
            )
        ]

    if spec.mcp_key is None:
        return [Finding("agents", "config_ok_plain", "ok", {"agent": spec.agent, "path": display})]

    mcp = data.get(spec.mcp_key)
    if mcp is None:
        return [
            Finding(
                "agents",
                "config_ok",
                "ok",
                {"agent": spec.agent, "path": display, "mcp_count": 0},
            )
        ]
    if not isinstance(mcp, dict):
        return [
            Finding(
                "agents",
                "mcp_section_invalid",
                "warn",
                {"agent": spec.agent, "path": display, "key": spec.mcp_key},
            )
        ]

    invalid = [str(name) for name, entry in mcp.items() if not _valid_mcp_entry(entry)]
    if invalid:
        names = ", ".join(invalid[:5]) + (", ..." if len(invalid) > 5 else "")
        return [
            Finding(
                "agents",
                "mcp_entry_invalid",
                "warn",
                {"agent": spec.agent, "path": display, "count": len(invalid), "names": names},
            )
        ]
    return [
        Finding(
            "agents",
            "config_ok",
            "ok",
            {"agent": spec.agent, "path": display, "mcp_count": len(mcp)},
        )
    ]


def check_agents(probe: Probe) -> list[Finding]:
    findings: list[Finding] = []
    found_cli = False
    for cli in _AGENT_CLIS:
        if probe.which(cli):
            found_cli = True
            findings.append(Finding("agents", "agent_cli_ok", "ok", {"agent": cli}))
    if not found_cli:
        findings.append(Finding("agents", "agent_cli_none", "warn"))

    checked = 0
    for spec in AGENT_CONFIG_SPECS:
        for relative in spec.paths:
            path = probe.home / relative
            try:
                exists = path.exists()
            except OSError:
                exists = False
            if not exists:
                continue
            checked += 1
            findings.extend(_check_agent_config(probe, spec, path))

    if checked == 0:
        findings.append(
            Finding(
                "agents",
                "config_none",
                "info",
                {
                    "paths": (
                        "~/.config/opencode/opencode.json(c), ~/.codex/config.toml, "
                        "~/.claude.json, ~/.claude/settings.json"
                    )
                },
            )
        )
    return findings


# ---------------------------------------------------------------------------
# shell
# ---------------------------------------------------------------------------


def check_shell(probe: Probe) -> list[Finding]:
    if not probe.is_windows:
        return [Finding("shell", "shell_not_windows", "info")]

    findings: list[Finding] = []
    policy = probe.powershell_policy()
    if policy is None:
        findings.append(Finding("shell", "ps_policy_unknown", "info"))
    else:
        cleaned = policy.strip()
        if cleaned.lower() in ("restricted", "undefined", "allsigned"):
            findings.append(Finding("shell", "ps_policy_restricted", "warn", {"policy": cleaned}))
        else:
            findings.append(Finding("shell", "ps_policy_ok", "ok", {"policy": cleaned}))

    long_paths = probe.long_paths_enabled()
    if long_paths is None:
        findings.append(Finding("shell", "long_paths_unknown", "info"))
    elif long_paths:
        findings.append(Finding("shell", "long_paths_on", "ok"))
    else:
        findings.append(Finding("shell", "long_paths_off", "warn"))

    if probe.which("wt"):
        findings.append(Finding("shell", "terminal_wt_ok", "ok"))
    else:
        findings.append(Finding("shell", "terminal_wt_missing", "info"))
    return findings


# ---------------------------------------------------------------------------
# Registry / runner
# ---------------------------------------------------------------------------

CHECKS: dict[str, Callable[[Probe], list[Finding]]] = {
    "system": check_system,
    "encoding": check_encoding,
    "path": check_path,
    "tools": check_tools,
    "git": check_git,
    "proxy": check_proxy,
    "agents": check_agents,
    "shell": check_shell,
}


def run_checks(probe: Probe, checks: list[str] | None = None) -> list[Finding]:
    """Run the selected checks (all by default); never raises for a failing check."""
    selected = list(CHECK_IDS if checks is None else checks)
    findings: list[Finding] = []
    for check_id in selected:
        func = CHECKS[check_id]
        try:
            findings.extend(func(probe))
        except Exception as exc:  # keep one broken check from hiding the rest
            error = f"{type(exc).__name__}: {exc}"
            findings.append(
                Finding(
                    check_id,
                    "check_error",
                    "fail",
                    {"check": check_id, "error": _clean_error(error)},
                )
            )
    return findings
