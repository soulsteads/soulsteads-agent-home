import unittest

from soulsteads.core import HomeError
from soulsteads.settings import _change, _secret_check, catalog
from soulsteads.settings_formats import (
    delete_jsonc,
    parse_jsonc,
    parse_toml,
    update_jsonc,
    update_toml,
)


class SettingsFormatTests(unittest.TestCase):
    def test_jsonc_parse_comments_and_trailing_commas(self):
        text = '{\n  // retained note\n  "model": "old",\n}\n'
        self.assertEqual(parse_jsonc(text), {"model": "old"})

    def test_jsonc_line_comments_end_at_bare_cr(self):
        for text in (
            '{\r  // note\r  "model": "old"\r}\r',
            '{\n  // note\r  "model": "old",\n  "keep": true\n}',
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_jsonc(text)["model"], "old")

    def test_jsonc_identical_update_preserves_original_value_text(self):
        text = '{\n  "compaction": {\n    // keep this comment\n    "auto": false\n  }\n}\n'
        self.assertEqual(
            update_jsonc(text, [(('compaction',), {"auto": False})]), text
        )

    def test_jsonc_update_retains_unrelated_comments(self):
        text = '{\n  // user note\n  "model": "old",\n  "keep": true\n}\n'
        changed = update_jsonc(text, [(("model",), "new")])
        self.assertIn("// user note", changed)
        self.assertEqual(parse_jsonc(changed)["model"], "new")
        self.assertTrue(parse_jsonc(changed)["keep"])

    def test_toml_round_trip_retains_comments(self):
        text = '# top note\nmodel = "old"\n\n[extra]\n# keep note\nx = 1\n'
        changed = update_toml(text, [(("model",), "new")])
        self.assertIn("# top note", changed)
        self.assertIn("# keep note", changed)
        self.assertEqual(parse_toml(changed)["model"], "new")

    def test_toml_table_replacement_keeps_trailing_comment_and_spacing(self):
        text = (
            '[mcp_servers.audit]\ncommand = "x"\nargs = ["a"]\n\n'
            '# unowned note\n[profiles.p]\nv = 1\n'
        )
        changed = update_toml(
            text, [(("mcp_servers", "audit"), {"command": "x", "args": ["b"]})]
        )
        self.assertEqual(changed, text.replace('"a"', '"b"'))
        dropped = update_toml(changed, [(("mcp_servers", "audit"), {"command": "y"})])
        self.assertIn("# unowned note\n[profiles.p]", dropped)
        self.assertNotIn("args", parse_toml(dropped)["mcp_servers"]["audit"])

    def test_jsonc_insert_and_unset(self):
        original = '{\n  // preserve this\n  "keep": true\n}\n'
        inserted = update_jsonc(original, [(("model",), "x")])
        self.assertIn("// preserve this", inserted)
        self.assertEqual(parse_jsonc(inserted)["model"], "x")
        deleted = delete_jsonc(inserted, ("model",))
        self.assertNotIn('"model"', deleted)
        self.assertTrue(parse_jsonc(deleted)["keep"])

    def test_jsonc_insertion_preserves_local_line_endings(self):
        for newline in ("\n", "\r\n"):
            for lines, pointer in (
                (['{', '  // keep', '  "old": true', '}', ''], ("new",)),
                (['{', '  // keep', '  "nested": {}', '}', ''], ("nested", "new")),
                (['{"nested": {}}', ''], ("nested", "new")),
            ):
                with self.subTest(newline=newline, pointer=pointer, lines=lines):
                    original = newline.join(lines)
                    changed = update_jsonc(original, [(pointer, "value")])
                    self.assertEqual(changed.count(newline), original.count(newline) + 2)
                    self.assertNotIn("\n", changed.replace(newline, ""))
                    self.assertNotIn("\r", changed.replace(newline, ""))
                    expected = parse_jsonc(original)
                    target = expected if len(pointer) == 1 else expected[pointer[0]]
                    target[pointer[-1]] = "value"
                    self.assertEqual(parse_jsonc(changed), expected)
                    if "// keep" in original:
                        self.assertIn("// keep" + newline, changed)

    def test_jsonc_insert_after_trailing_comma(self):
        changed = update_jsonc('{"old": 1,}', [(("new",), 2)])
        self.assertEqual(parse_jsonc(changed), {"old": 1, "new": 2})

    def test_jsonc_insert_after_value_block_comment_without_trailing_comma(self):
        for text in (
            '{"old": 1 /* value note */}',
            '{"old": 1 /* value note */,}',
        ):
            with self.subTest(text=text):
                changed = update_jsonc(text, [(("new",), 2)])
                self.assertIn("/* value note */", changed)
                self.assertEqual(parse_jsonc(changed), {"old": 1, "new": 2})

    def test_jsonc_delete_last_member_preserves_previous_inline_comment(self):
        text = (
            '{\n  "autoupdate": false, // Retain this note.\n'
            '  "model": "fixture/model"\n}\n'
        )
        changed = delete_jsonc(text, ("model",))
        self.assertIn("// Retain this note.\n", changed)
        self.assertEqual(parse_jsonc(changed), {"autoupdate": False})

    def test_jsonc_rejects_malformed_documents(self):
        with self.assertRaises(HomeError):
            parse_jsonc("{ broken }")
        with self.assertRaisesRegex(HomeError, "^invalid JSON/JSONC settings$") as caught:
            parse_jsonc('{"x":1,"x":2}')
        self.assertIs(type(caught.exception.__cause__), ValueError)
        self.assertEqual(str(caught.exception.__cause__), "duplicate JSON object key")

    def test_catalog_versions_and_capabilities(self):
        self.assertEqual(catalog("codex")["capabilities"]["reasoning"], True)
        with self.assertRaises(HomeError):
            catalog("codex", version="unknown")
        with self.assertRaises(HomeError):
            _change({"op": "set", "path": "@provider", "value": "x"}, "claude")

    def test_credentials_are_rejected_in_nested_and_argv_values(self):
        userinfo = "user:password"
        for value in (
            {"headers": {"Authorization": "Bearer secret-value"}},
            {"args": ["--token", "secret-value"]},
            {"url": f"https://{userinfo}@example.invalid/path"},
            {"provider": {"options": {"apiKey": "literal"}}},
        ):
            with self.assertRaises(HomeError):
                _secret_check(value)
        _secret_check({"provider": {"options": {"apiKey": "${API_KEY}"}}})

    def test_toml_unset_round_trip(self):
        from soulsteads.settings_formats import delete_toml

        original = '# note\nmodel = "old"\nother = true\n'
        changed = delete_toml(original, [("model",)])
        self.assertIn("# note", changed)
        self.assertNotIn("model =", changed)
        self.assertTrue(parse_toml(changed)["other"])

    def test_toml_parser_is_lazy_optional_dependency(self):
        parsed = parse_toml('model = "x"\n')
        self.assertEqual(parsed["model"], "x")


if __name__ == "__main__":
    unittest.main()
