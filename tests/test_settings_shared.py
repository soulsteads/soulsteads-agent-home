"""Native settings must respect canonical shared-setting ownership."""

import json
import tempfile
import tomllib
import unittest
from pathlib import Path

from soulsteads import core, native_config, settings


class SettingsSharedOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve())
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def home(self, runtime):
        home = core.create("shared-settings", runtime, path=self.root / runtime)
        native_config.configure_shared(home, {"model": "canonical-model"})
        return home

    @staticmethod
    def native(home, runtime):
        paths = {
            "codex": ".codex/config.toml",
            "pi": ".pi/settings.json",
            "claude": ".claude/settings.json",
            "opencode": "opencode.json",
        }
        text = (home / paths[runtime]).read_text()
        return tomllib.loads(text) if runtime == "codex" else json.loads(text)

    def test_preview_rejects_conflicting_owned_model_for_every_runtime(self):
        for runtime in ("codex", "pi", "claude", "opencode"):
            with self.subTest(runtime=runtime):
                home = self.home(runtime)
                key = "defaultModel" if runtime == "pi" else "model"
                with self.assertRaisesRegex(core.HomeError, r"config --shared-json"):
                    settings.plan_changes(
                        home,
                        runtime,
                        [{"op": "set", "path": "/" + key, "value": "native-conflict"}],
                    )

    def test_canonical_reconciliation_and_unrelated_native_edit_remain_allowed(self):
        home = self.home("codex")
        native_path = home / ".codex/config.toml"
        native_path.write_text(native_path.read_text().replace("canonical-model", "native-drift"))
        plan = settings.plan_changes(
            home,
            "codex",
            [
                {"op": "set", "path": "/model", "value": "canonical-model"},
                {"op": "set", "path": "/custom_native_only", "value": "kept"},
            ],
        )
        settings.apply_plan(home, plan)
        native = self.native(home, "codex")
        self.assertEqual(native["model"], "canonical-model")
        self.assertEqual(native["custom_native_only"], "kept")

    def test_shared_mcp_conflicts_are_blocked_but_other_native_server_is_editable(self):
        home = core.create("shared-mcp", "codex", path=self.root / "codex-mcp")
        native_config.configure_shared(
            home,
            {"mcp": {"canonical": {"command": "echo", "args": ["one"]}}},
        )
        with self.assertRaisesRegex(core.HomeError, r"config --shared-json"):
            settings.plan_changes(
                home,
                "codex",
                [
                    {
                        "op": "set",
                        "path": "/mcp_servers/canonical/command",
                        "value": "different",
                    }
                ],
            )
        plan = settings.plan_changes(
            home,
            "codex",
            [
                {
                    "op": "set",
                    "path": "/mcp_servers/native_only/command",
                    "value": "local-command",
                }
            ],
        )
        settings.apply_plan(home, plan)
        native = self.native(home, "codex")
        self.assertEqual(native["mcp_servers"]["canonical"]["command"], "echo")
        self.assertEqual(native["mcp_servers"]["native_only"]["command"], "local-command")

    def test_unsetting_canonically_owned_model_is_rejected(self):
        home = self.home("opencode")
        with self.assertRaisesRegex(core.HomeError, r"config --shared-json"):
            settings.plan_changes(
                home, "opencode", [{"op": "unset", "path": "/model"}]
            )

    def test_saved_apply_rechecks_current_canonical_ownership(self):
        home = self.home("claude")
        plan = settings.plan_changes(
            home,
            "claude",
            [{"op": "set", "path": "/model", "value": "canonical-model"}],
        )
        manifest_path = home / "soulsteads.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["shared_settings"]["model"] = "new-canonical-model"
        manifest_path.write_text(json.dumps(manifest) + "\n")
        before = (home / ".claude/settings.json").read_bytes()
        with self.assertRaises(core.HomeError):
            settings.apply_plan(home, plan)
        self.assertEqual((home / ".claude/settings.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
