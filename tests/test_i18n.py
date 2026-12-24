"""Tests for localized messages and help strings."""

from __future__ import annotations

import re
import string
import unittest

from _support import SRC

from envcheckup import i18n
from envcheckup.models import CHECK_IDS


def placeholders(text: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


class I18nTests(unittest.TestCase):
    def test_all_messages_have_both_languages(self) -> None:
        for code in i18n.all_message_codes():
            with self.subTest(code=code):
                entry = i18n._MESSAGES[code]
                self.assertIn("en", entry)
                self.assertIn("zh-CN", entry)
                for lang in ("en", "zh-CN"):
                    title, hint = entry[lang]
                    self.assertTrue(title.strip())
                    if hint is not None:
                        self.assertTrue(hint.strip())

    def test_placeholders_match_between_languages(self) -> None:
        for code in i18n.all_message_codes():
            en_title, en_hint = i18n._MESSAGES[code]["en"]
            zh_title, zh_hint = i18n._MESSAGES[code]["zh-CN"]
            with self.subTest(code=code):
                self.assertEqual(placeholders(en_title), placeholders(zh_title))
                self.assertEqual(en_hint is None, zh_hint is None)
                if en_hint is not None and zh_hint is not None:
                    self.assertEqual(placeholders(en_hint), placeholders(zh_hint))

    def test_ui_strings_have_both_languages(self) -> None:
        for key, entry in i18n._UI.items():
            with self.subTest(key=key):
                self.assertIn("en", entry)
                self.assertIn("zh-CN", entry)
                self.assertEqual(placeholders(entry["en"]), placeholders(entry["zh-CN"]))

    def test_check_info_and_help_are_complete(self) -> None:
        for check in CHECK_IDS:
            for lang in i18n.LANGS:
                title, description = i18n.check_info(check, lang)
                self.assertTrue(title.strip(), (check, lang))
                self.assertTrue(description.strip(), (check, lang))
        for lang in i18n.LANGS:
            for key, text in i18n.help_text(lang).items():
                self.assertTrue(text.strip(), (lang, key))

    def test_every_code_used_in_checks_and_fixes_exists(self) -> None:
        source = (SRC / "envcheckup" / "checks.py").read_text(encoding="utf-8") + (
            SRC / "envcheckup" / "fixes.py"
        ).read_text(encoding="utf-8")
        literals = set(re.findall(r'"([a-z][a-z0-9_]+)"', source))
        literals |= set(re.findall(r"'([a-z][a-z0-9_]+)'", source))
        used = {code for code in literals if i18n.has_message(code)}
        self.assertTrue(used)
        missing = sorted(code for code in used if not i18n.has_message(code))
        self.assertEqual(missing, [])
        self.assertIn("path_duplicates", used)
        self.assertIn("fix_applied", used)

    def test_no_unused_message_codes(self) -> None:
        source = (SRC / "envcheckup" / "checks.py").read_text(encoding="utf-8") + (
            SRC / "envcheckup" / "fixes.py"
        ).read_text(encoding="utf-8")
        literals = set(re.findall(r'"([a-z][a-z0-9_]+)"', source))
        literals |= set(re.findall(r"'([a-z][a-z0-9_]+)'", source))
        used = {code for code in literals if i18n.has_message(code)}
        unused = sorted(set(i18n.all_message_codes()) - used)
        self.assertEqual(unused, [])

    def test_normalize_lang(self) -> None:
        for value in ("zh", "zh-CN", "zh_CN", "ZH-cn", "cn"):
            self.assertEqual(i18n.normalize_lang(value), "zh-CN", value)
        for value in ("en", "en-US", "EN", None, "", "fr"):
            self.assertEqual(i18n.normalize_lang(value), "en", value)
        self.assertTrue(i18n.is_supported_lang("zh-CN"))
        self.assertTrue(i18n.is_supported_lang("en"))
        self.assertFalse(i18n.is_supported_lang("fr"))

    def test_missing_param_does_not_raise(self) -> None:
        title, _ = i18n.message("console_codepage", "en", {})
        self.assertIn("{cp}", title)
        title_zh, _ = i18n.message("console_codepage", "zh-CN", {})
        self.assertIn("{cp}", title_zh)

    def test_resolved_messages_are_localized(self) -> None:
        en, en_hint = i18n.message("console_codepage", "en", {"cp": 936})
        zh, zh_hint = i18n.message("console_codepage", "zh-CN", {"cp": 936})
        self.assertIn("936", en)
        self.assertIn("936", zh)
        self.assertIn("UTF-8", en)
        self.assertNotEqual(en, zh)
        self.assertIsNotNone(en_hint)
        self.assertIsNotNone(zh_hint)


if __name__ == "__main__":
    unittest.main()
