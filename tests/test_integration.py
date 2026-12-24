"""Isolated integration tests that touch real Windows/git primitives safely.

- Registry: a temporary HKCU\\Software subkey is created and removed afterwards.
- Git: real ``git config --global`` is redirected to a temporary file via
  ``GIT_CONFIG_GLOBAL`` so the user's real global config is never touched.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from envcheckup import checks
from envcheckup.fixes import FixEngine, default_backup_dir, revert_from_file


class WindowsRegistryStoreTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows registry test")
    def test_store_roundtrip_in_temporary_subkey(self) -> None:
        import winreg

        from envcheckup.probes import WindowsUserEnvStore

        subkey = rf"Software\envcheckup-test-{os.getpid()}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey) as key:
            winreg.CloseKey(key)
        self.addCleanup(self._delete_tree, subkey)

        store = WindowsUserEnvStore(key_path=subkey)
        self.assertIsNone(store.read("PYTHONUTF8"))

        store.write("PYTHONUTF8", "1")
        self.assertEqual(store.read("PYTHONUTF8"), ("1", 1))

        store.write("Path", r"C:\A;C:\B", 2)
        self.assertEqual(store.read("Path"), (r"C:\A;C:\B", 2))

        store.delete("PYTHONUTF8")
        self.assertIsNone(store.read("PYTHONUTF8"))
        store.delete("PYTHONUTF8")  # deleting a missing value is a no-op

    @staticmethod
    def _delete_tree(subkey: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_ALL_ACCESS) as key:
                while True:
                    try:
                        child = winreg.EnumKey(key, 0)
                    except OSError:
                        break
                    winreg.DeleteKey(key, child)
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
        except OSError:
            pass


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class RealGitConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.config_file = self.tmp / "gitconfig"
        self.config_file.write_text(
            "[user]\n\tname = Test User\n\temail = test@example.com\n", encoding="utf-8"
        )
        self._old_global = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = str(self.config_file)
        self.addCleanup(self._restore_env)

    def _restore_env(self) -> None:
        if self._old_global is None:
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
        else:
            os.environ["GIT_CONFIG_GLOBAL"] = self._old_global

    def _git_get(self, key: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "config", "--global", "--get", key],
            capture_output=True,
            text=True,
            env=os.environ,
            check=False,
        )

    def test_probe_reads_and_writes_real_git_config(self) -> None:
        from envcheckup.probes import Probe

        probe = Probe(
            env=os.environ,
            home=self.tmp,
            platform_name=sys.platform,
            user_store=None,
        )
        self.assertEqual(probe.git_config_get("user.name"), "Test User")
        self.assertIsNone(probe.git_config_get("core.longpaths"))

        probe.set_git_config_global("core.longpaths", "true")
        self.assertEqual(self._git_get("core.longpaths").stdout.strip(), "true")
        probe.unset_git_config_global("core.longpaths")
        self.assertNotEqual(self._git_get("core.longpaths").returncode, 0)
        probe.unset_git_config_global("core.longpaths")  # already unset: no error

    @unittest.skipUnless(sys.platform == "win32", "git fixes differ per platform")
    def test_fix_engine_apply_and_revert_real_git(self) -> None:
        from envcheckup.probes import Probe

        probe = Probe(env=os.environ, home=self.tmp, platform_name="win32", user_store=None)
        before = {finding.code for finding in checks.check_git(probe)}
        self.assertIn("git_longpaths_off", before)
        self.assertIn("git_quotepath_on", before)

        backup_dir = default_backup_dir(self.tmp)
        results, backup = FixEngine(probe, backup_dir=backup_dir).apply(
            ["git_longpaths", "git_quotepath"]
        )
        self.assertEqual([r.status for r in results], ["applied", "applied"])
        self.assertEqual(self._git_get("core.longpaths").stdout.strip(), "true")
        self.assertEqual(self._git_get("core.quotepath").stdout.strip(), "false")

        after = {finding.code for finding in checks.check_git(probe)}
        self.assertIn("git_longpaths_on", after)
        self.assertIn("git_quotepath_off", after)

        assert backup is not None
        payload = json.loads(backup.read_text(encoding="utf-8"))
        self.assertEqual(
            [change["target"] for change in payload["changes"]],
            ["core.longpaths", "core.quotepath"],
        )

        reverted = revert_from_file(probe, backup)
        self.assertEqual([r.action for r in reverted], ["removed", "removed"])
        self.assertNotEqual(self._git_get("core.longpaths").returncode, 0)
        self.assertNotEqual(self._git_get("core.quotepath").returncode, 0)
        restored = {finding.code for finding in checks.check_git(probe)}
        self.assertIn("git_longpaths_off", restored)
        self.assertIn("git_quotepath_on", restored)


if __name__ == "__main__":
    unittest.main()
