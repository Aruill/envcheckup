# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-25

### Fixed

- `encoding`: validate `PYTHONUTF8` strictly. CPython only accepts `1` or `0`; any other non-empty value (for example `true`, `yes`, or ` 1`) aborts startup. Such values are now reported as failures instead of being treated as enabled, and `--fix` replaces any non-`1` value with `1`.
- `encoding`: on Windows, when the current process has no `PYTHONUTF8`, the persisted user value is checked too. A fixed user setting is reported as enabled for new terminals, while a broken persisted value is reported even if the current shell overrides it.
- `encoding`: `PYTHONIOENCODING` values that only set an error handler (for example `:replace`) no longer trigger a misleading non-UTF-8 warning.
- `proxy`: CA bundle variables must point to a regular file; a directory is no longer accepted as a valid bundle.
- `proxy`: `NO_PROXY` entries `.localhost` and `*.localhost` are now recognized as covering localhost.
- Text output (including error messages) now replaces C0/C1 control characters from untrusted values such as MCP server names, paths, and Git identity, preventing terminal escape injection and forged output lines.

### Security

- `--revert` now validates every change in a backup against the known-safe targets (`PYTHONUTF8`, `Path`, `core.longpaths`, `core.quotepath`) and allowed registry value types before writing anything. Crafted or corrupt backups can no longer modify arbitrary environment variables or Git settings, and validation failures leave the system untouched.
- Backup files are written with owner-only permissions (mode 600) on POSIX systems.

### Changed

- Documented the side effect of `PYTHONUTF8=1`: legacy scripts that rely on the system code page (GBK) for file I/O may need explicit `encoding=`. Also documented how to recover if Python no longer starts after setting an invalid `PYTHONUTF8` value.

## [0.2.0] - 2026-12-25

### Added

- `encoding`: warn when `PYTHONIOENCODING` is set to a non-UTF-8 value, which overrides Python's UTF-8 output and can bring back GBK garbling.
- `proxy`: warn when a proxy is configured but `NO_PROXY` does not cover `localhost`, `127.0.0.1`, or `::1` (local MCP servers and local model APIs may fail through the proxy).
- `tools`: warn when npm's global bin folder exists but is not on `PATH` (globally installed agent CLIs such as `codex`, `claude`, or `opencode` would not be found).

### Changed

- `--fix` now exits with code 1 when any requested fix fails, so scripts can detect partial failures.

## [0.1.0] - 2026-12-25

### Added

- `envcheckup` CLI with eight read-only checks: `system`, `encoding`, `path`, `tools`, `git`, `proxy`, `agents`, and `shell`.
- Bilingual report (English by default, Simplified Chinese with `--lang zh-CN`), including localized `--help`.
- JSON output with `--json`, check selection with `--only` / `--skip`, and `--list-checks`.
- Safe fixes with `--fix`, preview with `--dry-run`, timestamped backups under `~/.envcheckup/backups/`, and restore with `--revert [latest|<path>]`.
- Secret-safe reporting: proxy credentials are redacted and config/env values are never printed.
- Zero third-party runtime dependencies; supports Python 3.9+.
- Unit tests using only the standard library (`unittest`).
- English and Simplified Chinese documentation, MIT license, and contributing guide.
