"""Tests for text and JSON rendering."""

from __future__ import annotations

import json
import unittest

from _support import ROOT  # noqa: F401

from envcheckup import __version__, render
from envcheckup.models import CHECK_IDS, Finding, FixResult, RevertResult

CONTEXT = {"os": "Windows-11", "python": "3.13.17", "terminal": "Windows Terminal"}


class TextRenderTests(unittest.TestCase):
    def test_findings_hints_summary_and_no_ansi(self) -> None:
        findings = [
            Finding("encoding", "utf8_env_missing", "warn", fix_id="python_utf8"),
            Finding(
                "proxy",
                "proxy_configured",
                "info",
                {"detail": "HTTPS_PROXY=http://***@p:8080"},
            ),
            Finding("tools", "tool_ok", "ok", {"tool": "git", "version": "2.56.0"}),
            Finding(
                "tools",
                "tool_missing",
                "fail",
                {"tool": "git", "install": "winget install --id Git.Git -e"},
            ),
        ]
        text = render.render_text(findings, CONTEXT, "en", color=False)
        self.assertIn(f"envcheckup {__version__}", text)
        self.assertIn("environment checkup for AI coding agents", text)
        self.assertIn("Python UTF-8 mode is not enabled", text)
        self.assertIn("[fixable]", text)
        self.assertIn("hint: Run `envcheckup --fix`", text)
        self.assertIn("Summary: 1 ok, 1 info, 1 warn, 1 fail | 1 fixable with --fix", text)
        self.assertIn("Run `envcheckup --fix` to apply safe fixes.", text)
        self.assertNotIn("\x1b[", text)

    def test_zh_text_and_ansi_color(self) -> None:
        findings = [Finding("system", "console_codepage", "warn", {"cp": 936})]
        plain = render.render_text(findings, CONTEXT, "zh-CN", color=False)
        colored = render.render_text(findings, CONTEXT, "zh-CN", color=True)
        self.assertIn("AI 编程 Agent 开发环境体检", plain)
        self.assertIn("控制台输出代码页是 936", plain)
        self.assertIn("汇总：0 项通过，0 项提示，1 项警告，0 项失败", plain)
        self.assertNotIn("\x1b[", plain)
        self.assertIn("\x1b[33m", colored)
        self.assertIn("\x1b[0m", colored)

    def test_fix_sections(self) -> None:
        findings = [Finding("encoding", "utf8_env_missing", "warn", fix_id="python_utf8")]
        results = [
            FixResult(
                "python_utf8",
                "fix_applied",
                {"desc_code": "fixdesc_python_utf8", "desc_params": {}},
                "applied",
            ),
            FixResult(
                "user_path_dedupe",
                "fix_failed",
                {
                    "desc_code": "fixdesc_user_path_dedupe",
                    "desc_params": {"count": 2},
                    "error": "access denied",
                },
                "failed",
                "access denied",
            ),
        ]
        text = render.render_text(
            findings,
            CONTEXT,
            "en",
            fix_results=results,
            backup_path="C:/backups/b.json",
            fix_attempted=True,
        )
        self.assertIn("Fixes:", text)
        self.assertIn("[applied] Applied: set user environment variable PYTHONUTF8=1.", text)
        self.assertIn(
            "[failed] Failed: remove 2 duplicate/empty entries from user PATH (access denied).",
            text,
        )
        self.assertIn("Backup saved to C:/backups/b.json. Undo with `envcheckup --revert`.", text)
        self.assertNotIn("Run `envcheckup --fix` to apply safe fixes.", text)

    def test_dry_run_and_nothing_to_fix(self) -> None:
        findings = [Finding("encoding", "utf8_env_missing", "warn", fix_id="python_utf8")]
        planned = [
            FixResult(
                "python_utf8",
                "fix_planned",
                {"desc_code": "fixdesc_python_utf8", "desc_params": {}},
                "planned",
            )
        ]
        dry = render.render_text(
            findings,
            CONTEXT,
            "en",
            fix_results=planned,
            dry_run=True,
            fix_attempted=True,
        )
        self.assertIn("Fixes (dry run):", dry)
        self.assertIn("[planned] Would apply: set user environment variable PYTHONUTF8=1.", dry)
        self.assertIn("Dry run: no changes were written.", dry)

        nothing = render.render_text(findings, CONTEXT, "en", fix_results=[], fix_attempted=True)
        self.assertIn("Nothing to fix.", nothing)

    def test_skipped_fix_line(self) -> None:
        result = FixResult(
            "user_path_dedupe",
            "fix_skipped",
            {"desc_code": "fixdesc_user_path_dedupe", "desc_params": {"count": 0}},
            "skipped",
        )
        text = render.render_text([], CONTEXT, "en", fix_results=[result], fix_attempted=True)
        self.assertIn(
            "[skipped] Skipped (nothing to change): remove 0 duplicate/empty entries from user PATH.",
            text,
        )

    def test_control_characters_are_sanitized(self) -> None:
        findings = [
            Finding(
                "agents",
                "mcp_entry_invalid",
                "warn",
                {
                    "agent": "Claude Code",
                    "path": "~/.claude.json",
                    "count": 1,
                    "names": "evil\x1b[31m\n  [OK] fake",
                },
            )
        ]
        context = {
            "os": "Windows\x1b]0;owned\x07",
            "python": "3.13.17",
            "terminal": "wt\n[OK] fake",
        }
        text = render.render_text(findings, context, "en", color=False)
        for ch in ("\x1b", "\x07"):
            self.assertNotIn(ch, text)
        self.assertIn("evil [31m", text)
        lines = text.splitlines()
        self.assertFalse(any(line.startswith("  [OK] fake") for line in lines))

        backup = "C:/b\x1b]52;c;ZQ==\x07.json"
        results = [
            FixResult(
                "python_utf8",
                "fix_applied",
                {"desc_code": "fixdesc_python_utf8", "desc_params": {}},
                "applied",
            )
        ]
        fixed = render.render_text(
            findings,
            context,
            "en",
            fix_results=results,
            backup_path=backup,
            fix_attempted=True,
        )
        self.assertNotIn("\x1b", fixed)
        self.assertNotIn("\x07", fixed)

        reverted = render.render_revert_text(
            [RevertResult("env", "PYTHONUTF8\x1b[31m", "removed")], backup, "en"
        )
        self.assertNotIn("\x1b", reverted)
        self.assertNotIn("\x07", reverted)
        self.assertIn("environment variable PYTHONUTF8 [31m", reverted)


class JsonRenderTests(unittest.TestCase):
    def test_json_report_structure(self) -> None:
        findings = [
            Finding("encoding", "utf8_env_missing", "warn", fix_id="python_utf8"),
            Finding("path", "path_ok", "ok", {"count": 3}),
        ]
        results = [
            FixResult(
                "python_utf8",
                "fix_applied",
                {"desc_code": "fixdesc_python_utf8", "desc_params": {}},
                "applied",
            )
        ]
        raw = render.render_json(
            findings,
            CONTEXT,
            "zh-CN",
            fix_results=results,
            backup_path="C:/backups/b.json",
            fix_attempted=True,
        )
        data = json.loads(raw)
        self.assertEqual(data["tool"], "envcheckup")
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["language"], "zh-CN")
        self.assertTrue(data["generated_at"].endswith("Z"))
        self.assertEqual(data["context"], CONTEXT)
        self.assertEqual(data["summary"], {"ok": 1, "info": 0, "warn": 1, "fail": 0, "fixable": 1})
        first = data["findings"][0]
        self.assertEqual(first["check"], "encoding")
        self.assertEqual(first["severity"], "warn")
        self.assertEqual(first["code"], "utf8_env_missing")
        self.assertIn("PYTHONUTF8", first["title"])
        self.assertTrue(first["fixable"])
        self.assertEqual(first["fix_id"], "python_utf8")
        self.assertEqual(data["findings"][1]["hint"], None)
        self.assertFalse(data["findings"][1]["fixable"])

        self.assertEqual(len(data["fixes"]), 1)
        self.assertEqual(data["fixes"][0]["fix_id"], "python_utf8")
        self.assertEqual(data["fixes"][0]["status"], "applied")
        self.assertIn("PYTHONUTF8=1", data["fixes"][0]["description"])
        self.assertIsNone(data["fixes"][0]["error"])
        self.assertEqual(data["backup"], "C:/backups/b.json")
        self.assertFalse(data["dry_run"])
        self.assertTrue(data["fix_attempted"])

    def test_json_without_fixes(self) -> None:
        raw = render.render_json([Finding("proxy", "proxy_none", "ok")], CONTEXT, "en")
        data = json.loads(raw)
        self.assertEqual(data["fixes"], [])
        self.assertIsNone(data["backup"])
        self.assertFalse(data["fix_attempted"])

    def test_revert_output(self) -> None:
        results = [
            RevertResult("env", "PYTHONUTF8", "removed"),
            RevertResult("git", "core.longpaths", "restored"),
        ]
        text = render.render_revert_text(results, "C:/b.json", "en")
        self.assertIn("Reverted from backup: C:/b.json", text)
        self.assertIn("[removed] environment variable PYTHONUTF8", text)
        self.assertIn("[restored] Git setting core.longpaths", text)
        self.assertIn("Restored 2 change(s).", text)

        text_zh = render.render_revert_text(results, "C:/b.json", "zh-CN")
        self.assertIn("已从备份恢复：C:/b.json", text_zh)
        self.assertIn("已移除", text_zh)
        self.assertIn("已恢复", text_zh)
        self.assertIn("环境变量 PYTHONUTF8", text_zh)
        self.assertIn("Git 设置 core.longpaths", text_zh)

        data = json.loads(render.render_revert_json(results, "C:/b.json", "en"))
        self.assertEqual(data["reverted_from"], "C:/b.json")
        self.assertEqual(len(data["restored"]), 2)
        self.assertEqual(
            data["restored"][0],
            {"kind": "env", "target": "PYTHONUTF8", "action": "removed"},
        )

    def test_checks_listing(self) -> None:
        text = render.render_checks_text("en")
        self.assertIn("Available checks:", text)
        for check_id in CHECK_IDS:
            self.assertIn(check_id, text)

        data = json.loads(render.render_checks_json("zh-CN"))
        self.assertEqual(len(data), len(CHECK_IDS))
        self.assertEqual(data[0]["id"], "system")
        self.assertIn("控制台", data[0]["title"])
        self.assertTrue(data[0]["description"])


if __name__ == "__main__":
    unittest.main()
