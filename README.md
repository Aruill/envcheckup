# envcheckup

**English** | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)

> Environment checkup for AI coding agents on Windows: one command to diagnose encoding, PATH, developer tools, Git, proxy/CA, and agent config problems — with safe, reversible fixes.

`envcheckup` is a small, dependency-free Python CLI for people who run AI coding agents (OpenCode, Codex CLI, Claude Code, and friends) on Windows, especially in Chinese locales. It inspects the things that silently break agent sessions, explains each finding in plain language, and can fix the safe ones with a backup you can roll back.

## Why envcheckup

Agent workflows depend on a lot of quiet prerequisites: a UTF-8 console, Python in UTF-8 mode, a clean `PATH`, working `git` / `node` / `npm` / `uv` / `gh`, sane Git settings for long and non-ASCII paths, valid proxy and CA variables, and config files that parse. On Windows these fail in small, hard-to-spot ways — classic console code page 936 (GBK), duplicated `PATH` entries from installers, escaped Chinese filenames in `git status`, broken JSONC/TOML in agent configs, or a stale CA bundle variable that breaks TLS.

Existing tools cover one piece each (a PATH cleaner, a language-specific doctor). `envcheckup` gives you a single, bilingual, agent-focused checkup with fixes that are safe by design.

## Highlights

- **8 check groups, 30+ diagnostics**: `system`, `encoding`, `path`, `tools`, `git`, `proxy`, `agents`, `shell`.
- **Read-only by default.** `--fix` only changes per-user environment variables and global Git settings; a timestamped backup is written first, and `--revert` restores everything.
- **Secret-safe.** Proxy credentials are redacted as `***`; environment values, keys, tokens, and config bodies are never printed.
- **Bilingual.** English by default; `--lang zh-CN` localizes the report, `--help`, and error messages.
- **CI-friendly.** `--json` output, `--only` / `--skip` check selection, `--strict` exit code, `--no-color`.
- **Zero runtime dependencies**, Python 3.9+, runs on Windows, macOS, and Linux (Windows-only checks are skipped elsewhere).

## Installation

Requires Python 3.9 or newer.

### From source

```powershell
git clone https://github.com/Aruill/envcheckup.git
cd envcheckup
py -m pip install .
envcheckup
```

Or install in an isolated environment with [pipx](https://pipx.pypa.io/):

```powershell
pipx install .
```

### From a GitHub Release wheel

```powershell
py -m pip install https://github.com/Aruill/envcheckup/releases/download/v0.2.1/envcheckup-0.2.1-py3-none-any.whl
```

A PyPI release is planned; until then use the source or wheel installs above.

## Quick start

```powershell
envcheckup                  # full read-only checkup (English)
envcheckup --lang zh-CN     # Chinese report and help
envcheckup --fix --dry-run  # preview safe fixes without writing anything
envcheckup --fix            # apply safe fixes (a backup is written first)
envcheckup --revert         # undo the latest --fix
envcheckup --json --only path,git
envcheckup --list-checks
```

### Example output (trimmed)

Real output from Windows 11 with Python 3.13 (some lines removed for brevity):

```text
envcheckup 0.2.1 | environment checkup for AI coding agents
OS: Windows-11-10.0.26300-SP0 | Python: 3.13.17 | Terminal: Windows console

  [WARN] system    Console output code page is 936, not UTF-8.
                   hint: Run `chcp 65001` in this terminal or use Windows Terminal; AI agent logs and Chinese text need UTF-8.
  [WARN] encoding  Python UTF-8 mode is not enabled (PYTHONUTF8 is not set). [fixable]
                   hint: Run `envcheckup --fix` to set PYTHONUTF8=1 for your user account (new terminals only), or set it manually. It prevents GBK-related UnicodeEncodeError in agent output.
  [WARN] path      PATH contains empty entries (1). [fixable]
  [OK]   tools     git 2.56.0 is installed.
  [WARN] tools     uv is not installed.
                   hint: Install it with `winget install --id astral-sh.uv -e`, then reopen your terminal.
  [OK]   git       Git identity is configured: Arui <Aruill@users.noreply.github.com>.
  [WARN] git       Git core.longpaths is not enabled. [fixable]
  [INFO] git       Git core.quotepath is on (non-ASCII filenames are shown as escaped octal). [fixable]
  [OK]   agents    Codex CLI config `~/.codex/config.toml` is valid (MCP servers: 7).
  [OK]   shell     PowerShell execution policy is RemoteSigned.

Summary: 14 ok, 3 info, 6 warn, 0 fail | 4 fixable with --fix
Run `envcheckup --fix` to apply safe fixes.
```

## Checks

| ID | What it checks | Automatic fix |
| --- | --- | --- |
| `system` | OS and console output code page (UTF-8 / 65001 readiness) | — |
| `encoding` | Python UTF-8 mode (`PYTHONUTF8`), non-UTF-8 `PYTHONIOENCODING`, Windows system code page (ACP), POSIX locale | Set user env var `PYTHONUTF8=1` |
| `path` | Duplicate entries, empty entries, stale folders, PATH length | Remove duplicates/empty entries from your user `Path` (Windows) |
| `tools` | `git`, `python`, `node`, `npm`, `uv`, `gh` presence and versions (flags outdated Python < 3.10 / Node < 20); warns when npm's global bin folder is missing from `PATH` | — (prints install hints) |
| `git` | `user.name` / `user.email`, `core.longpaths` (Windows), `core.quotepath`, `core.autocrlf` | `core.longpaths=true`, `core.quotepath=false` |
| `proxy` | `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` validity (credentials redacted), `NO_PROXY` coverage of localhost, CA bundle variables point to existing files | — |
| `agents` | `opencode` / `codex` / `claude` CLIs; OpenCode JSONC, Codex TOML, Claude Code JSON configs and MCP entries | — |
| `shell` | PowerShell execution policy, Windows `LongPathsEnabled`, Windows Terminal presence | — |

Use `envcheckup --list-checks` to print the list, and `--only` / `--skip` with comma-separated IDs to focus a run.

## Safe fixes

| Fix ID | What it changes | On `--revert` |
| --- | --- | --- |
| `python_utf8` | Sets user-level environment variable `PYTHONUTF8=1` | Restores the previous value, or removes it if it was not set |
| `user_path_dedupe` | Removes empty and duplicate entries from your user `Path` (`HKCU\Environment`), preserving order and the registry value type | Restores the exact previous string and type |
| `git_longpaths` | `git config --global core.longpaths true` | Restores the previous value or unsets it |
| `git_quotepath` | `git config --global core.quotepath false` | Restores the previous value or unsets it |

How it works:

1. `envcheckup` computes a fix plan for the fixable findings. `--dry-run` prints the plan and writes nothing.
2. Before writing, it saves a backup to `~/.envcheckup/backups/envcheckup-<UTC timestamp>.json`.
3. It applies the changes and re-runs the checks so the report reflects the result.
4. `envcheckup --revert` restores the latest backup; `envcheckup --revert <path>` restores a specific file.

Notes:

- Environment changes apply to **new terminals** (the tool asks Windows to broadcast the change, but already-open shells keep their copy).
- No admin rights are needed. `envcheckup` never touches the system `PATH`, `HKLM`, or the PowerShell execution policy, and never installs software.
- If a fix fails midway, only the changes that actually succeeded are kept in the backup.

## Privacy and safety

- No network requests, no telemetry, no uploads.
- Never prints tokens, API keys, proxy passwords, environment variable values, or config file contents.
- Proxy URLs are shown in redacted form such as `HTTPS_PROXY=http://***@proxy.local:8080`; paths and queries are omitted.
- MCP checks only report server names and whether `command` / `url` is present — not their values.
- Text output replaces control characters in untrusted values (MCP server names, paths, Git identity), so terminal escape sequences cannot be injected or forge output lines.
- Reports do include OS version, tool versions, Git identity, and file paths; review the output before pasting it into a public issue.

## CLI reference

| Option | Description |
| --- | --- |
| `--lang LANG` | Report language: `en` (default) or `zh-CN` (aliases: `zh`, `zh_CN`) |
| `--json` | Print the report as JSON |
| `--only IDS` | Run only these checks (comma-separated, e.g. `path,git`) |
| `--skip IDS` | Skip these checks (comma-separated) |
| `--list-checks` | List available checks and exit |
| `--fix` | Apply safe fixes for fixable findings (backup is written first) |
| `--dry-run` | With `--fix`, show planned changes without writing anything |
| `--revert [PATH]` | Restore changes from a backup file (default: latest backup) and exit |
| `--no-color` | Disable ANSI colors (also respects the `NO_COLOR` environment variable) |
| `--strict` | Exit with code 1 when warnings are present |
| `--version` | Show the version and exit |
| `-h`, `--help` | Show help (localized when `--lang zh-CN` is passed) |

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No failures (warnings and infos allowed) |
| `1` | At least one failure, a requested `--fix` that failed, a warning when `--strict` is used, or a runtime error such as a failed revert |
| `2` | Usage error (unknown check, invalid language, conflicting flags) |

### JSON output

`envcheckup --json` prints a single JSON document:

```json
{
  "tool": "envcheckup",
  "version": "0.2.1",
  "generated_at": "2026-12-25T01:45:00Z",
  "language": "en",
  "context": {
    "os": "Windows-11-10.0.26300-SP0",
    "python": "3.13.17",
    "terminal": "Windows console"
  },
  "summary": { "ok": 14, "info": 3, "warn": 6, "fail": 0, "fixable": 4 },
  "findings": [
    {
      "check": "encoding",
      "severity": "warn",
      "code": "utf8_env_missing",
      "title": "Python UTF-8 mode is not enabled (PYTHONUTF8 is not set).",
      "hint": "Run `envcheckup --fix` to set PYTHONUTF8=1 for your user account (new terminals only), or set it manually. It prevents GBK-related UnicodeEncodeError in agent output.",
      "fixable": true,
      "fix_id": "python_utf8"
    }
  ],
  "fixes": [],
  "backup": null,
  "dry_run": false,
  "fix_attempted": false
}
```

`findings[].title` and `hint` are localized according to `--lang`, while `code`, `check`, and `fix_id` are stable identifiers you can script against.

## Development

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

Optional lint and build checks:

```powershell
.venv\Scripts\python -m pip install ruff build
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\python -m build
```

The test suite uses only `unittest` and includes isolated integration tests for the real Windows registry store (temporary `HKCU\Software` subkey) and real `git config --global` (redirected via `GIT_CONFIG_GLOBAL`), so running tests does not modify your settings.

## FAQ

**Does it work outside Windows?**
Yes for diagnostics. PowerShell policy, Windows code page, long path, and user `PATH` checks/fixes are Windows-specific; on macOS and Linux those are skipped or reported as not applicable.

**Why set `PYTHONUTF8=1`?**
Python's UTF-8 mode (PEP 540) makes Python use UTF-8 for files and I/O instead of the legacy Windows code page (e.g. GBK), which prevents `UnicodeEncodeError` when agent tools print Chinese text or emoji. Note that this also changes the default encoding of `open()` for text files: legacy scripts that rely on the system code page (GBK) for file I/O may need an explicit `encoding=`. You can undo the change with `envcheckup --revert`.

**Python no longer starts after I set `PYTHONUTF8=true`?**
CPython only accepts `1` and `0`; any other non-empty value (including `true`, `yes`, or ` 1`) makes it abort at startup. In the current terminal set `PYTHONUTF8=1` (or remove the variable), then run `envcheckup --fix` to repair the user-level value.

**Can `--fix` break my setup?**
It only makes four conservative changes, all backed up in `~/.envcheckup/backups/` and reversible with `--revert`. It never installs software, edits the system `PATH`, or changes Windows registry policies. `--revert` restores the values saved in the backup and will overwrite any later changes you made to those same settings.

**I ran `--fix` but my current terminal still shows a warning. Why?**
Environment variable changes apply to new terminals only; the tool cannot change the environment of an already-open shell. Open a new terminal and re-run `envcheckup` — checks read the current process environment on purpose. Git settings take effect immediately.

**Is it safe to share the report?**
Proxy credentials and secrets are never printed, but reports include OS/tool versions, Git identity, and paths. Read the output before posting it publicly.

**Where are backups stored? How do I remove them?**
`~/.envcheckup/backups/`. Delete old files there whenever you like; `--revert` defaults to the newest backup.

**Why does the header say `Terminal: Windows console`?**
When neither Windows Terminal (`WT_SESSION`) nor `TERM_PROGRAM` is set, the tool falls back to a generic label. It is cosmetic and does not affect checks.

**How do I uninstall?**
`py -m pip uninstall envcheckup` and, if you want, delete `~/.envcheckup`.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and guidelines. Please keep user-facing text in both English and Simplified Chinese (`src/envcheckup/i18n.py`).

## License

[MIT](LICENSE) © 2026 Aruill
