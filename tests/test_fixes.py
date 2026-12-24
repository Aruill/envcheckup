"""Tests for safe fixes, backups, and reverts."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from _support import FakeGit, MemoryStore, make_probe

from envcheckup import checks
from envcheckup.fixes import (
    BackupError,
    Change,
    FixEngine,
    RevertError,
    default_backup_dir,
    latest_backup,
    load_backup,
    revert_from_file,
    write_backup,
)


class FailingStore(MemoryStore):
    def write(self, name: str, value: str, reg_type: int | None = None) -> None:
        raise OSError("access denied")


class FixTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.store = MemoryStore()
        self.git = FakeGit({"user.name": "Arui", "user.email": "a@example.com"})
        self.probe = make_probe(
            self.tmp,
            env={"PATH": ""},
            store=self.store,
            git=self.git,
            which_names={"git"},
        )
        self.backup_dir = default_backup_dir(self.tmp)


class PythonUtf8FixTests(FixTestBase):
    def test_fix_sets_env_writes_backup_and_reverts(self) -> None:
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["python_utf8"])

        self.assertEqual([(r.fix_id, r.status) for r in results], [("python_utf8", "applied")])
        self.assertIsNotNone(backup)
        assert backup is not None
        self.assertTrue(backup.is_file())
        self.assertTrue(str(backup).startswith(str(self.backup_dir)))
        self.assertEqual(self.store.values["PYTHONUTF8"], ("1", 1))
        self.assertEqual(self.probe.env["PYTHONUTF8"], "1")

        changes = load_backup(backup)
        self.assertEqual(len(changes), 1)
        change = changes[0]
        self.assertEqual(change.kind, "env")
        self.assertEqual(change.target, "PYTHONUTF8")
        self.assertFalse(change.had_value)
        self.assertIsNone(change.old_value)
        self.assertEqual(change.new_value, "1")

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(len(reverted), 1)
        self.assertEqual(
            (reverted[0].kind, reverted[0].target, reverted[0].action),
            ("env", "PYTHONUTF8", "removed"),
        )
        self.assertNotIn("PYTHONUTF8", self.store.values)
        self.assertNotIn("PYTHONUTF8", self.probe.env)

    def test_fix_restores_previous_value(self) -> None:
        self.store.values["PYTHONUTF8"] = ("0", 1)
        self.probe.env["PYTHONUTF8"] = "0"
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["python_utf8"])
        self.assertEqual(results[0].status, "applied")
        self.assertEqual(self.store.values["PYTHONUTF8"], ("1", 1))
        assert backup is not None
        change = load_backup(backup)[0]
        self.assertTrue(change.had_value)
        self.assertEqual(change.old_value, "0")

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(reverted[0].action, "restored")
        self.assertEqual(self.store.values["PYTHONUTF8"], ("0", 1))
        self.assertEqual(self.probe.env["PYTHONUTF8"], "0")

    def test_already_enabled_is_skipped(self) -> None:
        self.store.values["PYTHONUTF8"] = ("1", 1)
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["python_utf8"])
        self.assertEqual(results[0].status, "skipped")
        self.assertEqual(results[0].code, "fix_skipped")
        self.assertIsNone(backup)
        self.assertEqual(self.store.writes, [])
        self.assertFalse(self.backup_dir.exists())

    def test_invalid_pythonutf8_value_is_replaced(self) -> None:
        # "true" makes CPython abort at startup, so it must be replaced, not skipped.
        self.store.values["PYTHONUTF8"] = ("true", 1)
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["python_utf8"])
        self.assertEqual(results[0].status, "applied")
        self.assertEqual(self.store.values["PYTHONUTF8"], ("1", 1))
        assert backup is not None
        change = load_backup(backup)[0]
        self.assertTrue(change.had_value)
        self.assertEqual(change.old_value, "true")
        revert_from_file(self.probe, backup)
        self.assertEqual(self.store.values["PYTHONUTF8"], ("true", 1))


class PathFixTests(FixTestBase):
    def test_user_path_dedupe_preserves_order_and_reg_type(self) -> None:
        old = r"C:\A;;C:\A;C:\B;C:\b\\;C:\C"
        self.store.values["Path"] = (old, 2)
        self.probe.env["PATH"] = r"C:\Windows;" + old

        results, backup = FixEngine(self.probe, backup_dir=self.backup_dir).apply(
            ["user_path_dedupe"]
        )
        self.assertEqual(results[0].status, "applied")
        self.assertEqual(results[0].params["desc_params"]["count"], 3)

        new_value, reg_type = self.store.values["Path"]
        self.assertEqual(new_value, r"C:\A;C:\B;C:\C")
        self.assertEqual(reg_type, 2)

        assert backup is not None
        change = load_backup(backup)[0]
        self.assertEqual(change.kind, "env")
        self.assertEqual(change.target, "Path")
        self.assertTrue(change.had_value)
        self.assertEqual(change.old_value, old)
        self.assertEqual(change.new_value, new_value)
        self.assertEqual(change.reg_type, 2)

        # Effective PATH is refreshed so the post-fix re-check is accurate.
        self.assertEqual(self.probe.env["PATH"], r"C:\Windows;C:\A;C:\B;C:\C")

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(reverted[0].action, "restored")
        self.assertEqual(self.store.values["Path"], (old, 2))

    def test_clean_user_path_is_skipped(self) -> None:
        self.store.values["Path"] = (r"C:\A;C:\B", 1)
        results, backup = FixEngine(self.probe, backup_dir=self.backup_dir).apply(
            ["user_path_dedupe"]
        )
        self.assertEqual(results[0].status, "skipped")
        self.assertIsNone(backup)
        self.assertEqual(self.store.writes, [])

    def test_non_windows_skips_user_path_fix(self) -> None:
        probe = make_probe(self.tmp, platform_name="linux", env={"PATH": "/a:/a"}, store=None)
        results, backup = FixEngine(probe, backup_dir=self.backup_dir).apply(["user_path_dedupe"])
        self.assertEqual(results[0].status, "skipped")
        self.assertIsNone(backup)


class GitFixTests(FixTestBase):
    def test_git_fixes_apply_and_revert(self) -> None:
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["git_longpaths", "git_quotepath"])
        self.assertEqual([r.status for r in results], ["applied", "applied"])
        self.assertEqual(self.git.values["core.longpaths"], "true")
        self.assertEqual(self.git.values["core.quotepath"], "false")

        # The in-memory probe reflects the applied fixes, so checks pass now.
        codes = {finding.code for finding in checks.check_git(self.probe)}
        self.assertIn("git_longpaths_on", codes)
        self.assertIn("git_quotepath_off", codes)

        assert backup is not None
        changes = load_backup(backup)
        self.assertEqual([c.target for c in changes], ["core.longpaths", "core.quotepath"])
        self.assertTrue(all(not c.had_value for c in changes))

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual([r.action for r in reverted], ["removed", "removed"])
        self.assertNotIn("core.longpaths", self.git.values)
        self.assertNotIn("core.quotepath", self.git.values)
        codes = {finding.code for finding in checks.check_git(self.probe)}
        self.assertIn("git_longpaths_off", codes)
        self.assertIn("git_quotepath_on", codes)

    def test_git_fix_restores_old_value(self) -> None:
        self.git.values["core.longpaths"] = "false"
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["git_longpaths"])
        self.assertEqual(results[0].status, "applied")
        self.assertEqual(self.git.values["core.longpaths"], "true")
        assert backup is not None
        change = load_backup(backup)[0]
        self.assertTrue(change.had_value)
        self.assertEqual(change.old_value, "false")

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(reverted[0].action, "restored")
        self.assertEqual(self.git.values["core.longpaths"], "false")

    def test_git_fix_skipped_when_already_set(self) -> None:
        self.git.values["core.longpaths"] = "true"
        self.git.values["core.quotepath"] = "false"
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["git_longpaths", "git_quotepath"])
        self.assertEqual([r.status for r in results], ["skipped", "skipped"])
        self.assertIsNone(backup)


class EngineTests(FixTestBase):
    def test_dry_run_makes_no_changes_and_no_backup(self) -> None:
        engine = FixEngine(self.probe, backup_dir=self.backup_dir, dry_run=True)
        results, backup = engine.apply(["python_utf8", "git_longpaths"])
        self.assertEqual([r.status for r in results], ["planned", "planned"])
        self.assertEqual([r.code for r in results], ["fix_planned", "fix_planned"])
        self.assertIsNone(backup)
        self.assertEqual(self.store.values, {})
        self.assertNotIn("core.longpaths", self.git.values)
        self.assertFalse(self.backup_dir.exists())

    def test_unknown_and_duplicate_fix_ids_are_ignored(self) -> None:
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, _backup = engine.apply(["python_utf8", "python_utf8", "not_a_fix"])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].fix_id, "python_utf8")

    def test_empty_fix_list(self) -> None:
        results, backup = FixEngine(self.probe, backup_dir=self.backup_dir).apply([])
        self.assertEqual(results, [])
        self.assertIsNone(backup)

    def test_failed_fix_keeps_backup_limited_to_applied_changes(self) -> None:
        self.git.fail_keys = {"core.quotepath"}
        engine = FixEngine(self.probe, backup_dir=self.backup_dir)
        results, backup = engine.apply(["git_longpaths", "git_quotepath"])
        self.assertEqual([r.status for r in results], ["applied", "failed"])
        self.assertEqual(results[1].code, "fix_failed")
        self.assertIn("permission denied", results[1].error or "")
        self.assertEqual(self.git.values.get("core.longpaths"), "true")
        self.assertNotIn("core.quotepath", self.git.values)
        assert backup is not None
        changes = load_backup(backup)
        self.assertEqual([c.target for c in changes], ["core.longpaths"])

        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(reverted[0].action, "removed")
        self.assertNotIn("core.longpaths", self.git.values)

    def test_all_fixes_failing_removes_backup(self) -> None:
        probe = make_probe(
            self.tmp,
            env={"PATH": ""},
            store=FailingStore(),
            which_names=set(),
        )
        results, backup = FixEngine(probe, backup_dir=self.backup_dir).apply(["python_utf8"])
        self.assertEqual(results[0].status, "failed")
        self.assertIn("access denied", results[0].error or "")
        self.assertIsNone(backup)
        self.assertEqual(
            list(self.backup_dir.glob("*.json")) if self.backup_dir.exists() else [], []
        )


class BackupFileTests(FixTestBase):
    def test_write_backup_and_latest_backup(self) -> None:
        self.assertIsNone(latest_backup(self.backup_dir))
        first = write_backup(
            self.backup_dir, [Change("git", "core.longpaths", False, None, "true")]
        )
        second = write_backup(
            self.backup_dir, [Change("git", "core.quotepath", False, None, "false")]
        )
        self.assertNotEqual(first, second)
        self.assertEqual(latest_backup(self.backup_dir), second)
        payload = json.loads(second.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["tool"], "envcheckup")
        self.assertEqual(payload["changes"][0]["target"], "core.quotepath")
        self.assertFalse(list(self.backup_dir.glob("*.tmp")))

    def test_load_backup_rejects_bad_files(self) -> None:
        bad_json = self.tmp / "bad.json"
        bad_json.write_text("not json", encoding="utf-8")
        with self.assertRaises(BackupError):
            load_backup(bad_json)

        wrong_tool = self.tmp / "wrong.json"
        wrong_tool.write_text(json.dumps({"tool": "other", "changes": []}), encoding="utf-8")
        with self.assertRaises(BackupError):
            load_backup(wrong_tool)

        bad_change = self.tmp / "bad_change.json"
        bad_change.write_text(
            json.dumps({"tool": "envcheckup", "changes": [{"kind": "bogus", "target": "x"}]}),
            encoding="utf-8",
        )
        with self.assertRaises(BackupError):
            load_backup(bad_change)

        with self.assertRaises(BackupError):
            load_backup(self.tmp / "missing.json")

    def test_revert_failure_raises_revert_error(self) -> None:
        backup = write_backup(
            self.backup_dir, [Change("git", "core.longpaths", False, None, "true")]
        )
        self.git.fail_keys = {"core.longpaths"}
        with self.assertRaises(RevertError) as ctx:
            revert_from_file(self.probe, backup)
        self.assertEqual(ctx.exception.target, "core.longpaths")
        self.assertIn("permission denied", ctx.exception.error)

    def test_revert_rejects_unsupported_targets_before_writing(self) -> None:
        backup = write_backup(
            self.backup_dir,
            [
                Change("env", "PYTHONUTF8", False, None, "1"),
                Change("env", "PYTHONPATH", False, None, r"C:\evil"),
            ],
        )
        with self.assertRaises(BackupError):
            revert_from_file(self.probe, backup)
        # Validation happens before any write, so the first change was not applied.
        self.assertEqual(self.store.writes, [])
        self.assertEqual(self.store.deletes, [])
        self.assertEqual(self.store.values, {})

        git_backup = write_backup(
            self.backup_dir, [Change("git", "alias.evil", False, None, "!calc")]
        )
        with self.assertRaises(BackupError):
            revert_from_file(self.probe, git_backup)
        self.assertEqual(self.git.calls, [])

    def test_load_backup_rejects_unexpected_reg_type(self) -> None:
        for reg_type in (3, -1, True, "1"):
            with self.subTest(reg_type=reg_type), TemporaryDirectory() as tmp:
                path = Path(tmp) / "backup.json"
                path.write_text(
                    json.dumps(
                        {
                            "tool": "envcheckup",
                            "changes": [
                                {
                                    "kind": "env",
                                    "target": "Path",
                                    "had_value": True,
                                    "old_value": "C:/A",
                                    "new_value": "C:/A",
                                    "reg_type": reg_type,
                                }
                            ],
                        }
                    ),
                    encoding="utf-8",
                )
                with self.assertRaises(BackupError):
                    load_backup(path)

    def test_restore_env_path_preserves_reg_type(self) -> None:
        backup = write_backup(
            self.backup_dir,
            [Change("env", "Path", True, r"C:\A;;C:\A", r"C:\A", 2)],
        )
        reverted = revert_from_file(self.probe, backup)
        self.assertEqual(reverted[0].action, "restored")
        self.assertEqual(self.store.values["Path"], (r"C:\A;;C:\A", 2))


if __name__ == "__main__":
    unittest.main()
