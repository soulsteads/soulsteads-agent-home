"""Hermes import acceptance uses synthetic profiles only."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from soulsteads import core, hermes_import
from soulsteads.hermes_import import ImportErrorSafe, import_profile, inspect_source, review_import


class HermesImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.source = self.root / "hermes"
        self.source.mkdir(mode=0o700)
        (self.source / "SOUL.md").write_text("# Synthetic identity\n")
        (self.source / "config.yaml").write_text("{}\n")
        self.destination = self.root / "new-home"

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_empty_config_remains_a_plain_import_and_verifies(self):
        from soulsteads.verification import verify_home

        inspected = inspect_source("helper", self.source)
        self.assertEqual(inspected["unsupported"], [])
        applied = import_profile("helper", self.source, path=self.destination)
        self.assertEqual(applied["status"], "imported")
        self.assertEqual(verify_home(self.destination)["status"], "passed")

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_cli_review_binds_destination_and_choices_before_creating_a_home(self):
        target = self.root / "new-parent" / "reviewed-home"
        source_bytes = b"model:\n  api_key: SYNTHETIC_PRIVATE_REFERENCE\n"
        (self.source / "config.yaml").write_bytes(source_bytes)
        (self.source / ".env").write_text("SYNTHETIC_ENV_REFERENCE=retained-by-source\n")
        (self.source / "AGENTS.md").write_text("# Portable operating instructions\n")
        (self.source / "hindsight").mkdir()
        (self.source / "hindsight/config.json").write_text('{"api_key":"SYNTHETIC_EXTERNAL_MEMORY_REFERENCE"}')
        command = [
            sys.executable, "-m", "soulsteads", "import-hermes", "helper",
            "--source", str(self.source), "--runtime", "codex", "--path", str(target),
        ]
        inspection = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertNotIn(str(target), inspection.stdout)
        self.assertNotIn("plan_id", json.loads(inspection.stdout))
        review = subprocess.run(
            [*command, "--allow-partial", "--review"], capture_output=True, text=True, check=True,
        )
        self.assertNotIn("SYNTHETIC_PRIVATE_REFERENCE", review.stdout)
        self.assertNotIn("SYNTHETIC_EXTERNAL_MEMORY_REFERENCE", review.stdout)
        report = json.loads(review.stdout)
        self.assertEqual(report["destination"], str(target))
        self.assertFalse(report["activation_ready"])
        self.assertEqual(set(report["next_steps"]), {"review", "reconnect", "retest", "reverse"})
        self.assertEqual(report["omitted_native_references"], ["config.yaml", "hindsight/config.json"])
        self.assertEqual(report["private_files"], [])
        compatibility = report["compatibility"]
        self.assertEqual(compatibility["schema_version"], 1)
        self.assertNotIn("link", report)
        readiness = compatibility["readiness"]
        planned = {entry["id"] for entry in readiness["transfers"] if entry["state"] == "planned"}
        self.assertIn("identity-instructions", planned)
        self.assertEqual({check["status"] for check in readiness["runtime_checks"]}, {"not_run"})
        plan_id = report["plan_id"]
        for changed_command, error in (
            ([*command[:-1], str(target.with_name("other")), "--allow-partial"], "plan does not match"),
            ([*command, "--allow-partial", "--include-secrets"], "requires omitting --include-secrets"),
            (command, "manual configuration required"),
        ):
            with self.subTest(command=changed_command):
                failed = subprocess.run(
                    [*changed_command, "--apply-reviewed", plan_id], capture_output=True, text=True,
                )
                self.assertEqual(failed.returncode, 1)
                self.assertIn(error, failed.stderr)
                self.assertFalse(target.parent.exists())
        applied = subprocess.run(
            [*command, "--allow-partial", "--apply-reviewed", plan_id],
            capture_output=True, text=True, check=True,
        )
        applied_report = json.loads(applied.stdout)
        self.assertEqual(applied_report["plan_id"], plan_id)
        applied_readiness = applied_report["compatibility"]["readiness"]
        copied = {entry["id"] for entry in applied_readiness["transfers"] if entry["state"] == "copied"}
        self.assertEqual(copied, planned)
        self.assertEqual(applied_readiness["runtime_checks"], readiness["runtime_checks"])
        self.assertEqual(core._git(target, "show", "HEAD:SOUL.md").stdout, "# Synthetic identity\n")
        self.assertIn("# Portable operating instructions", core._git(target, "show", "HEAD:AGENTS.md").stdout)
        self.assertEqual([path.name for path in (target / ".runtime/hermes").iterdir()], ["IMPORT-RECEIPT.json"])
        self.assertEqual((self.source / "config.yaml").read_bytes(), source_bytes)
        self.assertEqual(core._git(target, "status", "--porcelain").stdout, "")

    def test_reviewed_hermes_import_refuses_changed_or_missing_selected_assets(self):
        reference = self.skill("release", "release-skill") / "rule.md"
        reference.write_text("Approved synthetic rule\n")
        target = self.root / "empty-parent" / "reviewed-home"
        review = review_import("helper", self.source, path=target)
        self.assertIn("release-skill/rule.md", review["skill_files"])
        for value in ("Changed synthetic rule\n", None):
            with self.subTest(value=value):
                if value is None:
                    reference.unlink()
                else:
                    reference.write_text(value)
                with self.assertRaisesRegex(ImportErrorSafe, "plan does not match"):
                    import_profile("helper", self.source, path=target, reviewed_plan=review["plan_id"])
                self.assertFalse(target.parent.exists())
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_reviewed_hermes_import_refuses_replaced_destination_parent(self):
        parent = self.root / "new-parent"
        parent.mkdir()
        target = parent / "reviewed-home"
        review = review_import("helper", self.source, path=target)
        parent.rename(self.root / "old-parent")
        parent.mkdir()
        (parent / "keep").write_text("Unrelated state\n")
        with self.assertRaisesRegex(ImportErrorSafe, "plan does not match"):
            import_profile("helper", self.source, path=target, reviewed_plan=review["plan_id"])
        self.assertEqual(list(parent.iterdir()), [parent / "keep"])

    def test_reviewed_apply_rechecks_destination_after_approval_before_mkdir(self):
        parent = self.root / "safe-parent"
        parent.mkdir()
        destination = parent / "new-subdirectory" / "home"
        protected = self.source / "untouched"
        protected.mkdir()
        before = dict((path.name, path.read_bytes()) for path in self.source.iterdir() if path.is_file())
        plan = review_import("helper", self.source, path=destination)
        inspect_parent = hermes_import._inspect_import_parent

        def replace_after_admission(target, protected_roots):
            placement = inspect_parent(target, protected_roots)
            parent.rename(self.root / "original-parent")
            parent.symlink_to(protected, target_is_directory=True)
            return placement

        with patch.object(hermes_import, "_inspect_import_parent", side_effect=replace_after_admission):
            with self.assertRaises(ImportErrorSafe):
                import_profile("helper", self.source, path=destination, reviewed_plan=plan["plan_id"])
        self.assertEqual(list(protected.iterdir()), [])
        self.assertEqual(list((self.root / "original-parent").iterdir()), [])
        self.assertEqual(dict((path.name, path.read_bytes()) for path in self.source.iterdir() if path.is_file()), before)

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_both_import_modes_exclude_runtime_skill_paths_before_staging(self):
        from soulsteads import native_config

        skill = self.skill("release", "release-skill")
        assets = {
            "references/rule.md": b"Approved fixture rule\n",
            "references/sample-data.jsonl": b'{"name":"portable test content"}\n',
            "assets/build.sh": b"#!/bin/sh\nexit 0\n",
        }
        for relative, contents in assets.items():
            path = skill / relative
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(contents)
        (skill / "assets/build.sh").chmod(0o700)
        discarded = (
            ".cache/SKILL.md", "references/deep/.runtime/run-state.json",
            "assets/sessions/example.jsonl", "references/logs/private.log",
            "assets/deep/private.log", "references/transcript.jsonl", "assets/auth.json",
            "references/deep/credential_pool.json", "assets/deep/state.db",
        )
        for relative in discarded:
            path = skill / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"SYNTHETIC_NONPORTABLE_SKILL_MARKER\n")
        (skill / "references/.env").symlink_to(self.root / "does-not-exist")
        expected = {"SKILL.md", *assets}
        sync = native_config.sync

        def check_staging(home):
            copied = home / "skills/release-skill"
            self.assertEqual({str(path.relative_to(copied)) for path in copied.rglob("*") if path.is_file()}, expected)
            self.assertFalse((copied / "references/.env").is_symlink())
            sync(home)

        for reviewed in (False, True):
            with self.subTest(reviewed=reviewed):
                target = self.root / f"home-{reviewed}"
                reviewed_plan = None
                if reviewed:
                    report = review_import("helper", self.source, path=target)
                    self.assertEqual(set(report["skill_files"]), {f"release-skill/{path}" for path in expected})
                    reviewed_plan = report["plan_id"]
                with patch.object(native_config, "sync", side_effect=check_staging):
                    import_profile("helper", self.source, path=target, reviewed_plan=reviewed_plan)
                for relative, contents in assets.items():
                    self.assertEqual((target / "skills/release-skill" / relative).read_bytes(), contents)
                self.assertEqual((target / "skills/release-skill/assets/build.sh").stat().st_mode & 0o777, 0o700)
                git_objects = core._git(target, "cat-file", "--batch", "--batch-all-objects", text=False).stdout
                self.assertNotIn(b"SYNTHETIC_NONPORTABLE_SKILL_MARKER", git_objects)
                self.assertEqual(core._git(target, "status", "--porcelain").stdout, "")
        for relative in discarded:
            self.assertEqual((skill / relative).read_bytes(), b"SYNTHETIC_NONPORTABLE_SKILL_MARKER\n")

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_reviewed_hermes_import_discards_staging_after_in_flight_change(self):
        from soulsteads import native_config

        review = review_import("helper", self.source, path=self.destination)
        sync = native_config.sync

        def change_source_after_staging(home):
            sync(home)
            self.assertEqual((home / "SOUL.md").read_text(), "# Synthetic identity\n")
            self.assertFalse((home / ".runtime/hermes/config.yaml").exists())
            (self.source / "SOUL.md").write_text("Changed by the source owner\n")

        with patch.object(native_config, "sync", side_effect=change_source_after_staging):
            with self.assertRaisesRegex(ImportErrorSafe, "source file changed during import"):
                import_profile(
                    "helper", self.source, path=self.destination, reviewed_plan=review["plan_id"],
                )
        self.assertEqual(list(self.root.iterdir()), [self.source])

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_local_memory_opt_out_allows_plain_import_without_memory_document(self):
        from soulsteads.verification import verify_home

        marker = "SYNTHETIC_OPTED_OUT_MEMORY_MUST_NOT_TRANSFER"
        (self.source / "MEMORY.md").write_text(marker)
        (self.source / "config.yaml").write_text(
            "memory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
        )

        inspected = inspect_source("helper", self.source)
        self.assertEqual(inspected["unsupported"], [])
        findings = {item["id"]: item for item in inspected["compatibility"]["findings"]}
        self.assertEqual(findings["external-memory"]["status"], "defaults")
        applied = import_profile("helper", self.source, path=self.destination)
        receipt = json.loads(
            (self.destination / ".runtime/hermes/IMPORT-RECEIPT.json").read_text()
        )
        self.assertNotIn("MEMORY.md", receipt["files"])
        self.assertNotIn(marker, json.dumps(applied))
        self.assertNotIn(marker, (self.destination / "MEMORY.md").read_text())
        self.assertEqual(verify_home(self.destination)["status"], "passed")

    def test_local_memory_selection_flags_still_reject_malformed_values(self):
        (self.source / "config.yaml").write_text(
            "memory:\n  memory_enabled: [false]\n"
        )
        with self.assertRaisesRegex(ImportErrorSafe, "memory.memory_enabled"):
            inspect_source("helper", self.source)

    def test_link_preview_reports_requirements_without_import_or_secret_reads(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        (workspace / "AGENTS.md").write_text("Synthetic workspace instructions\n")
        (self.source / ".env").symlink_to(self.source / "missing-secret")
        (self.source / "MEMORY.md").symlink_to(self.source / "missing-memory")
        (self.source / "config.yaml").write_text(
            "model: {default: private-model}\n"
            "mcp_servers: {private-server: {command: never-run}}\n"
            "tools: {shell: false}\n"
            "security: {require_sandbox: true}\n"
            "memory: {user_profile_enabled: false}\n"
        )
        self.skill("fixture", "fixture-skill")
        command = [
            sys.executable, "-m", "soulsteads", "--agents-dir", str(self.root / "agents"),
            "import-hermes", "helper", "--source", str(self.source), "--profile", "default",
            "--runtime", "codex", "--workspace", str(workspace), "--preview-link",
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertFalse((self.root / "agents").exists())
        for private in (str(workspace), "private-model", "private-server", "Synthetic workspace instructions"):
            self.assertNotIn(private, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "link-preview")
        self.assertEqual(set(report["compatibility"]), {"schema_version", "findings"})
        self.assertEqual(report["compatibility"]["schema_version"], 1)
        self.assertFalse(report["activation_ready"])
        self.assertEqual(report["files"], ["AGENTS.md", "SOUL.md"])
        self.assertEqual(report["skills"], ["fixture-skill"])
        self.assertEqual(report["link"]["user_profile"], "disabled")
        self.assertEqual(report["link"]["curated_memory"], "excluded")
        self.assertEqual(report["link"]["blocking_capabilities"], ["mcp", "permissions", "tools"])
        with self.assertRaisesRegex(ImportErrorSafe, "cannot include curated memory"):
            inspect_source(
                "helper", self.source, "default", runtime="codex", workspace=workspace,
                preview_link=True, link_memory=True,
            )

    def test_link_preview_requires_an_explicit_profile_but_accepts_default(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        command = [
            sys.executable, "-m", "soulsteads", "import-hermes", "helper",
            "--source", str(self.source), "--runtime", "codex", "--workspace", str(workspace),
        ]
        missing = subprocess.run(command + ["--preview-link"], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("explicit --profile", missing.stderr)
        self.assertEqual(missing.stdout, "")
        selected = subprocess.run(command + ["--preview-link", "--profile", "default"], capture_output=True, text=True)
        self.assertEqual(selected.returncode, 0, selected.stderr)
        self.assertEqual(json.loads(selected.stdout)["profile"], "default")
        ordinary = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(ordinary.returncode, 0, ordinary.stderr)
        self.assertEqual(json.loads(ordinary.stdout)["profile"], "default")

        with self.assertRaisesRegex(ImportErrorSafe, "explicit profile"):
            inspect_source("helper", self.source, runtime="codex", workspace=workspace, preview_link=True)

    def test_link_preview_reports_effective_hermes_tool_policy(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        command = [
            sys.executable, "-m", "soulsteads", "import-hermes", "helper",
            "--source", str(self.source), "--profile", "default", "--runtime", "codex",
            "--workspace", str(workspace), "--preview-link",
        ]
        cases = (
            ("{}", "cli", False),
            ("platform_toolsets: {cli: null}", "cli", False),
            ("platform_toolsets: {cli: [file]}", "cli", True),
            ("platform_toolsets: {cli: []}", "cli", True),
            ("platform_toolsets: {cli: '[]'}", "cli", True),
            ("platform_toolsets: {cli: 'fixture-tool-policy'}", "cli", True),
            ("platform_toolsets: {matrix: []}", "cli", False),

            ("platform_toolsets: false", "cli", True),
            ("agent: {disabled_toolsets: [file]}", "cli", True),
            ("agent: {disabled_toolsets: []}", "cli", False),
            ("toolsets: [kanban]", "cli", True),
        )
        for source, platform, blocked in cases:
            with self.subTest(source=source, platform=platform):
                config = self.source / "config.yaml"
                config.write_text(source + "\n")
                result = subprocess.run(command + ["--platform", platform], capture_output=True, text=True)
                self.assertEqual(result.returncode, int(blocked), result.stderr)
                self.assertNotIn("fixture-tool-policy", result.stdout)
                report = json.loads(result.stdout)
                self.assertEqual(report["link"]["blocking_capabilities"], ["tools"] if blocked else [])
                tools = next(item for item in report["compatibility"]["findings"] if item["id"] == "tools")
                self.assertEqual(tools["status"], "manual_required" if blocked else "defaults")
                self.assertEqual(config.read_text(), source + "\n")
                ordinary = inspect_source("helper", self.source, platform=platform)
                tools = next(item for item in ordinary["compatibility"]["findings"] if item["id"] == "tools")
                self.assertEqual(tools["status"], "defaults")

    def test_link_preview_detects_external_memory_without_opening_its_configuration(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        external = self.source / "hindsight" / "config.json"
        external.parent.mkdir()
        marker = "not JSON, intentionally unread by preview"
        external.write_text(marker)
        with patch.object(hermes_import.os, "open", wraps=os.open) as opened:
            report = inspect_source("helper", self.source, "default", runtime="codex", workspace=workspace, preview_link=True)
        self.assertFalse(any(call.args[0] == "config.json" for call in opened.call_args_list))
        self.assertEqual(report["hindsight"]["status"], "configuration-detected")
        self.assertEqual(report["link"]["blocking_capabilities"], ["external-memory"])
        self.assertNotIn("hindsight/config.json", report["private_files"])
        self.assertEqual(external.read_text(), marker)
        with self.assertRaisesRegex(ImportErrorSafe, "invalid Hindsight JSON"):
            inspect_source("helper", self.source)

    def test_link_preview_requires_a_disjoint_existing_codex_workspace(self):
        (nested := self.source / "workspace").mkdir()
        workspace = self.root / "separate-workspace"
        workspace.mkdir()
        (alias := self.root / "alias").symlink_to(workspace, target_is_directory=True)
        for unsafe in (self.source, self.root, nested):
            with self.subTest(workspace=unsafe):
                with self.assertRaisesRegex(ImportErrorSafe, "workspace must be separate"):
                    inspect_source("helper", self.source, "default", runtime="codex", workspace=unsafe, preview_link=True)
        for unsafe in (alias, workspace / "missing"):
            with self.subTest(workspace=unsafe):
                with self.assertRaisesRegex(ImportErrorSafe, "cannot safely inspect"):
                    inspect_source("helper", self.source, "default", runtime="codex", workspace=unsafe, preview_link=True)
        with self.assertRaisesRegex(ImportErrorSafe, "explicit workspace"):
            inspect_source("helper", self.source, "default", runtime="codex", preview_link=True)
        with self.assertRaisesRegex(ImportErrorSafe, "requires Codex"):
            inspect_source("helper", self.source, "default", runtime="pi", workspace=workspace, preview_link=True)
        self.assertEqual(
            inspect_source("helper", self.source, "default", runtime="codex", workspace=workspace, preview_link=True)
            ["link"]["blocking_capabilities"],
            [],
        )

    def test_link_preview_rejects_custom_terminal_requirements(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        command = [
            sys.executable, "-m", "soulsteads", "import-hermes", "helper",
            "--source", str(self.source), "--profile", "default", "--runtime", "codex",
            "--workspace", str(workspace), "--preview-link",
        ]
        config = self.source / "config.yaml"
        for setting, blocked in (
            ("{}", False),
            ("{backend: local, cwd: auto}", False),
            ("{backend: docker}", True),
            ("{env_type: ssh}", True),
            ("{backend: local, cwd: /private-boundary}", True),
            ("{backend: local, home_mode: profile}", True),
            ("false", True),
        ):
            with self.subTest(setting=setting):
                source = f"terminal: {setting}\n"
                config.write_text(source)
                result = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(result.returncode, int(blocked), result.stderr)
                self.assertNotIn("/private-boundary", result.stdout)
                self.assertEqual(config.read_text(), source)
                self.assertEqual(
                    json.loads(result.stdout)["link"]["blocking_capabilities"],
                    ["terminal"] if blocked else [],
                )

    def test_hindsight_configuration_is_detected_without_disclosing_details(self):
        directory = self.source / "hindsight"
        directory.mkdir(mode=0o700)
        (directory / "config.json").write_text(
            json.dumps(
                {
                    "mode": "local_external",
                    "api_url": "https://memory.example.invalid",
                    "bank_id": "synthetic-private-bank",
                    "apiKey": "synthetic-private-key",
                }
            )
        )
        (self.source / "config.yaml").write_text("memory:\n  provider: hindsight\n")
        report = inspect_source("helper", self.source)
        self.assertEqual(report["hindsight"]["status"], "configuration-detected")
        self.assertIn("hindsight/config.json", report["private_files"])
        self.assertNotIn("synthetic-private", json.dumps(report))
        self.assertNotIn("memory.example.invalid", json.dumps(report))
        self.assertTrue(any("Hindsight" in item for item in report["unsupported"]))
        with self.assertRaises(ImportErrorSafe):
            import_profile("helper", self.source, path=self.destination)
        self.assertFalse(self.destination.exists())

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_hindsight_source_reference_is_private_and_unchanged(self):
        directory = self.source / "hindsight"
        directory.mkdir(mode=0o700)
        raw = b'{"mode":"local_external","bank_id":"synthetic-bank","apiKey":"synthetic-key"}\n'
        (directory / "config.json").write_bytes(raw)
        import_profile("helper", self.source, path=self.destination, allow_partial=True)
        target = self.destination / ".runtime/hermes/hindsight/config.json"
        self.assertEqual(target.read_bytes(), raw)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual((directory / "config.json").read_bytes(), raw)
        self.assertNotIn(
            "hindsight",
            subprocess.check_output(
                ["git", "-C", str(self.destination), "ls-files"], text=True
            ),
        )

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_import_converts_portable_skills_for_every_harness(self):
        skill = self.skill("category/sample", "sample")
        (skill / "SKILL.md").write_bytes(
            b"---\nname: sample\ndescription: Synthetic portable skill\nplatforms: [linux, macos]\nversion: 1\n---\n# Instructions\nRead references/guide.md.\n"
        )
        (skill / "references").mkdir(mode=0o700)
        (skill / "references/guide.md").write_bytes(b"Synthetic supporting bytes\r\n")
        for runtime in ("opencode", "pi", "claude", "codex"):
            with self.subTest(runtime=runtime):
                target = self.root / runtime
                import_profile("helper", self.source, path=target, runtime=runtime)
                converted = (target / "skills/sample/SKILL.md").read_bytes()
                self.assertIn(b'name: "sample"', converted)
                self.assertNotIn(b"platforms:", converted)
                self.assertNotIn(b"version:", converted)
                self.assertTrue(
                    converted.endswith(b"# Instructions\nRead references/guide.md.\n")
                )
                for alias in (".agents/skills", ".claude/skills"):
                    self.assertEqual(
                        (target / alias / "sample/SKILL.md").read_bytes(), converted
                    )
                    self.assertEqual(
                        (target / alias / "sample/references/guide.md").read_bytes(),
                        b"Synthetic supporting bytes\r\n",
                    )
                self.assertIn(
                    "Native skill portability", (target / "AGENTS.md").read_text()
                )

    def test_hindsight_reference_rejects_invalid_or_ambiguous_json(self):
        directory = self.source / "hindsight"
        directory.mkdir(mode=0o700)
        path = directory / "config.json"
        for raw in (
            b'{"apiKey":"sensitive-synthetic-value",}',
            b'{"bank_id":"a","bank_id":"sensitive-synthetic-value"}',
            b"[]",
        ):
            with self.subTest(raw=raw):
                path.write_bytes(raw)
                with self.assertRaises(ImportErrorSafe) as error:
                    inspect_source("helper", self.source)
                self.assertNotIn("sensitive-synthetic-value", str(error.exception))

    def test_inspection_is_read_only_and_metadata_only(self):
        before = sorted(self.root.rglob("*"))
        report = inspect_source("helper", self.source, runtime="pi")
        self.assertIn("SOUL.md", report["files"])
        self.assertNotIn("Synthetic identity", json.dumps(report))
        self.assertEqual(sorted(self.root.rglob("*")), before)
        self.assertFalse(self.destination.exists())

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_public_reports_hide_absolute_paths_and_receipt_preserves_provenance(self):
        workspace = self.root / "workspace"
        workspace.mkdir(mode=0o700)
        (workspace / "USER.md").write_text("Synthetic workspace fallback")
        inspected = inspect_source("helper", self.source, workspace=workspace)
        applied = import_profile(
            "helper", self.source, workspace=workspace, path=self.destination
        )
        def transfer_states(item):
            return {
                entry["id"]: entry["state"]
                for entry in item["compatibility"]["readiness"]["transfers"]
            }

        self.assertEqual(
            transfer_states(inspected)["portable-instructions"], "planned"
        )
        self.assertEqual(transfer_states(applied)["portable-instructions"], "copied")
        self.assertTrue(
            all(
                check["status"] == "not_run"
                for check in applied["compatibility"]["readiness"]["runtime_checks"]
            )
        )
        for report in (inspected, applied):
            self.assertNotIn("link", report)
            self.assertEqual(report["compatibility"]["schema_version"], 1)
            serialized = json.dumps(report)
            self.assertNotIn(str(self.source), serialized)
            self.assertNotIn(str(workspace), serialized)
            self.assertNotIn(str(self.destination), serialized)
        self.assertEqual(applied["name"], "helper")
        self.assertEqual(applied["profile"], "default")
        receipt_path = self.destination / ".runtime/hermes/IMPORT-RECEIPT.json"
        receipt = json.loads(receipt_path.read_text())
        self.assertEqual(receipt["source_path"], str(self.source))
        self.assertEqual(
            receipt["compatibility"]["readiness"],
            applied["compatibility"]["readiness"],
        )
        self.assertEqual(receipt["destination_path"], str(self.destination))
        self.assertEqual(receipt["name"], "helper")
        self.assertEqual(receipt["profile"], "default")
        self.assertEqual(receipt_path.stat().st_mode & 0o777, 0o600)
        tracked = subprocess.check_output(
            ["git", "-C", str(self.destination), "ls-files"], text=True
        )
        self.assertNotIn(".runtime/", tracked)

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_apply_creates_standard_home_without_touching_source(self):
        memories = self.source / "memories"
        memories.mkdir(mode=0o700)
        (memories / "MEMORY.md").write_bytes(b"# Synthetic memory\r\n")
        originals = {
            p.relative_to(self.source): p.read_bytes()
            for p in self.source.rglob("*")
            if p.is_file()
        }
        result = import_profile(
            "helper", self.source, runtime="codex", path=self.destination
        )
        self.assertEqual(result["status"], "imported")
        self.assertEqual(core.load(self.destination)["runtime"], "codex")
        self.assertEqual(
            (self.destination / "SOUL.md").read_bytes(), originals[Path("SOUL.md")]
        )
        self.assertEqual(
            (self.destination / "MEMORY.md").read_bytes(), b"# Synthetic memory\r\n"
        )
        tracked = subprocess.check_output(
            ["git", "-C", str(self.destination), "ls-files"], text=True
        )
        self.assertNotIn(".runtime/", tracked)
        self.assertFalse((self.destination / "skills/starter").exists())
        self.assertEqual(
            subprocess.check_output(
                ["git", "-C", str(self.destination), "remote"], text=True
            ),
            "",
        )
        for relative, data in originals.items():
            self.assertEqual((self.source / relative).read_bytes(), data)
        self.assertFalse((self.source / ".git").exists())
        self.assertEqual(os.stat(self.destination).st_mode & 0o777, 0o700)

    def skill(self, relative, name, description="Synthetic skill"):
        directory = self.source / "skills" / relative
        directory.mkdir(parents=True, mode=0o700)
        for parent in (directory, *directory.parents):
            if parent == self.source:
                break
            parent.chmod(0o700)
        (directory / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n# Synthetic instructions\n"
        )
        return directory

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_enabled_skills_and_nested_disable_filters(self):
        parent = self.skill("category/parent", "parent-skill")
        (parent / "reference.txt").write_text("Synthetic reference")
        child = self.skill("category/parent/nested", "nested-skill")
        (child / "hidden.txt").write_text("DO_NOT_COPY_DISABLED")
        self.skill("category/off", "other-disabled")
        self.skill("category/essential", "hermes-agent")
        (self.source / "config.yaml").write_text(
            "skills:\n  disabled: [nested-skill, hermes-agent]\n"
            "  platform_disabled:\n    matrix: [other-disabled]\n"
        )
        report = inspect_source("helper", self.source, platform="matrix")
        self.assertEqual(report["skills"], ["hermes-agent", "parent-skill"])
        self.assertNotIn("DO_NOT_COPY_DISABLED", json.dumps(report))
        import_profile("helper", self.source, path=self.destination, platform="matrix")
        self.assertTrue(
            (self.destination / "skills/parent-skill/reference.txt").is_file()
        )
        self.assertFalse((self.destination / "skills/parent-skill/nested").exists())
        self.assertTrue((self.destination / "skills/hermes-agent/SKILL.md").is_file())
        self.assertFalse((self.destination / "skills/other-disabled").exists())

    def test_duplicate_skill_ids_refused_even_with_allow_partial(self):
        self.skill("one", "duplicate")
        self.skill("two", "duplicate")
        with self.assertRaises(ImportErrorSafe):
            import_profile(
                "helper", self.source, path=self.destination, allow_partial=True
            )
        self.assertFalse(self.destination.exists())

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_external_discovery_requires_partial_acknowledgement(self):
        (self.source / "config.yaml").write_text(
            "skills:\n  external_dirs: [/not/authorized]\n"
        )
        report = inspect_source("helper", self.source)
        self.assertTrue(report["unsupported"])
        self.assertNotIn("/not/authorized", json.dumps(report))
        with self.assertRaises(ImportErrorSafe):
            import_profile("helper", self.source, path=self.destination)
        import_profile("helper", self.source, path=self.destination, allow_partial=True)
        self.assertTrue(self.destination.is_dir())

    def test_target_cannot_be_inside_any_part_of_source_home(self):
        named = self.source / "profiles" / "named"
        named.mkdir(parents=True, mode=0o700)
        named.parent.chmod(0o700)
        (named / "config.yaml").write_text("{}\n")
        with self.assertRaises(ImportErrorSafe):
            import_profile(
                "helper", self.source, profile="named", path=self.source / "another"
            )
        self.assertFalse((self.source / "another").exists())

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_private_config_and_opt_in_env_never_enter_git_or_stdout(self):
        marker = "SYNTHETIC_VALUE_NOT_A_REAL_CREDENTIAL"
        (self.source / "config.yaml").write_text(f"model:\n  api_key: {marker}\n")
        (self.source / ".env").write_text(f"EXAMPLE_TOKEN={marker}\n")
        report = inspect_source("helper", self.source)
        self.assertNotIn(marker, json.dumps(report))
        self.assertNotIn(".env", report["private_files"])
        result = import_profile(
            "helper",
            self.source,
            path=self.destination,
            allow_partial=True,
            include_secrets=True,
        )
        self.assertNotIn(marker, json.dumps(result))
        reference = self.destination / ".runtime/hermes"
        self.assertIn(marker, (reference / "config.yaml").read_text())
        self.assertIn(marker, (reference / ".env").read_text())
        tracked = subprocess.check_output(
            [
                "git",
                "-C",
                str(self.destination),
                "ls-tree",
                "-r",
                "--name-only",
                "HEAD",
            ],
            text=True,
        )
        self.assertNotIn(".runtime/", tracked)
        self.assertFalse((self.destination / ".env").exists())
        self.assertEqual((reference / ".env").stat().st_mode & 0o777, 0o600)

    def test_yaml_errors_never_echo_source_values(self):
        for raw in (
            "plugins: {}\nplugins: {secret: NEVER_ECHO_ME}\n",
            "key: [NEVER_ECHO_ME\n",
            "key: !!python/object:NEVER_ECHO_ME {}\n",
        ):
            with self.subTest(raw=raw):
                (self.source / "config.yaml").write_text(raw)
                with self.assertRaises(ImportErrorSafe) as caught:
                    import_profile(
                        "helper", self.source, path=self.destination, allow_partial=True
                    )
                self.assertNotIn("NEVER_ECHO_ME", str(caught.exception))
                self.assertFalse(self.destination.exists())

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_config_aliases_support_inspect_and_apply_without_source_mutation(self):
        self.skill("disabled", "disabled-skill")
        raw = (
            b"skill-defaults: &skill-defaults\n"
            b"  disabled: [disabled-skill]\n"
            b"platform-defaults: &platform-defaults\n"
            b"  platform_disabled: {}\n"
            b"skills:\n"
            b"  <<: [*skill-defaults, *platform-defaults]\n"
            b"model: &disabled false\n"
            b"model-copy: *disabled\n"
        )
        (self.source / "config.yaml").write_bytes(raw)

        inspected = inspect_source("helper", self.source)
        self.assertEqual(inspected["status"], "inspected")
        self.assertEqual(inspected["skills"], [])
        self.assertFalse(self.destination.exists())

        applied = import_profile(
            "helper", self.source, path=self.destination, allow_partial=True
        )
        self.assertEqual(applied["status"], "imported")
        self.assertEqual(
            (self.destination / ".runtime/hermes/config.yaml").read_bytes(), raw
        )
        self.assertEqual((self.source / "config.yaml").read_bytes(), raw)

    def test_config_explicit_mapping_key_overrides_a_merge(self):
        self.skill("visible", "visible-skill")
        (self.source / "config.yaml").write_bytes(
            b"skill-defaults: &skill-defaults\n"
            b"  disabled: [visible-skill]\n"
            b"skills:\n"
            b"  disabled: []\n"
            b"  <<: *skill-defaults\n"
        )
        report = inspect_source("helper", self.source)
        self.assertEqual(report["skills"], ["visible-skill"])

    def test_config_alias_rejections_publish_nothing(self):
        cases = {
            "tagged-merge-sequence": b"skills:\n  <<: !fixture [{disabled: []}]\n",
            "duplicate-merge-key": (
                b"skills:\n  <<: {disabled: []}\n  <<: {platform_disabled: {}}\n"
            ),
            "recursive": b"loop: &loop [*loop]\n",
            "undefined": b"value: *SYNTHETIC_ALIAS_MARKER\n",
            "conflicting-merges": (
                b"left: &left {disabled: [one]}\n"
                b"right: &right {disabled: [two]}\n"
                b"skills:\n  <<: [*left, *right]\n"
            ),
        }
        for name, raw in cases.items():
            with self.subTest(name=name):
                (self.source / "config.yaml").write_bytes(raw)
                with self.assertRaises(ImportErrorSafe):
                    inspect_source("helper", self.source)
                with self.assertRaises(ImportErrorSafe) as caught:
                    import_profile(
                        "helper", self.source, path=self.destination, allow_partial=True
                    )
                self.assertNotIn("SYNTHETIC_ALIAS_MARKER", str(caught.exception))
                self.assertFalse(self.destination.exists())
                self.assertFalse(list(self.root.glob(".hermes-import-*")))

    def test_config_alias_logical_expansion_limits_publish_nothing(self):
        def aliases(prefix, levels, template):
            rows = [f"{prefix}0: &{prefix}0 [safe]"]
            rows.extend(
                template.format(current=index, previous=index - 1, prefix=prefix)
                for index in range(1, levels)
            )
            rows.append(f"payload: *{prefix}{levels - 1}")
            return "\n".join(rows).encode() + b"\n"

        cases = {
            "logical-depth": aliases(
                "depth", 48, "{prefix}{current}: &{prefix}{current} [*{prefix}{previous}]"
            ),
            "logical-size": aliases(
                "size", 20, "{prefix}{current}: &{prefix}{current} [*{prefix}{previous}, *{prefix}{previous}]"
            ),
        }
        for name, raw in cases.items():
            with self.subTest(name=name):
                (self.source / "config.yaml").write_bytes(raw)
                with self.assertRaises(ImportErrorSafe):
                    import_profile(
                        "helper", self.source, path=self.destination, allow_partial=True
                    )
                self.assertFalse(self.destination.exists())
                self.assertFalse(list(self.root.glob(".hermes-import-*")))

    def test_aliases_remain_rejected_for_skill_frontmatter(self):
        skill = self.skill("alias", "alias-skill")
        (skill / "SKILL.md").write_text(
            "---\nname: &name alias-skill\ndescription: *name\n---\n# Synthetic\n"
        )
        with self.assertRaises(ImportErrorSafe):
            inspect_source("helper", self.source)
        self.assertFalse(self.destination.exists())

    def test_links_hardlinks_special_and_oversized_files_are_refused(self):
        soul = self.source / "SOUL.md"
        soul.unlink()
        sentinel = self.root / "sentinel"
        sentinel.write_text("KEEP_EXTERNAL_BYTES")
        cases = [
            lambda: soul.symlink_to(sentinel),
            lambda: os.link(sentinel, soul),
            lambda: os.mkfifo(soul),
            lambda: soul.write_bytes(b"x" * (2 * 1024 * 1024 + 1)),
        ]
        for make in cases:
            with self.subTest(case=make):
                make()
                with self.assertRaises(ImportErrorSafe):
                    import_profile(
                        "helper", self.source, path=self.destination, allow_partial=True
                    )
                self.assertFalse(self.destination.exists())
                self.assertEqual(sentinel.read_text(), "KEEP_EXTERNAL_BYTES")
                soul.unlink()

    def test_ancestor_symlink_and_existing_destination_refused(self):
        alias = self.root / "alias"
        alias.symlink_to(self.source, target_is_directory=True)
        with self.assertRaises(ImportErrorSafe):
            inspect_source("helper", alias)
        self.destination.mkdir()
        (self.destination / "keep").write_text("UNCHANGED")
        with self.assertRaises(ImportErrorSafe):
            import_profile("helper", self.source, path=self.destination)
        self.assertEqual((self.destination / "keep").read_text(), "UNCHANGED")

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_workspace_fallback_and_memory_precedence(self):
        workspace = self.root / "workspace"
        workspace.mkdir(mode=0o700)
        (workspace / "SOUL.md").write_text("Not selected")
        (workspace / "USER.md").write_text("Workspace fallback")
        (workspace / "AGENTS.md").write_text("# Synthetic project rules\n")
        memories = self.source / "memories"
        memories.mkdir(mode=0o700)
        (memories / "USER.md").write_text("Profile memory user wins")
        import_profile(
            "helper", self.source, workspace=workspace, path=self.destination
        )
        self.assertEqual(
            (self.destination / "SOUL.md").read_text(), "# Synthetic identity\n"
        )
        self.assertEqual(
            (self.destination / "USER.md").read_text(), "Profile memory user wins"
        )
        self.assertIn(
            "read SOUL.md, USER.md, and MEMORY.md",
            (self.destination / "AGENTS.md").read_text(),
        )
        self.assertEqual(
            (self.destination / ".runtime/hermes/AGENTS.md").read_text(),
            "# Synthetic project rules\n",
        )
        receipt = json.loads(
            (self.destination / ".runtime/hermes/IMPORT-RECEIPT.json").read_text()
        )
        self.assertIn("AGENTS.md", receipt["private_files"])

    def test_disabled_context_is_never_read_during_inspection(self):
        workspace = self.root / "workspace"
        workspace.mkdir(mode=0o700)
        memories = self.source / "memories"
        memories.mkdir(mode=0o700)
        for folder in (self.source, memories, workspace):
            for filename in ("USER.md", "MEMORY.md"):
                (folder / filename).write_text(f"Synthetic {folder.name} {filename}\n")
        for setting, disabled, enabled, value in (
            ("user_profile_enabled", "USER.md", "MEMORY.md", "false"),
            ("memory_enabled", "MEMORY.md", "USER.md", '" OFF "'),
        ):
            with self.subTest(setting=setting):
                (self.source / "config.yaml").write_text(f"memory:\n  {setting}: {value}\n")
                with patch.object(
                    hermes_import.Snapshot, "read", autospec=True,
                    side_effect=hermes_import.Snapshot.read,
                ) as read:
                    report = inspect_source("helper", self.source, workspace=workspace)
                read_names = {call.args[1].name for call in read.call_args_list}
                self.assertNotIn(disabled, read_names)
                self.assertNotIn(disabled, report["files"])
                self.assertIn(enabled, read_names)
                self.assertIn(enabled, report["files"])

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_apply_keeps_templates_instead_of_disabled_source_context(self):
        (self.source / "config.yaml").write_text(
            "memory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
        )
        workspace = self.root / "workspace"
        workspace.mkdir(mode=0o700)
        memories = self.source / "memories"
        memories.mkdir(mode=0o700)
        canary = "SYNTHETIC_DISABLED_CONTEXT_NOT_FOR_IMPORT"
        for folder in (self.source, memories, workspace):
            for filename in ("USER.md", "MEMORY.md"):
                (folder / filename).write_text(canary)
        import_profile(
            "helper", self.source, path=self.destination, workspace=workspace,
            allow_partial=True,
        )
        receipt = json.loads(
            (self.destination / ".runtime/hermes/IMPORT-RECEIPT.json").read_text()
        )
        for filename in ("USER.md", "MEMORY.md"):
            with self.subTest(filename=filename):
                self.assertNotIn(filename, receipt["files"])
                self.assertNotIn(canary, (self.destination / filename).read_text())
                tracked = subprocess.check_output(
                    ["git", "-C", str(self.destination), "show", f"HEAD:{filename}"],
                    text=True,
                )
                self.assertNotIn(canary, tracked)

    def test_invalid_context_flag_is_rejected_before_document_reads(self):
        for setting, value in (
            ("memory_enabled", "[false]"),
            ("user_profile_enabled", "INVALID_SYNTHETIC_VALUE"),
        ):
            with self.subTest(setting=setting):
                (self.source / "config.yaml").write_text(f"memory:\n  {setting}: {value}\n")
                with patch.object(
                    hermes_import.Snapshot, "read", autospec=True,
                    side_effect=hermes_import.Snapshot.read,
                ) as read, self.assertRaisesRegex(ImportErrorSafe, rf"memory\.{setting}") as error:
                    inspect_source("helper", self.source)
                self.assertEqual([call.args[1].name for call in read.call_args_list], ["config.yaml"])
                self.assertNotIn("INVALID_SYNTHETIC_VALUE", str(error.exception))

    def test_source_change_or_optional_file_appearance_prevents_publication(self):

        original = core.create
        for filename in ("SOUL.md", "USER.md"):
            with self.subTest(filename=filename):

                def changed(*args, filename=filename, **kwargs):
                    home = original(*args, **kwargs)
                    (self.source / filename).write_text("Changed after snapshot")
                    return home

                with (
                    patch.object(core, "create", side_effect=changed),
                    self.assertRaises(ImportErrorSafe),
                ):
                    import_profile("helper", self.source, path=self.destination)
                self.assertFalse(self.destination.exists())
                self.assertFalse(list(self.root.glob(".hermes-import-*")))

    def test_concurrent_destination_is_never_overwritten(self):

        original = hermes_import._publish

        def collision(*args):
            self.destination.mkdir()
            (self.destination / "sentinel").write_text("CONCURRENT_WINNER")
            return original(*args)

        with (
            patch.object(hermes_import, "_publish", side_effect=collision),
            self.assertRaises(ImportErrorSafe),
        ):
            import_profile("helper", self.source, path=self.destination)
        self.assertEqual(
            (self.destination / "sentinel").read_text(), "CONCURRENT_WINNER"
        )
        self.assertFalse(list(self.root.glob(".hermes-import-*")))

    @unittest.skipUnless(
        sys.platform in {"linux", "darwin"}, "Atomic import publication requires Linux or macOS"
    )
    def test_final_destination_rebind_is_not_reported_as_success(self):

        original = hermes_import._publish
        retained = self.root / "retained-published-home"

        def rebound(*args):
            original(*args)
            self.destination.rename(retained)
            self.destination.mkdir()
            (self.destination / "sentinel").write_text("REPLACEMENT")

        with (
            patch.object(hermes_import, "_publish", side_effect=rebound),
            self.assertRaises(ImportErrorSafe) as caught,
        ):
            import_profile("helper", self.source, path=self.destination)
        self.assertIn("published", str(caught.exception))
        self.assertTrue((retained / "soulsteads.json").is_file())
        self.assertEqual((self.destination / "sentinel").read_text(), "REPLACEMENT")

    def test_missing_named_profile_never_falls_back_to_default(self):
        with self.assertRaises(ImportErrorSafe):
            inspect_source("helper", self.source, profile="missing", runtime="pi")


if __name__ == "__main__":
    unittest.main()
