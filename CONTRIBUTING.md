# Contributing to envcheckup

Thanks for taking the time to improve envcheckup!

## Ways to contribute

- Report bugs or confusing diagnostics with the output of `envcheckup --json` (the report redacts proxy credentials and never prints secrets).
- Suggest new checks that are high-signal for AI coding agent users on Windows, or fixes that are safe and reversible.
- Improve the English or Simplified Chinese wording in `src/envcheckup/i18n.py`.

## Development setup

You only need Python 3.9 or newer. Runtime code must stay free of third-party dependencies.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m unittest discover -s tests -v
```

On macOS or Linux, use `python3 -m venv .venv`, `.venv/bin/python -m pip install -e .`, and `.venv/bin/python -m unittest discover -s tests -v`.

Optional lint and format check:

```powershell
.venv\Scripts\python -m pip install ruff
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
```

## Guidelines

- Keep all code, comments, docstrings, test names, and commit messages in English. User-facing text must exist in both `en` and `zh-CN`.
- A check must never modify the system. Only `--fix` may write, and every write must be recorded in a backup file first.
- Never print secrets: tokens, API keys, proxy passwords, environment variable values, or full config bodies. Redact credentials as `***`.
- Add or update tests for behavior changes. For a bug fix, make sure the new test fails without the fix.
- Keep pull requests small and focused, and describe what you tested (operating system, Python version, commands).

## Releasing (maintainers)

1. Update the version in `pyproject.toml`, `src/envcheckup/__init__.py`, and `CHANGELOG.md`.
2. Run the test suite and lint checks.
3. Build `dist/` artifacts (`python -m build`) and attach them to the GitHub release.
4. Publish to PyPI when credentials are available.
