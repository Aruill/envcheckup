# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
