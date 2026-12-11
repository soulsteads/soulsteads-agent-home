"""Portable settings profile ownership and merge regressions (synthetic Homes)."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from soulsteads import core, native_config, settings


class SettingsProfileRegressionTests(unittest.TestCase):
    def setUp(self):
        old_umask = os.umask(0o077)
        self.addCleanup(os.umask, old_umask)
        self.tmp = tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve())
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.count = 0

    def home(self, runtime, automation=None):
        self.count += 1
        home = core.create(f"profile-{self.count}", runtime, path=self.root / str(self.count))
        if automation is not None:
            native_config.sync(
                home,
                hindsight={
                    "url": f"http://127.0.0.1:9/mcp/profile-{self.count}/",
                    "token_env": "SYNTHETIC_TOKEN",
                },
                automation=automation,
            )
        return home

    def test_claude_export_omits_managed_groups_and_import_preserves_destination_groups(self):
        automation = {"recall": True, "retain": True}
        source = self.home("claude", automation)
        destination = self.home("claude", {"recall": True, "retain": False})
        source_value = json.loads((source / ".claude/settings.json").read_text())
        source_value["model"] = "sonnet"
        source_value["hooks"]["PreToolUse"] = [
            {"hooks": [{"type": "command", "command": "printf portable"}]}
        ]
        (source / ".claude/settings.json").write_text(json.dumps(source_value) + "\n")
        destination_before = json.loads((destination / ".claude/settings.json").read_text())
        profile = settings.export_profile(source, "claude")
        self.assertNotIn("UserPromptSubmit", profile["settings"].get("hooks", {}))
        self.assertNotIn("Stop", profile["settings"].get("hooks", {}))
        omitted = {item["path"] for item in profile["omissions"]}
        self.assertIn("/hooks/UserPromptSubmit", omitted)
        self.assertIn("/hooks/Stop", omitted)
        plan = settings.plan_import(destination, "claude", profile)
        settings.apply_plan(destination, json.loads(json.dumps(plan)))
        actual = json.loads((destination / ".claude/settings.json").read_text())
        self.assertEqual(actual["model"], "sonnet")
        self.assertEqual(actual["hooks"]["UserPromptSubmit"], destination_before["hooks"]["UserPromptSubmit"])
        self.assertNotIn("Stop", actual["hooks"])
        self.assertEqual(actual["hooks"]["PreToolUse"], source_value["hooks"]["PreToolUse"])

    def test_codex_export_omits_generated_hooks_flag_but_keeps_user_owned_flag(self):
        automation = {"recall": True, "retain": False}
        generated = self.home("codex", automation)
        self.assertTrue(settings.get_setting(generated, "codex", "/features/hooks")["value"])
        profile = settings.export_profile(generated, "codex")
        self.assertNotIn("hooks", profile["settings"].get("features", {}))
        self.assertIn("/features/hooks", {item["path"] for item in profile["omissions"]})
        destination = self.home("codex")
        plan = settings.plan_changes(destination, "codex", [
            {"op": "set", "path": "/features/hooks", "value": False},
        ])
        settings.apply_plan(destination, plan)
        plan = settings.plan_import(destination, "codex", profile)
        settings.apply_plan(destination, plan)
        self.assertIs(settings.get_setting(destination, "codex", "/features/hooks")["value"], False)
        user_owned = self.home("codex")
        plan = settings.plan_changes(
            user_owned, "codex", [{"op": "set", "path": "/features/hooks", "value": True}]
        )
        settings.apply_plan(user_owned, json.loads(json.dumps(plan)))
        user_profile = settings.export_profile(user_owned, "codex")
        self.assertIs(user_profile["settings"]["features"]["hooks"], True)
        self.assertNotIn("/features/hooks", {item["path"] for item in user_profile["omissions"]})

    def test_opencode_v2_server_entries_merge_by_name_and_flat_legacy_stays_supported(self):
        source = self.home("opencode")
        destination = self.home("opencode")
        source_servers = {
            "incoming": {"type": "local", "command": ["/usr/bin/true"], "disabled": True},
            "replace": {"type": "local", "command": ["/usr/bin/new"], "disabled": True},
        }
        destination_servers = {
            "existing": {"type": "local", "command": ["/usr/bin/keep"], "disabled": True},
            "replace": {"type": "local", "command": ["/usr/bin/old"], "disabled": True},
        }
        (source / "opencode.json").write_text(json.dumps({"mcp": {"servers": source_servers}}) + "\n")
        (destination / "opencode.json").write_text(json.dumps({"mcp": {"servers": destination_servers, "other": 1}}) + "\n")
        profile = settings.export_profile(source, "opencode")
        plan = settings.plan_import(destination, "opencode", profile)
        changes = plan["changes"]
        self.assertEqual({change["path"] for change in changes}, {"/mcp/servers/incoming", "/mcp/servers/replace"})
        settings.apply_plan(destination, json.loads(json.dumps(plan)))
        actual = json.loads((destination / "opencode.json").read_text())
        self.assertEqual(actual["mcp"]["servers"]["existing"], destination_servers["existing"])
        self.assertEqual(actual["mcp"]["servers"]["replace"], source_servers["replace"])
        self.assertEqual(actual["mcp"]["servers"]["incoming"], source_servers["incoming"])
        self.assertEqual(actual["mcp"]["other"], 1)

        # Legacy OpenCode profiles put server names directly below mcp.
        legacy = dict(profile)
        legacy["settings"] = {"mcp": {"servers": source_servers["incoming"]}}
        legacy_plan = settings.plan_import(self.home("opencode"), "opencode", legacy)
        self.assertEqual([change["path"] for change in legacy_plan["changes"]], ["/mcp/servers"])


if __name__ == "__main__":
    unittest.main()
