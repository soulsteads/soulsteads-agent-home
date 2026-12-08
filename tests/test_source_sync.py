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
        self.root = Path(temp.name)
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
