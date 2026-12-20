"""Hermes private launch reviews cannot silently change effective inputs."""

import errno
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from soulsteads.core import HomeError
from soulsteads import hermes_launch
from soulsteads.hermes_launch import launch, review
from soulsteads.publication import PublicationError


class HermesLaunchReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.source = root / "hermes"
        self.project = root / "project"
        self.account = root / "approved-account"
        self.output = root / "output"
        for path in (self.source, self.project, self.account, self.output):
            path.mkdir(mode=0o700)
        self.auth = self.account / "auth.json"
        self.auth.touch(mode=0o600)
        self.auth.write_text("synthetic fixture, never opened by the reviewer")
        self.soul = self.source / "SOUL.md"
        self.soul.write_text("Synthetic selected identity")
        (self.source / "config.yaml").write_text("{}")
        (self.project / "AGENTS.md").write_text("Synthetic project instructions")

    def review(self, **options):
        return review(
            "helper", self.source, "default", self.project, self.account,
            model="test-model", **options,
        )

    def test_edit_changes_review_and_refuses_previous_approval(self):
        first, _ = self.review()
        self.assertNotIn("Synthetic selected identity", json.dumps(first))
        self.assertEqual(first["link"]["project_instructions"], "native")
        self.assertFalse((self.account / "config.toml").exists())
        self.soul.write_text("Changed synthetic identity")
        second = self.review()
        self.assertEqual(first["link"]["source_identity"], second[0]["link"]["source_identity"])
        self.assertNotEqual(first["link"]["selection_digest"], second[0]["link"]["selection_digest"])
        with self.assertRaisesRegex(HomeError, "stale"):
            launch(second, first["link"]["review_id"])

    def test_prompt_file_cannot_read_source_or_private_account(self):
        plan = self.review()
        token = plan[0]["link"]["review_id"]
        for path in (self.soul, self.auth):
            with self.subTest(path=path):
                with self.assertRaisesRegex(HomeError, "prompt file must be outside"):
                    launch(plan, token, prompt_file=path)

    def test_private_account_replacement_changes_approval_without_reading_auth(self):
        first, _ = self.review()
        initial_auth = self.auth.rename(self.auth.with_suffix(".old"))
        self.auth.touch(mode=0o600)
        self.auth.write_bytes(initial_auth.read_bytes())
        second, _ = self.review()
        self.assertEqual(first["link"]["selection_digest"], second["link"]["selection_digest"])
        self.assertNotEqual(first["link"]["review_id"], second["link"]["review_id"])

    def test_unapproved_or_disabled_memory_is_never_read(self):
        memory = self.source / "MEMORY.md"
        memory.symlink_to(self.source / "private-memory-not-eligible")
        report, _ = self.review()
        self.assertEqual(report["link"]["curated_memory"], "excluded")
        with self.assertRaisesRegex(HomeError, "unsafe source"):
            self.review(include_memory=True)
        (self.source / "config.yaml").write_text("memory: {memory_enabled: false}")
        report, _ = self.review(include_memory=True)
        self.assertEqual(report["link"]["curated_memory"], "disabled")

    def test_conflicting_native_config_and_project_skill_roots_are_refused(self):
        config = self.account / "config.toml"
        config.write_text("# existing account configuration")
        with self.assertRaisesRegex(HomeError, "overlaps"):
            self.review()
        self.assertEqual(config.read_text(), "# existing account configuration")
        config.unlink()
        (self.project / ".agents" / "skills").mkdir(parents=True)
        with self.assertRaisesRegex(HomeError, "competing"):
            self.review()

    def test_unsupported_launch_checks_the_prompt_boundary_without_reading_task_content(self):
        plan = self.review()
        token = plan[0]["link"]["review_id"]
        prompt = self.output / "prompt.txt"
        prompt.write_text("Synthetic task")
        with (
            patch.object(hermes_launch.sys, "platform", "darwin"),
            patch.object(plan[1][0], "read") as read,
        ):
            with self.assertRaisesRegex(HomeError, "stale"):
                launch(plan, "stale")
            with self.assertRaisesRegex(HomeError, "prompt file must be outside"):
                launch(plan, token, prompt_file=self.auth)
            with self.assertRaisesRegex(HomeError, "requires Linux|launches require Linux"):
                launch(plan, token, prompt_file=prompt)
            read.assert_not_called()

    def test_untranslated_tools_permissions_and_mcp_still_block(self):
        (self.source / "config.yaml").write_text(
            "approvals: {mode: custom}\n"
            "tools: {shell: false}\n"
            "mcp_servers: {private-server: {command: never-run}}\n"
        )
        report, _ = self.review()
        self.assertEqual(report["link"]["blocking_capabilities"], ["mcp", "permissions", "tools"])

    def test_configured_fallback_and_chat_block_native_launch(self):
        config = self.source / "config.yaml"
        fallback = "fallback_model: {model: fixture-fallback}\n"
        chat = "chat: {route: fixture-chat}\n"
        for source, expected in (
            (fallback, ["fallback-model"]),
            (chat, ["chat-routing"]),
            (fallback + chat, ["chat-routing", "fallback-model"]),
        ):
            with self.subTest(blockers=expected):
                config.write_text(source)
                plan = self.review()
                report = plan[0]
                self.assertEqual(report["link"]["blocking_capabilities"], expected)
                self.assertEqual(set(report["compatibility"]), {"schema_version", "findings"})
                findings = {
                    item["id"]: item["status"] for item in report["compatibility"]["findings"]
                }
                self.assertTrue(all(findings[name] == "manual_required" for name in expected))
                self.assertNotIn("fixture-fallback", json.dumps(report))
                self.assertNotIn("fixture-chat", json.dumps(report))
                with (
                    patch.object(hermes_launch, "_codex_executable") as executable,
                    patch.object(hermes_launch, "publish_file") as publish,
                    patch.object(hermes_launch, "_run") as native,
                    self.assertRaisesRegex(HomeError, "required capabilities are blocked"),
                ):
                    launch(plan, report["link"]["review_id"])
                executable.assert_not_called()
                publish.assert_not_called()
                native.assert_not_called()
                self.assertFalse((self.account / "config.toml").exists())

    def test_default_fallback_and_chat_allow_explicit_model_and_manual_approval(self):
        config = self.source / "config.yaml"
        for setting in ("null", "false", "{}", "[]", "''"):
            with self.subTest(setting=setting):
                config.write_text(
                    f"fallback_model: {setting}\nchat: {setting}\nfallback_models: []\n"
                    "model: {default: fixture-original-model}\napprovals: {mode: manual}\n"
                )
                report, _ = self.review()
                self.assertEqual(report["link"]["blocking_capabilities"], [])
                self.assertEqual(report["link"]["model"], "test-model")

    @unittest.skipUnless(sys.platform.startswith("linux"), "native app-server launch requires Linux")
    def test_server_review_uses_its_own_approval_and_fixed_native_stdio(self):
        direct, _ = self.review()
        with patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"):
            reviewed = self.review(app_server=True)
            findings = reviewed[0]["link"]
            token = findings["review_id"]
            self.assertEqual(findings["launch_mode"], "app-server-stdio")
            self.assertEqual(findings["codex_executable"], str(Path("/usr/bin/true").resolve()))
            self.assertEqual(findings["source_identity"], direct["link"]["source_identity"])
            self.assertNotEqual(token, direct["link"]["review_id"])
            with self.assertRaisesRegex(HomeError, "stale"):
                launch(reviewed, direct["link"]["review_id"])
            for options in ({"task": b"private"}, {"json_events": True}, {"prompt_file": self.soul}):
                with self.subTest(options=options), self.assertRaisesRegex(HomeError, "native stdio"):
                    launch(reviewed, token, **options)

            def check_server(argv, *, cwd, env, stdin):
                self.assertEqual(argv, [
                    Path(findings["codex_executable"]), "app-server", "--strict-config", "--listen", "stdio://",
                ])
                self.assertIsNone(stdin)
                self.assertEqual(cwd, self.project)
                self.assertEqual(env["CODEX_HOME"], str(self.account))
                config = tomllib.loads((self.account / "config.toml").read_text())
                self.assertEqual(config["default_permissions"], "soulsteads-linked")
                self.assertEqual(config["approval_policy"], "never")
                self.assertEqual(config["features"]["request_permissions_tool"], False)
                return -15

            version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
            with (
                patch.object(hermes_launch.subprocess, "run", return_value=version),
                patch.object(hermes_launch, "_run", side_effect=check_server) as native,
            ):
                self.assertEqual(launch(reviewed, token), 143)
                native.assert_called_once()
        self.assertFalse((self.account / "config.toml").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "native app-server launch requires Linux")
    def test_app_server_refuses_a_changed_executable_or_aliased_native_history(self):
        executable = self.output / "codex"
        executable.write_text("#!/bin/sh\nexit 1\n")
        executable.chmod(0o700)
        with patch.object(hermes_launch.shutil, "which", return_value=str(executable)):
            reviewed = self.review(app_server=True)
            token = reviewed[0]["link"]["review_id"]
            executable.write_text("#!/bin/sh\nexit 7\n")
            with self.assertRaisesRegex(HomeError, "approved Codex executable changed"):
                launch(reviewed, token)
            current = self.review(app_server=True)[0]["link"]["review_id"]
            self.assertNotEqual(current, token)
            native_history = self.account / "sessions"
            native_history.symlink_to(self.project, target_is_directory=True)
            with self.assertRaisesRegex(HomeError, "private Codex state contains a link"):
                self.review(app_server=True)
            native_history.unlink()
            native_history.mkdir()
            (native_history / "synthetic.jsonl").write_text("{}\n")
            self.assertEqual(self.review(app_server=True)[0]["link"]["review_id"], current)

    @unittest.skipUnless(sys.platform.startswith("linux"), "retained native history requires Linux")
    def test_retained_history_admission_is_consistent_before_and_after_publication(self):
        history = self.account / "sessions"
        history.mkdir(mode=0o700)
        limit = hermes_launch.hermes.MAX_ENTRIES
        for index in range(limit - 2):
            (history / f"fixture-{index}.jsonl").write_text("{}\n")
        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        with (
            patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
            patch.object(hermes_launch.subprocess, "run", return_value=version),
            patch.object(hermes_launch, "_run", return_value=0) as native,
        ):
            first = self.review(app_server=True)
            token = first[0]["link"]["review_id"]
            self.assertEqual(launch(first, token), 0)
            (history / "new-fixture.jsonl").write_text("{}\n")
            second = self.review(app_server=True)
            self.assertEqual(second[0]["link"]["review_id"], token)
            self.assertEqual(launch(second, token), 0)
            self.assertEqual(native.call_count, 2)
        self.assertEqual(len(list(history.iterdir())), limit - 1)
        self.assertFalse((self.account / "config.toml").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_post_publication_cleanup_removes_only_the_generated_config(self):
        config = self.account / "config.toml"
        account_stat = self.account.stat()
        original_fsync = os.fsync
        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        for replace_config in (False, True):
            with self.subTest(replace_config=replace_config):
                plan = self.review()
                triggered = False

                def fail_after_publication(fd):
                    nonlocal triggered
                    if not triggered and os.path.samestat(os.fstat(fd), account_stat) and config.exists():
                        triggered = True
                        if replace_config:
                            config.rename(config.with_suffix(".previous"))
                            config.touch(mode=0o600)
                            config.write_text("# synthetic replacement\n")
                        raise OSError(errno.EIO, "synthetic post-publication failure")
                    return original_fsync(fd)

                with (
                    patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
                    patch.object(hermes_launch.subprocess, "run", return_value=version),
                    patch.object(hermes_launch, "_run") as native,
                    patch.object(os, "fsync", side_effect=fail_after_publication),
                ):
                    expected = hermes_launch.LaunchCleanupError if replace_config else PublicationError
                    with self.assertRaises(expected):
                        launch(plan, plan[0]["link"]["review_id"])
                    native.assert_not_called()
                self.assertTrue(triggered)
                if replace_config:
                    self.assertEqual(config.read_text(), "# synthetic replacement\n")
                else:
                    self.assertFalse(config.exists())
                    self.review()

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_projection_cleanup_refuses_a_replaced_path(self):
        projection = self.output / "projection"
        renamed = self.output / "renamed-projection"
        projection.mkdir()
        identity = projection.stat()
        projection.rename(renamed)
        projection.symlink_to(self.project, target_is_directory=True)
        with self.assertRaisesRegex(hermes_launch.LaunchCleanupError, "projection changed"):
            hermes_launch._remove_projection(projection, identity)
        self.assertTrue(projection.is_symlink())
        self.assertTrue(renamed.is_dir())
        self.assertTrue((self.project / "AGENTS.md").is_file())

    @unittest.skipUnless(sys.platform.startswith("linux"), "native process groups require Linux")
    def test_native_group_does_not_outlive_a_normally_exiting_server(self):
        script = (
            "import subprocess; from pathlib import Path; "
            "child = subprocess.Popen(['/usr/bin/sleep', '5']); "
            "Path('owned.pid').write_text(str(child.pid)); raise SystemExit(17)"
        )
        status = hermes_launch._run(
            [sys.executable, "-c", script], cwd=self.project, env={}, stdin=subprocess.DEVNULL,
        )
        self.assertEqual(status, 17)
        pid = int((self.project / "owned.pid").read_text())
        process = Path(f"/proc/{pid}/stat")
        deadline = time.monotonic() + 1
        while True:
            try:
                state = process.read_text().rsplit(")", 1)[1].split()[0]
            except (FileNotFoundError, ProcessLookupError):
                break
            if state == "Z":
                break
            self.assertLess(time.monotonic(), deadline, "native descendant still running")
            time.sleep(0.02)

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_restriction_reviews_select_the_native_policy_and_effective_scope(self):
        default, _ = self.review()
        medium, _ = self.review(restriction="medium")
        self.assertEqual(default, medium)
        self.assertEqual(default["link"]["native_permission_profile"], "soulsteads-linked")

        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        for level, project_access, root in (
            ("high", "read", None), ("medium", "write", None), ("low", "write", self.output),
        ):
            with self.subTest(level=level):
                plan = self.review(restriction=level, additional_write_root=root)
                findings = plan[0]["link"]
                self.assertEqual(findings["restriction"], level)
                scope = findings["filesystem"]
                self.assertEqual(scope, {
                    "workspace": str(self.project),
                    "workspace_access": project_access,
                    "additional_write_root": None if root is None else str(root),
                    "deny_read": sorted(map(str, (self.source, self.account, Path("/proc")))),
                    "shell_network": False,
                })

                def check_config(argv, *, cwd, env, stdin):
                    config = tomllib.loads((self.account / "config.toml").read_text())
                    permission = config["permissions"][config["default_permissions"]]
                    self.assertEqual(config["default_permissions"], findings["native_permission_profile"])
                    self.assertEqual(config["approval_policy"], "never")
                    self.assertFalse(permission["network"]["enabled"])
                    filesystem = permission["filesystem"]
                    self.assertEqual(filesystem[str(self.project)], project_access)
                    self.assertEqual(filesystem.get(str(self.output)), "write" if root else None)
                    for path in scope["deny_read"]:
                        self.assertEqual(filesystem[path], "deny")
                    return 0

                with (
                    patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
                    patch.object(hermes_launch.subprocess, "run", return_value=version),
                    patch.object(hermes_launch, "_run", side_effect=check_config) as native,
                ):
                    self.assertEqual(launch(plan, findings["review_id"]), 0)
                    native.assert_called_once()
                self.assertFalse((self.account / "config.toml").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_nested_denials_keep_review_bindings_and_omit_redundant_native_mounts(self):
        nested_source = self.source / "other-profile"
        nested_account = self.account / "native-history"
        separate = self.source.with_name("separate")
        nested_separate = separate / "nested-explicit-denial"
        for directory in (nested_source, nested_account, separate, nested_separate):
            directory.mkdir(mode=0o700)
        covered = {nested_source, nested_account, nested_separate}
        plan = self.review(deny_read=(*sorted(covered), separate))
        review = plan[0]["link"]
        reported = {self.source, self.account, Path("/proc"), separate} | covered
        self.assertEqual(set(review["filesystem"]["deny_read"]), set(map(str, reported)))
        self.assertNotEqual(
            review["review_id"], self.review(deny_read=(separate,))[0]["link"]["review_id"]
        )

        def check_config(argv, *, cwd, env, stdin):
            config = tomllib.loads((self.account / "config.toml").read_text())
            filesystem = config["permissions"]["soulsteads-linked"]["filesystem"]
            denied = {path for path, access in filesystem.items() if access == "deny"}
            self.assertEqual(denied, set(map(str, reported - covered)))
            return 0

        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        with (
            patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
            patch.object(hermes_launch.subprocess, "run", return_value=version),
            patch.object(hermes_launch, "_run", side_effect=check_config) as native,
        ):
            self.assertEqual(launch(plan, review["review_id"]), 0)
            native.assert_called_once()
        self.assertFalse((self.account / "config.toml").exists())

    def test_nested_system_denials_are_rejected_before_sealing_review(self):
        system = self.output
        nested = system / "nested"
        with (
            patch.object(hermes_launch, "SYSTEM_DIRECTORIES", (system,)),
            self.assertRaisesRegex(HomeError, "nested denied paths under a protected system directory"),
        ):
            self.review(deny_read=(system, nested))
        self.assertFalse((self.account / "config.toml").exists())

    def test_scope_requires_a_separate_low_only_directory(self):
        for options in (
            {"restriction": "low"},
            {"restriction": "high", "additional_write_root": self.output},
            {"restriction": "medium", "additional_write_root": self.output},
        ):
            with self.subTest(options=options):
                with self.assertRaisesRegex(HomeError, "low restriction"):
                    self.review(**options)
        with self.assertRaisesRegex(HomeError, "low, medium, or high"):
            self.review(restriction="other")

    @unittest.skipUnless(sys.platform.startswith("linux"), "additional write scope requires Linux")
    def test_untrusted_output_directories_are_refused(self):
        existing_alias = self.output.with_name("alias")
        existing_alias.symlink_to(self.output, target_is_directory=True)
        for candidate in (
            self.source, self.project, self.account, self.source.parent, existing_alias,
            Path("relative"), self.output / "**", self.output / "..",
        ):
            with self.subTest(candidate=candidate), self.assertRaisesRegex(HomeError, "additional write|safely inspect"):
                self.review(restriction="low", additional_write_root=candidate)
        with self.assertRaisesRegex(HomeError, "overlaps"):
            self.review(restriction="low", additional_write_root=self.output, deny_read=(self.output,))
        with tempfile.TemporaryDirectory(prefix=hermes_launch.PROJECTION_PREFIX, dir="/tmp") as projection:
            with self.assertRaisesRegex(HomeError, "private native projection"):
                self.review(restriction="low", additional_write_root=Path(projection))
        self.output.chmod(0o777)
        with self.assertRaisesRegex(HomeError, "directory|safely inspect"):
            self.review(restriction="low", additional_write_root=self.output)

    @unittest.skipUnless(sys.platform.startswith("linux"), "additional write scope requires Linux")
    def test_output_root_cannot_grant_writes_through_a_file_alias(self):
        sibling = self.output.with_name("sibling")
        sibling.mkdir()
        protected = sibling / "canary.txt"
        protected.write_text("Synthetic protected data")
        item = self.output / "output.txt"
        for create in (item.symlink_to, lambda source: os.link(source, item)):
            create(protected)
            with self.assertRaisesRegex(HomeError, "contains a link"):
                self.review(restriction="low", additional_write_root=self.output, deny_read=(sibling,))
            item.unlink()

    @unittest.skipUnless(sys.platform.startswith("linux"), "additional write scope requires Linux")
    def test_widening_or_replacing_the_output_scope_requires_fresh_approval(self):
        medium, _ = self.review()
        options = {"restriction": "low", "additional_write_root": self.output}
        low = self.review(**options)
        original_id = low[0]["link"]["review_id"]
        (self.output / "written.txt").write_text("Generated output can stay in the approved directory.")
        self.assertEqual(self.review(**options)[0]["link"]["review_id"], original_id)
        with self.assertRaisesRegex(HomeError, "stale"):
            launch(low, medium["link"]["review_id"])
        self.output.rename(self.output.with_name("old-output"))
        self.output.mkdir()
        replacement = self.review(**options)
        self.assertNotEqual(replacement[0]["link"]["review_id"], original_id)
        with self.assertRaisesRegex(HomeError, "stale"):
            launch(replacement, original_id)

    @unittest.skipUnless(sys.platform.startswith("linux"), "additional write scope requires Linux")
    def test_explicit_mcp_requires_its_own_scope(self):
        (self.source / "config.yaml").write_text("mcp_servers: {fixture: {command: fixture}}\n")
        policy = self.output.with_name("policy") / "mcp.toml"
        policy.parent.mkdir()
        script = self.output.with_name("helper.py")
        script.write_text("# Synthetic approved MCP server")

        def set_policy(helper):
            policy.write_text(
                '[mcp_servers.fixture]\ncommand = "/usr/bin/python3"\n'
                f"args = [{json.dumps(str(helper))}]\nenabled_tools = [\"check\"]\n"
                '[mcp_servers.fixture.tools.check]\napproval_mode = "approve"\n'
            )

        set_policy(script)
        options = {"mcp_config": policy}
        for level, extra in (("medium", None), ("low", self.output)):
            report, _ = self.review(restriction=level, additional_write_root=extra, **options)
            self.assertEqual(report["link"]["mcp"], "native-explicit-stdio-policy")
            self.assertEqual(report["link"]["blocking_capabilities"], [])
        blocked, _ = self.review(restriction="high", **options)
        self.assertEqual(blocked["link"]["mcp"], "blocked-outside-read-only-project-scope")
        self.assertIn("mcp", blocked["link"]["blocking_capabilities"])
        with self.assertRaisesRegex(HomeError, "required capabilities are blocked"):
            launch(self.review(restriction="high", **options), blocked["link"]["review_id"])
        set_policy(self.output / "replaceable-helper.py")
        with self.assertRaisesRegex(HomeError, "overlaps an approved MCP"):
            self.review(restriction="low", additional_write_root=self.output, **options)
        set_policy("--config=../output/replaceable-helper.py")
        with self.assertRaisesRegex(HomeError, "overlaps an approved MCP"):
            self.review(restriction="low", additional_write_root=self.output, **options)

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_launch_renders_equivalent_mcp_table_dotted_and_inline_policies(self):
        (self.source / "config.yaml").write_text("mcp_servers: {fixture: {command: fixture}}\n")
        policy = self.output.with_name("policy") / "mcp.toml"
        policy.parent.mkdir()
        policies = (
            '[mcp_servers.fixture]\ncommand = "/usr/bin/true"\n'
            'enabled_tools = ["check"]\nargs = ["two words"]\n'
            '[mcp_servers.fixture.env]\nFIXTURE_PATH = "/tmp/fixture"\n'
            '[mcp_servers.fixture.tools.check]\napproval_mode = "approve"\n',
            'mcp_servers.fixture.command = "/usr/bin/true"\n'
            'mcp_servers.fixture.enabled_tools = ["check"]\n'
            'mcp_servers.fixture.args = ["two words"]\n'
            'mcp_servers.fixture.env.FIXTURE_PATH = "/tmp/fixture"\n'
            'mcp_servers.fixture.tools.check.approval_mode = "approve"\n',
            'mcp_servers = {fixture = {command = "/usr/bin/true", '
            'enabled_tools = ["check"], args = ["two words"], env = {FIXTURE_PATH = "/tmp/fixture"}, '
            'tools = {check = {approval_mode = "approve"}}}}\n',
        )
        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        for index, policy_text in enumerate(policies):
            with self.subTest(form=index):
                policy.write_text(policy_text)
                expected = tomllib.loads(policy_text)["mcp_servers"]
                plan = self.review(mcp_config=policy)
                self.assertEqual(plan[0]["link"]["blocking_capabilities"], [])

                def check_config(argv, *, cwd, env, stdin):
                    generated = tomllib.loads((self.account / "config.toml").read_text())
                    self.assertEqual(generated["mcp_servers"], expected)
                    filesystem = generated["permissions"]["soulsteads-linked"]["filesystem"]
                    self.assertNotIn("mcp_servers", filesystem)
                    return 0

                with (
                    patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
                    patch.object(hermes_launch.subprocess, "run", return_value=version),
                    patch.object(hermes_launch, "_run", side_effect=check_config) as native,
                ):
                    self.assertEqual(launch(plan, plan[0]["link"]["review_id"]), 0)
                    native.assert_called_once()
                self.assertFalse((self.account / "config.toml").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "native launch requires Linux")
    def test_native_projection_keeps_reviewed_resource_modes(self):
        skill = self.source / "skills" / "fixture"
        scripts = skill / "scripts"
        scripts.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: fixture\ndescription: Test skill\n---\n")
        executable = scripts / "fixture.sh"
        executable.write_text("#!/bin/sh\nprintf '%s\\n' 'fixture'\n")
        executable.chmod(0o744)
        plain = skill / "notes.txt"
        plain.write_text("ordinary resource")
        plain.chmod(0o644)
        plan = self.review()
        token = plan[0]["link"]["review_id"]

        def check_projection(argv, *, cwd, env, stdin):
            projection = Path(env["HOME"]) / ".agents" / "skills" / "fixture"
            for source, expected_mode in ((executable, 0o700), (plain, 0o600)):
                target = projection / source.relative_to(skill)
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), expected_mode)
                self.assertEqual(target.read_bytes(), source.read_bytes())
            return 0

        version = subprocess.CompletedProcess([], 0, f"codex-cli {hermes_launch.CODEX_VERSION}\n")
        with (
            patch.object(hermes_launch.shutil, "which", return_value="/usr/bin/true"),
            patch.object(hermes_launch.subprocess, "run", return_value=version),
            patch.object(hermes_launch, "_run", side_effect=check_projection) as native,
        ):
            self.assertEqual(launch(plan, token), 0)
            native.assert_called_once()
