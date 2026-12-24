"""End-to-end CLI tests (run the tool in a subprocess)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from _support import ROOT, SRC

from envcheckup import __version__
from envcheckup.cli import _exit_code
from envcheckup.models import CHECK_IDS, Finding

CLEAN_PROXY_ENV = {
    "HTTP_PROXY": "",
    "HTTPS_PROXY": "",
    "ALL_PROXY": "",
    "NO_PROXY": "",
    "SSL_CERT_FILE": "",
    "REQUESTS_CA_BUNDLE": "",
    "CURL_CA_BUNDLE": "",
    "NODE_EXTRA_CA_CERTS": "",
}


def run_cli(*args: str, env_extra: dict[str, str] | None = None, timeout: int = 90):
    env = dict(os.environ)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "envcheckup", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        cwd=str(ROOT),
        timeout=timeout,
        check=False,
    )


class ExitCodeUnitTests(unittest.TestCase):
    def test_exit_code_helper(self) -> None:
        ok = [Finding("system", "console_utf8_ok", "ok")]
        info = [Finding("git", "git_unavailable", "info")]
        warn = [Finding("encoding", "utf8_env_missing", "warn")]
        fail = [Finding("path", "path_empty_all", "fail")]
        self.assertEqual(_exit_code(ok), 0)
        self.assertEqual(_exit_code(info), 0)
        self.assertEqual(_exit_code(warn), 0)
        self.assertEqual(_exit_code(warn, strict=True), 1)
        self.assertEqual(_exit_code(fail), 1)
        self.assertEqual(_exit_code(ok, fix_failed=True), 1)


class CliBasicsTests(unittest.TestCase):
    def test_version(self) -> None:
        result = run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), f"envcheckup {__version__}")

    def test_help_english_and_chinese(self) -> None:
        english = run_cli("--help")
        self.assertEqual(english.returncode, 0)
        self.assertIn("Environment checkup for AI coding agents", english.stdout)
        self.assertIn("--fix", english.stdout)

        chinese = run_cli("--lang", "zh-CN", "--help")
        self.assertEqual(chinese.returncode, 0)
        self.assertIn("AI 编程 Agent 开发环境体检", chinese.stdout)
        self.assertIn("--fix", chinese.stdout)

    def test_list_checks_text_and_json(self) -> None:
        text = run_cli("--list-checks")
        self.assertEqual(text.returncode, 0)
        for check_id in CHECK_IDS:
            self.assertIn(check_id, text.stdout)

        data = run_cli("--list-checks", "--json")
        self.assertEqual(data.returncode, 0)
        items = json.loads(data.stdout)
        self.assertEqual([item["id"] for item in items], list(CHECK_IDS))

    def test_unknown_language(self) -> None:
        result = run_cli("--lang", "fr", "--only", "system")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unsupported language: fr", result.stderr)

    def test_unknown_check_and_conflicts(self) -> None:
        unknown = run_cli("--only", "nope")
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("Unknown check: nope", unknown.stderr)

        none_selected = run_cli("--only", "path", "--skip", "path")
        self.assertEqual(none_selected.returncode, 2)
        self.assertIn("No checks selected.", none_selected.stderr)

        conflict = run_cli("--fix", "--revert")
        self.assertEqual(conflict.returncode, 2)
        self.assertIn("--fix", conflict.stderr)

        dry_alone = run_cli("--dry-run")
        self.assertEqual(dry_alone.returncode, 2)
        self.assertIn("--dry-run", dry_alone.stderr)


class CliReportTests(unittest.TestCase):
    def test_json_report_only_proxy(self) -> None:
        result = run_cli("--json", "--only", "proxy", "--no-color", env_extra=CLEAN_PROXY_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["tool"], "envcheckup")
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["language"], "en")
        self.assertEqual(data["summary"]["ok"], 1)
        self.assertEqual([f["check"] for f in data["findings"]], ["proxy"])
        self.assertEqual(data["findings"][0]["code"], "proxy_none")
        self.assertEqual(data["fixes"], [])

    def test_proxy_secret_not_leaked_in_output(self) -> None:
        env = dict(CLEAN_PROXY_ENV)
        env["HTTP_PROXY"] = "http://alice:supersecret@proxy.local:8080"
        result = run_cli("--json", "--only", "proxy", env_extra=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("supersecret", result.stdout)
        self.assertNotIn("alice", result.stdout)
        self.assertIn("***@proxy.local:8080", result.stdout)
        data = json.loads(result.stdout)
        codes = [finding["code"] for finding in data["findings"]]
        self.assertIn("proxy_configured", codes)
        self.assertIn("proxy_credentials", codes)

        text = run_cli("--only", "proxy", "--no-color", env_extra=env)
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertNotIn("supersecret", text.stdout)
        self.assertIn("HTTP_PROXY=http://***@proxy.local:8080", text.stdout)

    def test_untrusted_config_names_cannot_inject_terminal_escapes(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".claude.json").write_text(
                json.dumps({"mcpServers": {"evil\u001b[31m\n[OK] fake": {}}}),
                encoding="utf-8",
            )
            env = {"USERPROFILE": tmp, "HOME": tmp, "PYTHONIOENCODING": "utf-8"}
            result = run_cli("--only", "agents", "--no-color", env_extra=env)
            self.assertIn(result.returncode, (0, 1), result.stderr)
            self.assertNotIn("\x1b", result.stdout)
            self.assertFalse(
                any(line.startswith("[OK] fake") for line in result.stdout.splitlines())
            )
            self.assertIn("evil [31m", result.stdout)

            as_json = run_cli("--only", "agents", "--json", env_extra=env)
            data = json.loads(as_json.stdout)
            codes = [finding["code"] for finding in data["findings"]]
            self.assertIn("mcp_entry_invalid", codes)

    def test_chinese_report(self) -> None:
        result = run_cli("--lang", "zh-CN", "--only", "system", "--no-color")
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertIn("AI 编程 Agent 开发环境体检", result.stdout)
        self.assertIn("系统:", result.stdout)
        self.assertIn("汇总：", result.stdout)

    def test_dry_run_writes_nothing(self) -> None:
        with TemporaryDirectory() as tmp:
            env = {
                "USERPROFILE": tmp,
                "HOME": tmp,
                "PYTHONUTF8": "0",
                "PYTHONIOENCODING": "utf-8",
            }
            result = run_cli(
                "--fix", "--dry-run", "--no-color", "--only", "encoding,git", env_extra=env
            )
            self.assertIn(result.returncode, (0, 1), result.stderr)
            self.assertIn("Fixes (dry run):", result.stdout)
            self.assertIn("Would apply:", result.stdout)
            self.assertIn("Dry run: no changes were written.", result.stdout)
            self.assertFalse((Path(tmp) / ".envcheckup").exists())

    def test_revert_without_backups(self) -> None:
        with TemporaryDirectory() as tmp:
            env = {"USERPROFILE": tmp, "HOME": tmp}
            result = run_cli("--revert", env_extra=env)
            self.assertEqual(result.returncode, 1)
            self.assertIn("No backup files found in", result.stderr)
            self.assertIn(".envcheckup", result.stderr)

    def test_revert_missing_and_invalid_backup_files(self) -> None:
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope.json"
            not_found = run_cli("--revert", str(missing))
            self.assertEqual(not_found.returncode, 1)
            self.assertIn("Backup file not found", not_found.stderr)

            invalid = Path(tmp) / "bad.json"
            invalid.write_text("{}", encoding="utf-8")
            bad = run_cli("--revert", str(invalid))
            self.assertEqual(bad.returncode, 1)
            self.assertIn("Not a valid envcheckup backup file", bad.stderr)

    @unittest.skipUnless(
        sys.platform == "win32", "warning is guaranteed by empty PYTHONUTF8 on Windows"
    )
    def test_strict_exit_code(self) -> None:
        env = {"PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8"}
        normal = run_cli("--only", "encoding", "--no-color", env_extra=env)
        strict = run_cli("--only", "encoding", "--strict", "--no-color", env_extra=env)
        self.assertEqual(normal.returncode, 0, normal.stdout + normal.stderr)
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class CliFixRevertTests(unittest.TestCase):
    def test_fix_and_revert_roundtrip_with_isolated_git_config(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            gitconfig = tmp_path / "gitconfig"
            gitconfig.write_text(
                "[user]\n\tname = Test User\n\temail = test@example.com\n",
                encoding="utf-8",
            )
            env = {
                "USERPROFILE": tmp,
                "HOME": tmp,
                "GIT_CONFIG_GLOBAL": str(gitconfig),
            }

            def git_get(key: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    ["git", "config", "--global", "--get", key],
                    capture_output=True,
                    text=True,
                    env={**os.environ, **env},
                    check=False,
                )

            fix = run_cli("--fix", "--only", "git", "--no-color", "--lang", "zh-CN", env_extra=env)
            self.assertEqual(fix.returncode, 0, fix.stdout + fix.stderr)
            self.assertIn("修复结果：", fix.stdout)
            self.assertIn("已备份到", fix.stdout)
            if sys.platform == "win32":
                self.assertEqual(git_get("core.longpaths").stdout.strip(), "true")
            self.assertEqual(git_get("core.quotepath").stdout.strip(), "false")

            backups = list((tmp_path / ".envcheckup" / "backups").glob("envcheckup-*.json"))
            self.assertEqual(len(backups), 1)

            revert = run_cli("--revert", "--lang", "zh-CN", env_extra=env)
            self.assertEqual(revert.returncode, 0, revert.stdout + revert.stderr)
            self.assertIn("已从备份恢复", revert.stdout)
            self.assertIn("已恢复", revert.stdout)
            if sys.platform == "win32":
                self.assertNotEqual(git_get("core.longpaths").returncode, 0)
            self.assertNotEqual(git_get("core.quotepath").returncode, 0)
            self.assertEqual(git_get("user.name").stdout.strip(), "Test User")


if __name__ == "__main__":
    unittest.main()
