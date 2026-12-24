# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
