import contextlib
import io
import json
import os
from pathlib import Path
from typing import Any
import tempfile
import unittest
from unittest.mock import patch

from soulsteads import core
from soulsteads.cli import main
from soulsteads.hermes_import import require_yaml
from soulsteads import source_sync


class SourceSyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # macOS temporary paths can pass through the /var symlink.
        self.root = Path(temp.name).resolve()
        self.home = core.create("helper", "opencode", path=self.root / "helper", with_skills=False)
        self.workspace = self.root / "openclaw-workspace"
        self.workspace.mkdir()
        self.openclaw = ["sync", "openclaw", str(self.home), "--workspace", str(self.workspace)]

    def cli(self, *args, code=0) -> Any:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            actual = main(args)
        self.assertEqual(actual, code, stderr.getvalue())
        if code:
            self.assertEqual(stdout.getvalue(), "")
            return stderr.getvalue()
        self.assertEqual(stderr.getvalue(), "")
        return json.loads(stdout.getvalue())

    def test_openclaw_preview_apply_and_repeat_leave_source_and_git_index_untouched(self):
        old_head = core._git(self.home, "rev-parse", "HEAD").stdout
        soul = self.workspace / "SOUL.md"
        soul.write_bytes(b"fixture persona\r\n")
        (self.workspace / "AGENTS.md").write_text("fixture instructions\n")
        (self.workspace / "MEMORY.md").write_text("private fixture memory\n")
        (self.workspace / ".env").symlink_to(self.workspace / "missing")
        old_memory = (self.home / "MEMORY.md").read_bytes()
        old_user = (self.home / "USER.md").read_bytes()
        old_soul = (self.home / "SOUL.md").read_bytes()
        lock = self.home / ".git/soulsteads-publication.lock"
        lock_before = lock.stat()
        preview = self.cli(*self.openclaw)
        self.assertEqual(preview["status"], "preview")
        self.assertEqual(preview["files"], {"AGENTS.md": "update", "SOUL.md": "update", "USER.md": "missing"})
        self.assertNotIn("fixture persona", json.dumps(preview))
        self.assertNotIn(str(self.root), json.dumps(preview))
        self.assertEqual((self.home / "SOUL.md").read_bytes(), old_soul)
        self.assertEqual(lock.stat(), lock_before)
        applied = self.cli(*self.openclaw, "--apply", preview["plan_id"])
        self.assertEqual(applied["status"], "applied")
        self.assertEqual((self.home / "SOUL.md").read_bytes(), b"fixture persona\r\n")
        self.assertEqual((self.home / "SOUL.md").stat().st_mode & 0o777, 0o600)
        self.assertIn(b"read SOUL.md, USER.md, and MEMORY.md", (self.home / "AGENTS.md").read_bytes())
        self.assertTrue((self.home / "AGENTS.md").read_bytes().endswith(b"fixture instructions\n"))
        self.assertEqual((self.home / "MEMORY.md").read_bytes(), old_memory)
        self.assertEqual((self.home / "USER.md").read_bytes(), old_user)
        self.assertEqual(soul.read_bytes(), b"fixture persona\r\n")
        self.assertEqual(core._git(self.home, "rev-parse", "HEAD").stdout, old_head)
        self.assertEqual(core._git(self.home, "diff", "--cached", "--name-only").stdout, "")
        self.assertFalse((self.home / ".runtime/openclaw").exists())
        core.commit(self.home)
        self.assertIn("preview", self.cli(*self.openclaw, "--apply", preview["plan_id"], code=1))
        repeat = self.cli(*self.openclaw)
        self.assertEqual(repeat["files"], {"AGENTS.md": "unchanged", "SOUL.md": "unchanged", "USER.md": "missing"})
        self.assertEqual(self.cli(*self.openclaw, "--apply", repeat["plan_id"])["status"], "unchanged")
        soul.unlink()
        missing = self.cli(*self.openclaw)
        self.assertEqual(missing["files"]["SOUL.md"], "missing")
        self.assertEqual(self.cli(*self.openclaw, "--apply", missing["plan_id"])["status"], "unchanged")
        self.assertEqual((self.home / "SOUL.md").read_bytes(), b"fixture persona\r\n")

    def test_openclaw_opt_in_skill_preview_create_and_repeat(self):
        require_yaml()
        skill = self.workspace / "skills" / "fixture-skill"
        (skill / "assets").mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: fixture-skill\ndescription: Fixture skill\n---\n\nGeneric fixture.\n")
        asset = skill / "assets/sample.bin"
        asset.write_bytes(b"\x00\xff\r\n")
        asset.chmod(0o700)
        (self.workspace / "skills/unselected").symlink_to(self.workspace / "absent")

        self.assertNotIn("skills", self.cli(*self.openclaw))
        args = [*self.openclaw, "--skill", "fixture-skill"]
        dest = self.home / "skills/fixture-skill"
        plan = self.cli(*args)
        self.assertEqual(plan["skills"], {"fixture-skill": "create"})
        self.assertFalse(dest.exists())
        head = core._git(self.home, "rev-parse", "HEAD").stdout
        self.assertEqual(self.cli(*args, "--apply", plan["plan_id"])["status"], "applied")
        self.assertEqual((dest / "assets/sample.bin").read_bytes(), asset.read_bytes())
        self.assertEqual((dest / "assets/sample.bin").stat().st_mode & 0o777, 0o700)
        self.assertIn("Generic fixture.", (dest / "SKILL.md").read_text())
        self.assertFalse((dest.parent / "unselected").exists())
        self.assertEqual(core._git(self.home, "rev-parse", "HEAD").stdout, head)
        self.assertEqual(core._git(self.home, "diff", "--cached", "--name-only").stdout, "")
        repeat = self.cli(*args)
        self.assertEqual(repeat["skills"], {"fixture-skill": "unchanged"})
        self.assertEqual(self.cli(*args, "--apply", repeat["plan_id"])["status"], "unchanged")

    def test_selected_skills_update_without_removing_local_files_for_both_sources(self):
        require_yaml()
        hermes_root = self.root / "hermes"
        profile = hermes_root / "profiles/research"
        sources = (
            (self.openclaw, self.workspace / "skills/fixture-skill"),
            (["sync", "hermes", str(self.home), "--source", str(hermes_root),
              "--profile", "research"], profile / "skills/category/source-folder"),
        )
        destination_only = self.home / "skills/local-only"
        destination_only.mkdir()
        (destination_only / "SKILL.md").write_text("local skill\n")
        core.commit(self.home)
        for command, root in sources:
            with self.subTest(kind=command[1]):
                name = "fixture-skill" if command[1] == "openclaw" else "hermes-fixture"
                args = [*command, "--skill", name]
                (root / "references").mkdir(parents=True)
                header = f"---\nname: {name}\ndescription: Test fixture\n---\n\n"
                (root / "SKILL.md").write_text(header + f"{command[1]} v1\n")
                asset = root / "references/guide.txt"
                asset.write_text("first bytes\n")
                plan = self.cli(*args)
                self.assertEqual(plan["skills"], {name: "create"})
                self.cli(*args, "--apply", plan["plan_id"])
                dest = self.home / "skills" / name
                (dest / "local.txt").write_text("keep this\n")
                core.commit(self.home)
                repeated = self.cli(*args)
                self.assertEqual(repeated["skills"], {name: "unchanged"})
                self.assertEqual(self.cli(*args, "--apply", repeated["plan_id"])["status"], "unchanged")

                asset.write_text("second bytes\n")
                plan = self.cli(*args)
                self.assertEqual(plan["skills"], {name: "update"})
                asset.write_text("third bytes\n")
                self.assertIn("fresh preview", self.cli(*args, "--apply", plan["plan_id"], code=1))
                self.assertEqual((dest / "references/guide.txt").read_text(), "first bytes\n")
                plan = self.cli(*args)
                (dest / "local.txt").write_text("keep newer local bytes\n")
                core.commit(self.home)
                self.assertIn("fresh preview", self.cli(*args, "--apply", plan["plan_id"], code=1))
                plan = self.cli(*args)
                self.cli(*args, "--apply", plan["plan_id"])
                self.assertEqual((dest / "references/guide.txt").read_text(), "third bytes\n")
                self.assertEqual((dest / "local.txt").read_text(), "keep newer local bytes\n")
                self.assertEqual((destination_only / "SKILL.md").read_text(), "local skill\n")
                self.assertEqual(asset.read_text(), "third bytes\n")
                core.commit(self.home)
                if command[1] == "openclaw":
                    root.rename(self.workspace / "archived-fixture")
                else:
                    (profile / "config.yaml").write_text(
                        f"skills:\n  platform_disabled:\n    cli: [{name}]\n"
                    )
                missing = self.cli(*args)
                self.assertEqual(missing["skills"], {name: "missing"})
                self.assertEqual(self.cli(*args, "--apply", missing["plan_id"])["status"], "unchanged")
                self.assertEqual((dest / "references/guide.txt").read_text(), "third bytes\n")

    def test_skill_sync_rejects_unsafe_inputs_before_document_changes(self):
        require_yaml()
        args = [*self.openclaw, "--skill", "fixture-skill"]
        skill = self.workspace / "skills/fixture-skill"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: fixture-skill\ndescription: Test fixture\n---\n\nBody.\n")
        src_doc = self.workspace / "SOUL.md"
        src_doc.write_text("pending document edit\n")
        before = (self.home / "SOUL.md").read_bytes()
        valid = self.cli(*args)
        external = self.root / "outside.txt"
        external.write_text("outside sentinel\n")
        unsafe = skill / "linked.txt"
        for make_link, message in (
            (lambda: unsafe.symlink_to(external), "links or special files"),
            (lambda: os.link(external, unsafe), "ownership, links or size"),
        ):
            make_link()
            self.assertIn(message, self.cli(*args, "--apply", valid["plan_id"], code=1))
            unsafe.unlink()
        self.assertEqual(external.read_text(), "outside sentinel\n")
        target = self.home / "skills/fixture-skill"
        target.symlink_to(self.workspace, target_is_directory=True)
        self.assertIn("symlink is not allowed", self.cli(*args, code=1))
        target.unlink()
        self.assertIn("select each skill", self.cli(*args, "--skill", "fixture-skill", code=1))
        self.assertIn("select each skill", self.cli(*args, "--skill", "../other", code=1))
        (self.home / ".git/info/exclude").write_text("skills/fixture-skill/\n")
        self.assertIn("visible to Git", self.cli(*args, "--apply", valid["plan_id"], code=1))
        self.assertEqual((self.home / "SOUL.md").read_bytes(), before)
        self.assertFalse(target.exists())
        self.assertEqual(core._git(self.home, "diff", "--cached", "--name-only").stdout, "")

    def test_skill_sync_omits_incoming_runtime_paths_without_changing_local_state(self):
        require_yaml()
        profile = self.root / "hermes"
        for args, skill in (
            (self.openclaw, self.workspace / "skills/fixture-skill"),
            (["sync", "hermes", str(self.home), "--source", str(profile)], profile / "skills/fixture-skill"),
        ):
            with self.subTest(source=args[1]):
                skill.mkdir(parents=True)
                (skill / "SKILL.md").write_text("---\nname: fixture-skill\ndescription: Synthetic skill\n---\n")
                (skill / "references").mkdir()
                (skill / "references/guide.md").write_text(args[1])
                (skill / "references/legacy.log").write_text("incoming runtime data")
                (skill / "references/.env").symlink_to(self.root / "missing")
                target = self.home / "skills/fixture-skill"
                if not target.exists():
                    (target / "references/.cache").mkdir(parents=True)
                    (target / "references/.cache/keep").write_text("keep ignored state")
                    (target / "references/legacy.log").write_text("keep prior tracked state")
                    core.commit(self.home)
                plan = self.cli(*args, "--skill", "fixture-skill")
                self.assertEqual(plan["skills"], {"fixture-skill": "update"})
                self.cli(*args, "--skill", "fixture-skill", "--apply", plan["plan_id"])
                self.assertEqual((target / "references/guide.md").read_text(), args[1])
                self.assertEqual((target / "references/legacy.log").read_text(), "keep prior tracked state")
                self.assertEqual((target / "references/.cache/keep").read_text(), "keep ignored state")
                self.assertFalse((target / "references/.env").is_symlink())
                core.commit(self.home)

    def test_hermes_named_profile_memory_precedence_config_opt_out_and_workspace_fallback(self):
        require_yaml()
        source = self.root / "hermes"
        profile = source / "profiles" / "research"
        memories = profile / "memories"
        memories.mkdir(parents=True)
        (source / "SOUL.md").write_text("wrong profile\n")
        (profile / "SOUL.md").write_text("selected profile\n")
        (profile / "config.yaml").write_text("memory:\n  user_profile_enabled: false\n")
        (profile / "MEMORY.md").write_text("root memory\n")
        (memories / "MEMORY.md").write_text("selected memory\n")
        (memories / "USER.md").write_text("disabled user profile\n")
        (profile / "skills").symlink_to(profile / "missing")
        (profile / "hindsight").symlink_to(profile / "missing")
        (self.workspace / "AGENTS.md").write_text("workspace fallback\n")
        args = ["--agents-dir", str(self.root), "sync", "hermes", "helper", "--source", str(source),
                "--profile", "research", "--workspace", str(self.workspace), "--include-memory"]
        preview = self.cli(*args)
        self.assertEqual(preview["files"], {"AGENTS.md": "update", "MEMORY.md": "update", "SOUL.md": "update", "USER.md": "disabled"})
        self.cli(*args, "--apply", preview["plan_id"])
        self.assertEqual((self.home / "SOUL.md").read_text(), "selected profile\n")
        self.assertEqual((self.home / "MEMORY.md").read_text(), "selected memory\n")
        self.assertTrue((self.home / "AGENTS.md").read_text().endswith("workspace fallback\n"))
        self.assertFalse((self.home / ".runtime/hermes").exists())

    def test_stale_plan_cannot_replace_changes_to_source_or_committed_home(self):
        src = self.workspace / "SOUL.md"
        dst = self.home / "SOUL.md"
        src.write_text("v1\n")
        old = self.cli(*self.openclaw)["plan_id"]
        src.write_text("v2\n")
        self.assertIn("preview", self.cli(*self.openclaw, "--apply", old, code=1))
        current = self.cli(*self.openclaw)["plan_id"]
        dst.write_text("my committed change\n")
        core.commit(self.home)
        self.assertIn("preview", self.cli(*self.openclaw, "--apply", current, code=1))
        self.assertEqual(dst.read_text(), "my committed change\n")
        scoped = self.cli(*self.openclaw, "--file", "SOUL.md")
        self.assertEqual(scoped["files"], {"SOUL.md": "update"})
        self.cli(*self.openclaw, "--file", "SOUL.md", "--apply", scoped["plan_id"])
        self.assertEqual(dst.read_text(), "v2\n")

    def test_dirty_home_refuses_apply_before_writing_any_document(self):
        (self.workspace / "SOUL.md").write_text("v1\n")
        (self.home / "AGENTS.md").write_text("unstaged change\n")
        before = (self.home / "SOUL.md").read_bytes()
        plan_id = self.cli(*self.openclaw)["plan_id"]
        self.assertIn("dirty", self.cli(*self.openclaw, "--apply", plan_id, code=1))
        self.assertEqual((self.home / "SOUL.md").read_bytes(), before)

    def test_ignore_index_flags_cannot_hide_uncommitted_target_changes(self):
        args = [*self.openclaw, "--file", "SOUL.md"]
        (self.workspace / "SOUL.md").write_text("source edit\n")
        core._git(self.home, "update-index", "--assume-unchanged", "SOUL.md")
        target = self.home / "SOUL.md"
        target.write_text("hidden local edit\n")
        plan_id = self.cli(*args)["plan_id"]
        self.assertIn("normally tracked", self.cli(*args, "--apply", plan_id, code=1))
        self.assertEqual(target.read_text(), "hidden local edit\n")

    def test_publication_failure_reports_possible_partial_apply(self):
        (self.workspace / "SOUL.md").write_text("persona\n")
        (self.workspace / "AGENTS.md").write_text("instructions\n")
        preview = self.cli(*self.openclaw)
        old_soul = (self.home / "SOUL.md").read_bytes()
        real_publish = source_sync.publish_file

        def publish(root_fd, name, text, **options):
            if name == "SOUL.md":
                raise OSError("injected failure")
            return real_publish(root_fd, name, text, **options)

        with patch.object(source_sync, "publish_file", side_effect=publish):
            message = self.cli(*self.openclaw, "--apply", preview["plan_id"], code=1)
        self.assertIn("may have changed", message)
        self.assertNotIn("injected failure", message)
        self.assertTrue((self.home / "AGENTS.md").read_text().endswith("instructions\n"))
        self.assertEqual((self.home / "SOUL.md").read_bytes(), old_soul)

    def test_unsafe_source_or_destination_is_rejected_and_skipped_files_are_not_opened(self):
        link = self.workspace / "USER.md"
        link.symlink_to(self.home / "USER.md")
        (self.workspace / "SOUL.md").write_text("safe\n")
        self.assertIn("unsafe", self.cli(*self.openclaw, code=1))
        selected = [*self.openclaw, "--file", "SOUL.md"]
        self.assertEqual(self.cli(*selected)["files"], {"SOUL.md": "update"})
        dest = self.home / "SOUL.md"
        dest.unlink()
        os.link(self.workspace / "SOUL.md", dest)
        self.assertIn("unsafe", self.cli(*selected, code=1))
        self.assertIn("overlap", self.cli("sync", "openclaw", str(self.home), "--workspace", str(self.home / "workspace"), code=1))
        self.assertIn("overlap", self.cli("sync", "openclaw", str(self.home), "--workspace", str(self.root), code=1))

    def test_openclaw_does_not_require_yaml_and_only_syncs_explicitly_selected_memory(self):
        (self.workspace / "SOUL.md").write_text("not selected\n")
        (self.workspace / "MEMORY.md").write_text("note\n")
        with patch("soulsteads.hermes_import.require_yaml", side_effect=AssertionError):
            args = [*self.openclaw, "--file", "MEMORY.md", "--include-memory"]
            preview = self.cli(*args)
            self.assertEqual(preview["files"], {"MEMORY.md": "update"})
            self.cli(*args, "--apply", preview["plan_id"])
        self.assertEqual((self.home / "MEMORY.md").read_text(), "note\n")
        self.assertIn("--include-memory", self.cli(*self.openclaw, "--file", "MEMORY.md", code=1))
