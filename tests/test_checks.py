"""Tests for the read-only diagnostic checks."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from _support import FakeGit, MemoryStore, make_probe

from envcheckup import checks
from envcheckup.models import Finding


def by_code(findings: list[Finding], code: str) -> list[Finding]:
    return [finding for finding in findings if finding.code == code]


def codes(findings: list[Finding]) -> set[str]:
    return {finding.code for finding in findings}


class HelperTests(unittest.TestCase):
    def test_parse_version(self) -> None:
        from envcheckup.probes import parse_version, version_str

        self.assertEqual(parse_version("git version 2.56.0.windows.1"), (2, 56, 0))
        self.assertEqual(parse_version("Python 3.13.17"), (3, 13, 17))
        self.assertEqual(parse_version("v20.18.3"), (20, 18, 3))
        self.assertEqual(parse_version("10.8.2"), (10, 8, 2))
        self.assertIsNone(parse_version("no digits here"))
        self.assertIsNone(parse_version(None))
        self.assertEqual(version_str((2, 56, 0)), "2.56.0")
        self.assertEqual(version_str(None), "unknown")

    def test_dedupe_path_entries_windows(self) -> None:
        from envcheckup.probes import dedupe_path_entries

        entries = [r"C:\Tools", "", r"C:\Tools\\", r"C:\Windows", "  ", r"c:\tools"]
        kept, removed = dedupe_path_entries(entries, {}, "win32")
        self.assertEqual(kept, [r"C:\Tools", r"C:\Windows"])
        self.assertEqual(removed, 4)

    def test_dedupe_path_entries_posix(self) -> None:
        from envcheckup.probes import dedupe_path_entries

        entries = ["/usr/bin", "/usr/bin/", "", "/bin"]
        kept, removed = dedupe_path_entries(entries, {}, "linux")
        self.assertEqual(kept, ["/usr/bin", "/bin"])
        self.assertEqual(removed, 2)

    def test_expand_vars(self) -> None:
        from envcheckup.probes import expand_vars

        env = {"SystemRoot": r"C:\Windows", "HOME": "/home/me"}
        self.assertEqual(expand_vars(r"%SystemRoot%\System32", env), r"C:\Windows\System32")
        self.assertEqual(expand_vars("$HOME/bin", env), "/home/me/bin")
        self.assertEqual(expand_vars("${HOME}/bin", env), "/home/me/bin")
        self.assertEqual(expand_vars("%UNKNOWN%/x", {}), "%UNKNOWN%/x")


class SystemAndEncodingTests(unittest.TestCase):
    def test_system_console_code_page(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp))
            probe.console_output_cp = lambda: 936  # type: ignore[method-assign]
            findings = checks.check_system(probe)
            self.assertEqual(findings[0].code, "console_codepage")
            self.assertEqual(findings[0].severity, "warn")
            self.assertEqual(findings[0].params["cp"], 936)

            probe.console_output_cp = lambda: 65001  # type: ignore[method-assign]
            self.assertEqual(checks.check_system(probe)[0].code, "console_utf8_ok")

            probe.console_output_cp = lambda: None  # type: ignore[method-assign]
            self.assertEqual(checks.check_system(probe)[0].code, "console_cp_unknown")

    def test_system_non_windows(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux")
            findings = checks.check_system(probe)
            self.assertEqual([f.code for f in findings], ["system_not_windows"])

    def test_encoding_windows_missing_utf8(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), env={})
            probe.system_acp = lambda: 936  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            missing = by_code(findings, "utf8_env_missing")[0]
            self.assertEqual(missing.severity, "warn")
            self.assertEqual(missing.fix_id, "python_utf8")
            legacy = by_code(findings, "acp_legacy")[0]
            self.assertEqual(legacy.params["cp"], 936)

    def test_encoding_utf8_enabled(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), env={"PYTHONUTF8": "1"})
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            self.assertEqual(codes(findings), {"utf8_env_ok"})
            self.assertIsNone(findings[0].fix_id)

    def test_encoding_zero_is_disabled_and_empty_is_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), env={"PYTHONUTF8": "0"})
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            disabled = by_code(findings, "utf8_env_disabled")[0]
            self.assertEqual(disabled.severity, "warn")
            self.assertEqual(disabled.fix_id, "python_utf8")

            probe = make_probe(Path(tmp), env={"PYTHONUTF8": ""})
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            self.assertIn("utf8_env_missing", codes(findings))

    def test_encoding_invalid_pythonutf8_value_is_fail(self) -> None:
        # CPython aborts startup for any non-empty value other than "0" or "1".
        for value in ("true", "yes", " 1", "01", "false", "2"):
            with self.subTest(value=value), TemporaryDirectory() as tmp:
                probe = make_probe(Path(tmp), env={"PYTHONUTF8": value})
                probe.system_acp = lambda: 65001  # type: ignore[method-assign]
                findings = checks.check_encoding(probe)
                invalid = by_code(findings, "utf8_env_invalid")[0]
                self.assertEqual(invalid.severity, "fail")
                self.assertEqual(invalid.fix_id, "python_utf8")
                self.assertEqual(invalid.params["value"], value[:32])
                self.assertNotIn("utf8_env_ok", codes(findings))

    def test_encoding_persisted_user_value_is_considered_on_windows(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            store = MemoryStore({"PYTHONUTF8": ("1", 1)})
            probe = make_probe(tmp_path, env={}, store=store)
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            ok = by_code(findings, "utf8_env_ok_pending")[0]
            self.assertEqual(ok.severity, "ok")
            self.assertIsNone(ok.fix_id)

            store = MemoryStore({"PYTHONUTF8": ("0", 1)})
            probe = make_probe(tmp_path, env={}, store=store)
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            self.assertIn("utf8_env_disabled", codes(checks.check_encoding(probe)))

            # A persisted invalid value breaks new terminals even if this shell overrides it.
            store = MemoryStore({"PYTHONUTF8": ("true", 1)})
            probe = make_probe(tmp_path, env={"PYTHONUTF8": "1"}, store=store)
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            invalid = by_code(findings, "utf8_env_invalid")[0]
            self.assertEqual(invalid.severity, "fail")
            self.assertEqual(invalid.params["value"], "true")

    def test_encoding_posix_locale(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux", env={"LANG": "C.UTF-8"})
            findings = checks.check_encoding(probe)
            self.assertIn("locale_utf8", codes(findings))
            self.assertIn("utf8_env_missing", codes(findings))

            probe = make_probe(Path(tmp), platform_name="linux", env={"LANG": "C"})
            findings = checks.check_encoding(probe)
            self.assertIn("locale_non_utf8", codes(findings))

            probe = make_probe(Path(tmp), platform_name="linux", env={})
            non_utf8 = by_code(checks.check_encoding(probe), "locale_non_utf8")[0]
            self.assertEqual(non_utf8.params["detail"], "LANG is not set")

    def test_encoding_non_utf8_pythonioencoding_is_warned(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), env={"PYTHONUTF8": "1", "PYTHONIOENCODING": "gbk"})
            probe.system_acp = lambda: 65001  # type: ignore[method-assign]
            findings = checks.check_encoding(probe)
            warned = by_code(findings, "pythonioencoding_non_utf8")[0]
            self.assertEqual(warned.severity, "warn")
            self.assertEqual(warned.params["value"], "gbk")
            self.assertIsNone(warned.fix_id)

            for value in ("utf-8", "UTF-8:replace", "utf8", ":replace"):
                probe = make_probe(Path(tmp), env={"PYTHONUTF8": "1", "PYTHONIOENCODING": value})
                probe.system_acp = lambda: 65001  # type: ignore[method-assign]
                self.assertNotIn("pythonioencoding_non_utf8", codes(checks.check_encoding(probe)))


class PathTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.a = self.tmp / "a"
        self.b = self.tmp / "b"
        self.a.mkdir()
        self.b.mkdir()

    def _linux_probe(self, path_value: str):
        """Probe simulating a POSIX PATH; uses relative names so drive colons do not split."""
        old_cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, old_cwd)
        return make_probe(self.tmp, platform_name="linux", env={"PATH": path_value})

    def test_windows_user_path_duplicates_are_fixable(self) -> None:
        store = MemoryStore({"Path": (f"{self.a};;{self.a};{self.b}", 2)})
        probe = make_probe(self.tmp, env={"PATH": f"{self.a};{self.a};;{self.b}"}, store=store)
        findings = checks.check_path(probe)
        dups = by_code(findings, "path_duplicates")
        self.assertEqual(len(dups), 1)
        self.assertEqual(dups[0].severity, "warn")
        self.assertEqual(dups[0].fix_id, "user_path_dedupe")
        self.assertEqual(dups[0].params["count"], 1)
        empties = by_code(findings, "path_empty")
        self.assertEqual(len(empties), 1)
        self.assertEqual(empties[0].fix_id, "user_path_dedupe")
        self.assertNotIn("path_missing", codes(findings))
        self.assertNotIn("path_ok", codes(findings))

    def test_duplicates_outside_user_path_are_manual(self) -> None:
        store = MemoryStore({"Path": (f"{self.a};{self.b}", 2)})
        probe = make_probe(self.tmp, env={"PATH": f"{self.a};{self.a};{self.b}"}, store=store)
        findings = checks.check_path(probe)
        dups = by_code(findings, "path_duplicates_manual")
        self.assertEqual(len(dups), 1)
        self.assertIsNone(dups[0].fix_id)
        self.assertEqual(dups[0].severity, "warn")

    def test_posix_duplicates_and_empty_are_manual(self) -> None:
        probe = self._linux_probe("a:a::b")
        findings = checks.check_path(probe)
        self.assertEqual(codes(findings), {"path_duplicates_manual", "path_empty_manual"})
        for finding in findings:
            self.assertIsNone(finding.fix_id)
            self.assertEqual(finding.severity, "warn")

    def test_healthy_path(self) -> None:
        probe = self._linux_probe("a:b")
        findings = checks.check_path(probe)
        self.assertEqual([f.code for f in findings], ["path_ok"])
        self.assertEqual(findings[0].severity, "ok")
        self.assertEqual(findings[0].params["count"], 2)

    def test_empty_path_fails(self) -> None:
        for value in ("", ";", "  "):
            with self.subTest(value=value):
                probe = make_probe(self.tmp, env={"PATH": value})
                findings = checks.check_path(probe)
                self.assertEqual([f.code for f in findings], ["path_empty_all"])
                self.assertEqual(findings[0].severity, "fail")

    def test_missing_folder_reported(self) -> None:
        probe = self._linux_probe("a:does-not-exist")
        findings = checks.check_path(probe)
        reported = by_code(findings, "path_missing")[0]
        self.assertEqual(reported.params["count"], 1)
        self.assertIn("does-not-exist", reported.params["sample"])
        self.assertEqual(reported.severity, "warn")

    def test_too_long_path_reported(self) -> None:
        long_value = "a:" + "x" * 2100
        probe = self._linux_probe(long_value)
        findings = checks.check_path(probe)
        too_long = by_code(findings, "path_too_long")[0]
        self.assertEqual(too_long.params["length"], len(long_value))


class GitTests(unittest.TestCase):
    def test_git_configured_and_fixable_defaults(self) -> None:
        with TemporaryDirectory() as tmp:
            git = FakeGit({"user.name": "Arui", "user.email": "a@example.com"})
            probe = make_probe(Path(tmp), store=MemoryStore(), git=git, which_names={"git"})
            findings = checks.check_git(probe)
            identity = by_code(findings, "git_identity_ok")[0]
            self.assertEqual(identity.severity, "ok")
            self.assertEqual(identity.params["name"], "Arui")
            longpaths = by_code(findings, "git_longpaths_off")[0]
            self.assertEqual(longpaths.fix_id, "git_longpaths")
            self.assertEqual(longpaths.severity, "warn")
            quotepath = by_code(findings, "git_quotepath_on")[0]
            self.assertEqual(quotepath.fix_id, "git_quotepath")
            self.assertIn("git_autocrlf_unset", codes(findings))

    def test_git_partial_identity_and_enabled_settings(self) -> None:
        with TemporaryDirectory() as tmp:
            git = FakeGit(
                {
                    "user.name": "Arui",
                    "core.longpaths": "true",
                    "core.quotepath": "false",
                    "core.autocrlf": "input",
                }
            )
            probe = make_probe(Path(tmp), store=MemoryStore(), git=git, which_names={"git"})
            findings = checks.check_git(probe)
            missing = by_code(findings, "git_identity_missing")[0]
            self.assertEqual(missing.params["missing"], "user.email")
            self.assertEqual(by_code(findings, "git_longpaths_on")[0].severity, "ok")
            self.assertEqual(by_code(findings, "git_quotepath_off")[0].severity, "ok")
            self.assertEqual(by_code(findings, "git_autocrlf_set")[0].params["value"], "input")

    def test_git_non_windows_skips_longpaths(self) -> None:
        with TemporaryDirectory() as tmp:
            git = FakeGit({"user.name": "A", "user.email": "a@b.c"})
            probe = make_probe(Path(tmp), platform_name="linux", git=git, which_names={"git"})
            findings = checks.check_git(probe)
            self.assertNotIn("git_longpaths_off", codes(findings))
            self.assertNotIn("git_longpaths_on", codes(findings))

    def test_git_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), store=MemoryStore(), which_names=set())
            findings = checks.check_git(probe)
            self.assertEqual([f.code for f in findings], ["git_unavailable"])
            self.assertEqual(findings[0].severity, "info")


class ToolsTests(unittest.TestCase):
    def test_tool_versions_outdated_and_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names={"git"})
            versions = {
                "git": ((2, 56, 0), "git"),
                "python": ((3, 13, 1), "py"),
                "node": ((18, 19, 0), "node"),
                "gh": ((2, 101, 0), "gh"),
            }
            probe.tool_version = lambda commands: versions.get(commands[0])  # type: ignore[method-assign]
            findings = checks.check_tools(probe)
            self.assertEqual(by_code(findings, "tool_ok")[0].params["tool"], "git")
            self.assertEqual(by_code(findings, "tool_ok")[1].params["tool"], "python")
            outdated = by_code(findings, "tool_outdated")[0]
            self.assertEqual(outdated.params["tool"], "node")
            self.assertEqual(outdated.params["version"], "18.19.0")
            self.assertEqual(outdated.params["min_version"], "20")
            missing_tools = {f.params["tool"] for f in by_code(findings, "tool_missing")}
            self.assertEqual(missing_tools, {"npm", "uv"})
            for finding in by_code(findings, "tool_missing"):
                self.assertEqual(finding.severity, "warn")
                self.assertIn("winget", finding.params["install"])

    def test_missing_git_is_fail(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names=set())
            probe.tool_version = lambda commands: None  # type: ignore[method-assign]
            findings = checks.check_tools(probe)
            git_missing = next(f for f in findings if f.params.get("tool") == "git")
            self.assertEqual(git_missing.severity, "fail")
            self.assertEqual(git_missing.code, "tool_missing")

    def test_python_commands_per_platform_and_install_hints(self) -> None:
        with TemporaryDirectory() as tmp:
            seen: list[list[str]] = []

            def fake_tool_version(commands: list[str]):
                seen.append(list(commands))
                return None

            probe = make_probe(Path(tmp), platform_name="linux", which_names=set())
            probe.tool_version = fake_tool_version  # type: ignore[method-assign]
            findings = checks.check_tools(probe)
            self.assertIn(["python3", "python"], seen)
            git_missing = next(f for f in findings if f.params.get("tool") == "git")
            self.assertIn("https://", git_missing.params["install"])

    def test_npm_global_bin_missing_from_path(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            prefix = tmp_path / "npm-prefix"
            prefix.mkdir()
            versions = {
                "git": ((2, 56, 0), "git"),
                "npm": ((10, 8, 2), "npm"),
            }
            probe = make_probe(tmp_path, which_names={"git", "npm"})
            probe.tool_version = lambda commands: versions.get(  # type: ignore[method-assign]
                commands[0]
            )
            probe.run = lambda cmd, timeout=5: SimpleNamespace(  # type: ignore[method-assign]
                returncode=0, stdout=str(prefix) + "\n", stderr=""
            )
            findings = checks.check_tools(probe)
            warned = by_code(findings, "npm_bin_not_in_path")[0]
            self.assertEqual(warned.severity, "warn")
            self.assertIn("npm-prefix", warned.params["dir"])

            probe_on_path = make_probe(
                tmp_path, env={"PATH": str(prefix) + ";"}, which_names={"npm"}
            )
            probe_on_path.tool_version = lambda commands: (  # type: ignore[method-assign]
                ((10, 8, 2), "npm") if commands[0] == "npm" else None
            )
            probe_on_path.run = lambda cmd, timeout=5: SimpleNamespace(  # type: ignore[method-assign]
                returncode=0, stdout=str(prefix) + "\n", stderr=""
            )
            self.assertNotIn("npm_bin_not_in_path", codes(checks.check_tools(probe_on_path)))

            probe_failed = make_probe(tmp_path, which_names={"npm"})
            probe_failed.tool_version = lambda commands: (  # type: ignore[method-assign]
                ((10, 8, 2), "npm") if commands[0] == "npm" else None
            )
            probe_failed.run = lambda cmd, timeout=5: SimpleNamespace(  # type: ignore[method-assign]
                returncode=1, stdout="", stderr="error"
            )
            self.assertNotIn("npm_bin_not_in_path", codes(checks.check_tools(probe_failed)))


class ProxyTests(unittest.TestCase):
    def test_credentials_are_redacted_and_invalid_reported(self) -> None:
        with TemporaryDirectory() as tmp:
            env = {
                "HTTPS_PROXY": "http://alice:supersecret@proxy.local:8080",
                "http_proxy": "socks5://127.0.0.1:1080",
                "ALL_PROXY": "not a url",
            }
            probe = make_probe(Path(tmp), platform_name="linux", env=env)
            findings = checks.check_proxy(probe)
            configured = by_code(findings, "proxy_configured")[0]
            detail = configured.params["detail"]
            self.assertIn("HTTPS_PROXY=http://***@proxy.local:8080", detail)
            self.assertIn("HTTP_PROXY=socks5://127.0.0.1:1080", detail)
            self.assertEqual(by_code(findings, "proxy_credentials")[0].params["var"], "HTTPS_PROXY")
            self.assertEqual(by_code(findings, "proxy_invalid")[0].params["var"], "ALL_PROXY")
            rendered = json.dumps([(f.code, f.params) for f in findings])
            self.assertNotIn("supersecret", rendered)
            self.assertNotIn("alice", rendered)

    def test_ca_bundles(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bundle = tmp_path / "ca.pem"
            bundle.write_text("cert", encoding="utf-8")
            missing = tmp_path / "missing.pem"
            probe = make_probe(
                tmp_path,
                platform_name="linux",
                env={"SSL_CERT_FILE": str(bundle), "NODE_EXTRA_CA_CERTS": str(missing)},
            )
            findings = checks.check_proxy(probe)
            ok = by_code(findings, "ca_bundle_ok")[0]
            self.assertEqual(ok.params["var"], "SSL_CERT_FILE")
            self.assertEqual(ok.severity, "ok")
            bad = by_code(findings, "ca_bundle_missing")[0]
            self.assertEqual(bad.severity, "fail")
            self.assertEqual(bad.params["var"], "NODE_EXTRA_CA_CERTS")
            self.assertIn("missing.pem", bad.params["path"])

            # A directory is not a usable CA bundle file.
            directory = tmp_path / "cert-dir"
            directory.mkdir()
            probe = make_probe(
                tmp_path, platform_name="linux", env={"CURL_CA_BUNDLE": str(directory)}
            )
            findings = checks.check_proxy(probe)
            self.assertEqual(
                by_code(findings, "ca_bundle_missing")[0].params["var"], "CURL_CA_BUNDLE"
            )
            self.assertNotIn("ca_bundle_ok", codes(findings))

    def test_no_proxy_variables(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux", env={})
            findings = checks.check_proxy(probe)
            self.assertEqual([f.code for f in findings], ["proxy_none"])

    def test_parse_proxy_variants(self) -> None:
        self.assertIsNone(checks._parse_proxy("http://"))
        self.assertIsNone(checks._parse_proxy("ftp://host:21"))
        self.assertIsNone(checks._parse_proxy("http://host:bad"))
        # Paths are accepted but never displayed, so proxy URLs cannot leak extra data.
        self.assertEqual(checks._parse_proxy("http://host:21/ok"), ("http://host:21", False))
        self.assertEqual(checks._parse_proxy("http://host:21"), ("http://host:21", False))
        self.assertEqual(checks._parse_proxy("socks5://[::1]:1080"), ("socks5://[::1]:1080", False))
        self.assertEqual(
            checks._parse_proxy("http://u:p@[::1]:8080"), ("http://***@[::1]:8080", True)
        )

    def test_proxy_without_local_no_proxy_is_warned(self) -> None:
        with TemporaryDirectory() as tmp:
            base = {"HTTPS_PROXY": "http://proxy.local:8080"}
            probe = make_probe(Path(tmp), platform_name="linux", env=base)
            findings = checks.check_proxy(probe)
            self.assertIn("proxy_no_localhost", codes(findings))
            self.assertEqual(by_code(findings, "proxy_no_localhost")[0].severity, "warn")

            for value in (
                "localhost,127.0.0.1,::1",
                "*",
                "example.com,localhost:3000",
                "127.0.0.1,example.com",
                "[::1]:8080",
                ".localhost",
                "*.localhost",
            ):
                probe = make_probe(
                    Path(tmp), platform_name="linux", env={**base, "NO_PROXY": value}
                )
                self.assertNotIn("proxy_no_localhost", codes(checks.check_proxy(probe)), value)

            probe = make_probe(
                Path(tmp), platform_name="linux", env={**base, "NO_PROXY": "example.com"}
            )
            self.assertIn("proxy_no_localhost", codes(checks.check_proxy(probe)))

            # Without a configured proxy, NO_PROXY coverage is irrelevant.
            probe = make_probe(Path(tmp), platform_name="linux", env={"NO_PROXY": "example.com"})
            self.assertNotIn("proxy_no_localhost", codes(checks.check_proxy(probe)))


class AgentTests(unittest.TestCase):
    def _write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_no_cli_no_configs(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names=set())
            findings = checks.check_agents(probe)
            self.assertIn("agent_cli_none", codes(findings))
            self.assertIn("config_none", codes(findings))

    def test_valid_and_invalid_configs(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(
                home / ".config" / "opencode" / "opencode.jsonc",
                """{
  // JSONC comments are allowed here
  "mcp": {
    "local-ok": {"type": "local", "command": ["node", "server.js"], "env": {"API_KEY": "sk-secret-value"}},
    "remote-ok": {"type": "remote", "url": "https://example.com/mcp", /* trailing comma below */},
    "broken": {"type": "remote"},
  },
}
""",
            )
            self._write(
                home / ".codex" / "config.toml",
                """[mcp_servers.ok]
command = "npx"
args = ["-y", "server"]

[mcp_servers.bad]
args = ["oops"]
""",
            )
            self._write(
                home / ".claude.json",
                json.dumps(
                    {
                        "mcpServers": {
                            "c1": {"command": "node", "env": {"TOKEN": "tok-secret"}},
                            "c2": {"url": "https://x"},
                        }
                    }
                ),
            )
            self._write(home / ".claude" / "settings.json", '{"enabledPlugins": {}}')

            probe = make_probe(home, which_names={"codex", "claude"})
            findings = checks.check_agents(probe)

            cli_names = {f.params["agent"] for f in by_code(findings, "agent_cli_ok")}
            self.assertEqual(cli_names, {"codex", "claude"})
            self.assertNotIn("agent_cli_none", codes(findings))

            invalid = {f.params["agent"]: f for f in by_code(findings, "mcp_entry_invalid")}
            self.assertEqual(set(invalid), {"OpenCode", "Codex CLI"})
            self.assertEqual(invalid["OpenCode"].params["names"], "broken")
            self.assertEqual(invalid["Codex CLI"].params["names"], "bad")
            self.assertEqual(invalid["OpenCode"].severity, "warn")

            config_ok = by_code(findings, "config_ok")
            self.assertEqual(len(config_ok), 1)
            self.assertEqual(config_ok[0].params["agent"], "Claude Code")
            self.assertEqual(config_ok[0].params["mcp_count"], 2)
            self.assertEqual(len(by_code(findings, "config_ok_plain")), 1)

            rendered = json.dumps([(f.code, f.params) for f in findings])
            self.assertNotIn("sk-secret-value", rendered)
            self.assertNotIn("tok-secret", rendered)

    def test_invalid_json_is_fail(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(home / ".claude.json", "{ not valid json")
            probe = make_probe(home, which_names={"claude"})
            findings = checks.check_agents(probe)
            invalid = by_code(findings, "config_invalid")[0]
            self.assertEqual(invalid.severity, "fail")
            self.assertEqual(invalid.params["fmt"], "JSON")
            self.assertIn("line 1", invalid.params["error"])

    def test_mcp_section_wrong_type(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(home / ".claude.json", '{"mcpServers": []}')
            probe = make_probe(home, which_names={"claude"})
            findings = checks.check_agents(probe)
            section = by_code(findings, "mcp_section_invalid")[0]
            self.assertEqual(section.severity, "warn")
            self.assertEqual(section.params["key"], "mcpServers")

    def test_invalid_mcp_type_flagged(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(
                home / ".config" / "opencode" / "opencode.json",
                '{"mcp": {"x": {"type": "weird", "command": "a"}}}',
            )
            probe = make_probe(home, which_names=set())
            findings = checks.check_agents(probe)
            invalid = by_code(findings, "mcp_entry_invalid")[0]
            self.assertEqual(invalid.params["names"], "x")

    def test_codex_invalid_toml(self) -> None:
        if checks.tomllib is None:  # pragma: no cover - Python < 3.11
            self.skipTest("tomllib not available")
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(home / ".codex" / "config.toml", "this is = not toml")
            probe = make_probe(home, which_names=set())
            findings = checks.check_agents(probe)
            invalid = by_code(findings, "config_invalid")[0]
            self.assertEqual(invalid.params["fmt"], "TOML")
            self.assertEqual(invalid.severity, "fail")

    def test_toml_parser_unavailable(self) -> None:
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write(home / ".codex" / "config.toml", "[mcp_servers.ok]\ncommand = 'x'\n")
            probe = make_probe(home, which_names=set())
            with mock.patch.object(checks, "tomllib", None):
                findings = checks.check_agents(probe)
            self.assertIn("toml_parser_unavailable", codes(findings))

    def test_strip_jsonc_preserves_urls(self) -> None:
        text = '{"url": "http://x//y", // comment\n "a": [1, 2,], /* block */ }'
        parsed = json.loads(checks.strip_jsonc(text))
        self.assertEqual(parsed["url"], "http://x//y")
        self.assertEqual(parsed["a"], [1, 2])


class ShellTests(unittest.TestCase):
    def test_windows_policy_restricted_and_long_paths_off(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names={"powershell", "wt"})
            probe.powershell_policy = lambda: "Restricted"  # type: ignore[method-assign]
            probe.long_paths_enabled = lambda: False  # type: ignore[method-assign]
            findings = checks.check_shell(probe)
            self.assertEqual(by_code(findings, "ps_policy_restricted")[0].severity, "warn")
            self.assertEqual(by_code(findings, "long_paths_off")[0].severity, "warn")
            self.assertEqual(by_code(findings, "terminal_wt_ok")[0].severity, "ok")

    def test_windows_policy_ok(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names={"powershell"})
            probe.powershell_policy = lambda: "RemoteSigned"  # type: ignore[method-assign]
            probe.long_paths_enabled = lambda: True  # type: ignore[method-assign]
            findings = checks.check_shell(probe)
            self.assertEqual(by_code(findings, "ps_policy_ok")[0].severity, "ok")
            self.assertEqual(by_code(findings, "long_paths_on")[0].severity, "ok")
            self.assertEqual(by_code(findings, "terminal_wt_missing")[0].severity, "info")

    def test_windows_unknown_values(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), which_names=set())
            probe.powershell_policy = lambda: None  # type: ignore[method-assign]
            probe.long_paths_enabled = lambda: None  # type: ignore[method-assign]
            findings = checks.check_shell(probe)
            self.assertIn("ps_policy_unknown", codes(findings))
            self.assertIn("long_paths_unknown", codes(findings))

    def test_non_windows(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux")
            self.assertEqual([f.code for f in checks.check_shell(probe)], ["shell_not_windows"])


class RunChecksTests(unittest.TestCase):
    def test_only_runs_selected_checks(self) -> None:
        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux", env={"PATH": ""})
            findings = checks.run_checks(probe, ["system"])
            self.assertEqual({f.check for f in findings}, {"system"})

    def test_check_exception_becomes_finding(self) -> None:
        def boom(probe):
            raise ValueError("boom")

        with TemporaryDirectory() as tmp:
            probe = make_probe(Path(tmp), platform_name="linux")
            with mock.patch.dict(checks.CHECKS, {"system": boom}):
                findings = checks.run_checks(probe, ["system"])
            self.assertEqual(findings[0].code, "check_error")
            self.assertEqual(findings[0].severity, "fail")
            self.assertIn("ValueError: boom", findings[0].params["error"])


if __name__ == "__main__":
    unittest.main()
