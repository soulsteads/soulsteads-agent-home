"""Explicit workspace versioning uses the existing local Home history."""

import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from soulsteads import cli, core
from soulsteads.verification import verify_home


class WorkspaceTrackingTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name).resolve()
        self.home = core.create("helper", "pi", path=self.root / "home")

    def git(self, *args):
        return core._git(self.home, *args).stdout

    def write(self, path, text="Synthetic workspace output\n"):
        target = self.home / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def test_commit_opt_in_is_per_path_and_identity_restore_leaves_it_alone(self):
        chosen = "workspace/reports/report [1].md"
        other = "workspace/reports/report 1.md"
        tracked = self.write(chosen)
        self.write(other)
        self.write("USER.md", "A generic correction\n")
        core.commit(self.home, "Update identity only")
        self.assertNotIn(chosen, self.git("ls-tree", "-r", "--name-only", "HEAD"))

        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = cli.main(["commit", str(self.home), "--workspace-file", chosen])
        self.assertEqual(result, 0)
        first = self.git("rev-parse", "HEAD").strip()
        self.assertEqual(self.git("show", f"HEAD:{chosen}"), tracked.read_text())
        self.assertNotIn(other, self.git("ls-tree", "-r", "--name-only", "HEAD"))

        tracked.write_text("Second version\n")
        self.write("USER.md", "Another generic correction\n")
        core.commit(self.home, "No workspace changes without an explicit path")
        self.assertNotEqual(self.git("show", f"HEAD:{chosen}"), tracked.read_text())
        core.commit(self.home, "Version the workspace change", workspace_files=[chosen])
        story = self.git("rev-parse", "HEAD").strip()
        core.revert(self.home, first)
        self.assertNotEqual(self.git("rev-parse", "HEAD").strip(), first)
        self.assertNotEqual(self.git("rev-parse", "HEAD").strip(), story)
        self.assertEqual((self.home / "USER.md").read_text(), "A generic correction\n")
        self.assertEqual(tracked.read_text(), "Second version\n")
        self.assertEqual(self.git("show", f"HEAD:{chosen}"), "Second version\n")
        self.assertEqual((self.home / other).read_text(), "Synthetic workspace output\n")

    def test_unchanged_commit_reports_no_changes_instead_of_unsafe_index(self):
        name = "workspace/report.md"
        self.write(name)
        revision = core.commit(self.home, workspace_files=[name])

        for options in ([], ["--workspace-file", name]):
            with self.subTest(options=options):
                with (
                    redirect_stdout(io.StringIO()) as stdout,
                    redirect_stderr(io.StringIO()) as stderr,
                ):
                    result = cli.main(["commit", str(self.home), *options])
                self.assertEqual(result, 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(stderr.getvalue(), "soulsteads: no changes to commit\n")
                self.assertEqual(self.git("rev-parse", "HEAD").strip(), revision)
                self.assertEqual(self.git("status", "--porcelain"), "")

    def test_protected_or_invalid_selection_does_not_stage_companion_file(self):
        good = "workspace/report.md"
        self.write(good)
        self.write("workspace/.env.local")
        self.write("workspace/.runtime/run.json")
        self.write("workspace/sessions/transcript.jsonl")
        outside = self.root / "outside.md"
        outside.write_text("Foreign file\n")
        os.link(outside, self.home / "workspace/linked.md")
        initial = self.git("rev-parse", "HEAD")
        index = (self.home / ".git/index").read_bytes()
        for bad in (
            "workspace", "workspace/", "workspace/../USER.md", "workspace//report.md",
            "workspace/./report.md", "workspace/absent.md", "workspace/.env.local",
            "workspace/.runtime/run.json", "workspace/sessions/transcript.jsonl",
            "workspace/linked.md", "USER.md", "./workspace/report.md", str(outside),
        ):
            with self.subTest(path=bad), self.assertRaises(core.HomeError):
                core.commit(self.home, workspace_files=[good, bad])
        self.assertEqual(self.git("rev-parse", "HEAD"), initial)
        self.assertEqual((self.home / ".git/index").read_bytes(), index)

    def test_unselected_force_staged_file_refuses_even_when_others_are_selected(self):
        self.write("workspace/first.md")
        self.write("workspace/second.md")
        self.git("add", "-f", "--", "workspace/second.md")
        before = (self.home / ".git/index").read_bytes()
        with self.assertRaisesRegex(core.HomeError, "index contains unsafe paths"):
            core.commit(self.home, workspace_files=["workspace/first.md"])
        self.assertEqual((self.home / ".git/index").read_bytes(), before)

    def test_opted_in_tracked_file_can_be_deleted_and_recovered_with_git(self):
        name = "workspace/notes.md"
        tracked = self.write(name)
        first = core.commit(self.home, workspace_files=[name])
        tracked.unlink()
        deletion = core.commit(self.home, workspace_files=[name])
        self.assertNotEqual(first, deletion)
        self.assertNotIn(name, self.git("ls-tree", "-r", "--name-only", "HEAD"))
        self.git("restore", f"--source={first}", "--", name)
        self.assertEqual(tracked.read_text(), "Synthetic workspace output\n")

    def test_multiple_workspace_paths_store_exact_bytes_for_git_restore(self):
        names = ["workspace/report.txt", "workspace/data.bin"]
        paths = [self.write(name) for name in names]
        original = [b"One\r\nTwo\r\n", b"\x00\xff\r\n"]
        for path, data in zip(paths, original):
            path.write_bytes(data)
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(cli.main([
                "commit", str(self.home), "--workspace-file", names[0],
                "--workspace-file", names[1],
            ]), 0)
        revision = stdout.getvalue().strip()
        for path in paths:
            path.write_bytes(b"New contents\r\n")
        core.commit(self.home, workspace_files=names)
        self.git("restore", f"--source={revision}", "--", *names)
        self.assertEqual([path.read_bytes() for path in paths], original)

    def test_restore_refuses_to_overwrite_ignored_output_at_historical_path(self):
        name = "workspace/report.md"
        tracked = self.write(name)
        first = core.commit(self.home, workspace_files=[name])
        tracked.unlink()
        deletion = core.commit(self.home, workspace_files=[name])
        tracked.write_text("New, untracked output\n")
        with self.assertRaisesRegex(core.HomeError, "no managed Home changes"):
            core.revert(self.home, first)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), deletion)
        self.assertEqual(tracked.read_text(), "New, untracked output\n")

    def test_nested_repository_files_are_not_added(self):
        name = "workspace/project/report.md"
        target = self.write(name)
        subprocess.run(["git", "init", "-q", str(target.parent)], check=True)
        with self.assertRaisesRegex(core.HomeError, "nested Git repository"):
            core.commit(self.home, workspace_files=[name])
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_restore_does_not_write_inside_a_nested_repository(self):
        name = "workspace/project/report.md"
        target = self.write(name)
        first = core.commit(self.home, workspace_files=[name])
        target.unlink()
        deletion = core.commit(self.home, workspace_files=[name])
        subprocess.run(["git", "init", "-q", str(target.parent)], check=True)
        with self.assertRaisesRegex(core.HomeError, "no managed Home changes"):
            core.revert(self.home, first)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), deletion)
        self.assertFalse(target.exists())

    def test_file_larger_than_workspace_limit_is_refused(self):
        name = "workspace/large.dat"
        target = self.write(name)
        with target.open("wb") as stream:
            stream.truncate(64 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(core.HomeError, "64 MiB"):
            core.commit(self.home, workspace_files=[name])
        self.assertNotIn(name, self.git("ls-files", "--cached"))

    def test_workspace_path_checks_also_apply_during_verification(self):
        name = "workspace/report.md"
        self.write(name)
        core.commit(self.home, workspace_files=[name])

        def private_status():
            return next(
                item["status"] for item in verify_home(self.home)["findings"]
                if item["id"] == "private-storage"
            )

        self.assertEqual(private_status(), "passed")
        private = "workspace/sessions/state.json"
        self.write(private)
        self.git("add", "-f", "--", private)
        self.assertEqual(private_status(), "failed")

    def test_file_cannot_implicitly_delete_tracked_descendants(self):
        child = "workspace/reports/report.md"
        target = self.write(child)
        initial = core.commit(self.home, workspace_files=[child])
        target.unlink()
        target.parent.rmdir()
        self.write("workspace/reports")
        index = (self.home / ".git/index").read_bytes()
        with self.assertRaisesRegex(core.HomeError, "record deletions first"):
            core.commit(self.home, workspace_files=["workspace/reports"])
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), initial)
        self.assertEqual((self.home / ".git/index").read_bytes(), index)

    def test_workspace_edit_during_snapshot_is_not_committed(self):
        name = "workspace/report.md"
        git = core._git_bytes
        index = self.home / ".git/index"

        for phase in ("hash-object", "update-index"):
            with self.subTest(phase=phase):
                report = self.write(name)
                self.write("USER.md", "An independently staged edit\n")
                self.git("add", "--", "USER.md")
                edited_identity = f"A newer identity edit during {phase}\n"
                self.write("USER.md", edited_identity)
                initial = self.git("rev-parse", "HEAD")
                before = index.read_bytes()
                git_entries = set((self.home / ".git").iterdir())
                edited = False

                def concurrent_edit(home, *args, trigger=phase, output=report, **options):
                    nonlocal edited
                    result = git(home, *args, **options)
                    if args[0] == trigger:
                        output.write_text("New version from a concurrent editor\n")
                        edited = True
                    return result

                with (
                    patch.object(core, "_git_bytes", side_effect=concurrent_edit),
                    self.assertRaisesRegex(core.HomeError, "workspace selection changed"),
                ):
                    core.commit(self.home, workspace_files=[name])

                self.assertTrue(edited)
                self.assertEqual(self.git("rev-parse", "HEAD"), initial)
                self.assertEqual(index.read_bytes(), before)
                self.assertEqual(set((self.home / ".git").iterdir()), git_entries)
                self.assertEqual(self.git("show", ":USER.md"), "An independently staged edit\n")
                self.assertEqual((self.home / "USER.md").read_text(), edited_identity)
                self.assertEqual(report.read_text(), "New version from a concurrent editor\n")
                self.assertNotIn(name, self.git("ls-files", "--cached"))
                revision = core.commit(self.home, "Commit only the managed edit")
                self.assertEqual(self.git("show", f"{revision}:USER.md"), edited_identity)
                self.assertNotIn(name, self.git("ls-tree", "-r", "--name-only", revision))

    def test_workspace_selection_keeps_an_existing_git_index_lock(self):
        name = "workspace/report.md"
        report = self.write(name)
        index = self.home / ".git/index"
        lock = index.with_name("index.lock")
        initial = self.git("rev-parse", "HEAD")
        before = index.read_bytes()
        lock.write_bytes(b"another Git operation")

        with self.assertRaisesRegex(core.HomeError, "Git index is locked"):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(lock.read_bytes(), b"another Git operation")
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(self.git("rev-parse", "HEAD"), initial)
        self.assertEqual(report.read_text(), "Synthetic workspace output\n")

    def test_workspace_guard_accepts_git_247_symbolic_head_only_with_exact_branch(self):
        head = self.git("rev-parse", "HEAD").strip()
        branch = self.git("symbolic-ref", "HEAD").strip()
        zero = "0" * len(head)
        new = self.git("commit-tree", "HEAD^{tree}", "-p", head, "-m", "Next commit").strip()
        index = self.root / "index"
        core._workspace_ref_guard(self.home, index, head, branch)

        def prepare(*rows):
            return subprocess.run(
                [self.root / "reference-transaction", "prepared"], cwd=self.home,
                input="".join(f"{old} {target} {ref}\n" for old, target, ref in rows),
                capture_output=True, text=True,
            ).returncode

        # Git 2.47 reports a zero old ID for the symbolic HEAD reflog row
        # in both verify-only and publishing transactions.
        for target in (zero, new):
            with self.subTest(target=target):
                self.assertEqual(prepare((zero, target, "HEAD"), (head, target, branch)), 0)
                self.assertEqual(prepare((head, target, branch)), 0)
        for rows in (
            [(zero, new, "HEAD")],
            [(zero, new, "HEAD"), (zero, new, branch)],
            [(zero, new, "HEAD"), (new, new, branch)],
            [(new, new, "HEAD"), (head, new, branch)],
            [(zero, new, "HEAD"), (head, zero, branch)],
        ):
            with self.subTest(rows=rows):
                self.assertNotEqual(prepare(*rows), 0)

        self.git("branch", "other")
        self.git("symbolic-ref", "HEAD", "refs/heads/other")
        self.assertNotEqual(prepare((zero, new, "HEAD"), (head, new, branch)), 0)
        self.git("checkout", "--detach")
        self.assertNotEqual(prepare((zero, new, "HEAD"), (head, new, branch)), 0)
        core._workspace_ref_guard(self.home, index, head, "")
        self.assertNotEqual(prepare((zero, new, "HEAD")), 0)

    def test_workspace_commit_refuses_a_concurrent_git_commit(self):
        name = "workspace/report.md"
        self.write(name)
        initial = self.git("rev-parse", "HEAD").strip()
        index = self.home / ".git/index"
        self.write("USER.md", "An earlier staged identity edit\n")
        self.git("add", "--", "USER.md")
        before = index.read_bytes()
        git_entries = set((self.home / ".git").iterdir())
        independent_index = self.root / "independent-index"
        other_content = "A concurrent Git client's SOUL change\n"
        blob = subprocess.check_output(
            ["git", "-C", str(self.home), "hash-object", "-w", "--stdin"],
            input=other_content, text=True,
        ).strip()
        env = {**os.environ, "GIT_INDEX_FILE": str(independent_index)}
        self.addCleanup(independent_index.unlink, missing_ok=True)
        subprocess.run(["git", "-C", str(self.home), "read-tree", initial], env=env, check=True)
        subprocess.run(
            ["git", "-C", str(self.home), "update-index", "--cacheinfo", f"100644,{blob},SOUL.md"],
            env=env, check=True,
        )
        other_tree = subprocess.check_output(
            ["git", "-C", str(self.home), "write-tree"], env=env, text=True,
        ).strip()
        other = self.git("commit-tree", other_tree, "-p", initial, "-m", "Concurrent Git commit").strip()
        git = core._git

        def advance_head(home, *args, **options):
            if "commit" in args:
                git(home, "update-ref", "HEAD", other, initial)
            return git(home, *args, **options)

        with (
            patch.object(core, "_git", side_effect=advance_head),
            self.assertRaisesRegex(core.HomeError, "Git history changed before workspace commit"),
        ):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("rev-parse", "HEAD").strip(), other)
        self.assertEqual(self.git("show", "HEAD:SOUL.md"), other_content)
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(set((self.home / ".git").iterdir()), git_entries)
        self.assertNotIn(name, self.git("ls-files", "--cached"))

    def test_workspace_commit_refuses_a_branch_switch_at_the_same_commit(self):
        name = "workspace/report.md"
        self.write(name)
        initial = self.git("rev-parse", "HEAD").strip()
        branch = self.git("symbolic-ref", "HEAD").strip()
        self.git("branch", "parallel")
        index = self.home / ".git/index"
        before = index.read_bytes()
        git = core._git

        def switch_ref(home, *args, **options):
            if "commit" in args:
                git(home, "symbolic-ref", "HEAD", "refs/heads/parallel")
            return git(home, *args, **options)

        with (
            patch.object(core, "_git", side_effect=switch_ref),
            self.assertRaisesRegex(core.HomeError, "Git history changed before workspace commit"),
        ):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("symbolic-ref", "HEAD").strip(), "refs/heads/parallel")
        self.assertEqual(self.git("rev-parse", branch).strip(), initial)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), initial)
        self.assertEqual(index.read_bytes(), before)

    def test_workspace_commit_refuses_without_a_prepared_guard(self):
        name = "workspace/report.md"
        self.write(name)
        initial = self.git("rev-parse", "HEAD")
        index = self.home / ".git/index"
        before = index.read_bytes()
        git = core._git

        def ignore_guard(home, *args, **options):
            if "update-ref" in args and "--stdin" in args:
                args = args[2:]
            return git(home, *args, **options)

        with (
            patch.object(core, "_git", side_effect=ignore_guard),
            self.assertRaisesRegex(core.HomeError, "Git did not run the workspace commit guard"),
        ):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("rev-parse", "HEAD"), initial)
        self.assertEqual(index.read_bytes(), before)

    def test_workspace_commit_cleans_up_auto_merge_ref(self):
        name = "workspace/report.md"
        selected = self.write(name)
        initial = self.git("rev-parse", "HEAD").strip()
        tree = self.git("rev-parse", "HEAD^{tree}").strip()
        self.git("update-ref", "--no-deref", "AUTO_MERGE", tree)

        committed = core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("rev-parse", f"{committed}^").strip(), initial)
        self.assertEqual(self.git("show", f"{committed}:{name}"), selected.read_text())
        cleanup = subprocess.run(
            ["git", "-C", str(self.home), "rev-parse", "--verify", "--quiet", "AUTO_MERGE"],
            capture_output=True, check=False,
        )
        self.assertEqual(cleanup.returncode, 1)
        self.assertFalse(cleanup.stdout)

    def test_detached_workspace_commit_skips_configured_user_hooks(self):
        initial = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "--detach")
        name = "workspace/report.md"
        report = self.write(name)
        hooks = self.root / "user-hooks"
        hooks.mkdir()
        for name_of_hook in ("pre-commit", "reference-transaction"):
            hook = hooks / name_of_hook
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o700)
        self.git("config", "--local", "core.hooksPath", str(hooks))

        revision = core.commit(self.home, "Save the report from a detached Home", workspace_files=[name])

        self.assertEqual(self.git("rev-parse", "HEAD").strip(), revision)
        self.assertEqual(self.git("rev-parse", "HEAD^").strip(), initial)
        self.assertEqual(self.git("show", f"HEAD:{name}"), report.read_text())
        self.assertEqual(self.git("config", "--local", "core.hooksPath").strip(), str(hooks))

    def test_workspace_commit_refuses_a_native_git_operation_before_staging(self):
        name = "workspace/report.md"
        report = self.write(name)
        initial = self.git("rev-parse", "HEAD").strip()
        git_dir = self.home / ".git"
        index = git_dir / "index"
        before = index.read_bytes()
        sentinels = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
        for marker in sentinels + ("rebase-merge", "rebase-apply", "sequencer"):
            with self.subTest(marker=marker):
                path = git_dir / marker
                if marker in sentinels:
                    path.write_text(initial + "\n")
                else:
                    path.mkdir()
                try:
                    with self.assertRaisesRegex(core.HomeError, "workspace selection cannot run during a Git"):
                        core.commit(self.home, workspace_files=[name])
                    self.assertEqual(self.git("rev-parse", "HEAD").strip(), initial)
                    self.assertEqual(index.read_bytes(), before)
                    self.assertTrue(path.exists())
                    self.assertFalse(index.with_name("index.lock").exists())
                    self.assertFalse(list(git_dir.glob("workspace-index-*")))
                    self.assertEqual(report.read_text(), "Synthetic workspace output\n")
                finally:
                    if marker in sentinels:
                        path.unlink()
                    else:
                        path.rmdir()
        # Git can retain this ref when rebase completes and removes its directories.
        (git_dir / "REBASE_HEAD").write_text(initial + "\n")
        self.git("branch", "CHERRY_PICK_HEAD", initial)
        self.git("branch", "REVERT_HEAD", initial)
        result = core.commit(self.home, workspace_files=[name])
        self.assertEqual(self.git("show", f"{result}:{name}"), report.read_text())

    def test_workspace_commit_refuses_when_git_cannot_read_operation_state(self):
        name = "workspace/report.md"
        report = self.write(name)
        opening = self.git("rev-parse", "HEAD")
        index = self.home / ".git/index"
        before = index.read_bytes()
        git = core._git

        def fail_lookup(home, *args, **options):
            if args == ("config", "--local", "--get", "extensions.refStorage"):
                return subprocess.CompletedProcess(args, 0, "reftable\n", "")
            if args == ("show-ref", "--exists", "CHERRY_PICK_HEAD"):
                return subprocess.CompletedProcess(args, 2, "", "error: reference does not exist\n")
            if args == ("show-ref", "--exists", "REVERT_HEAD"):
                return subprocess.CompletedProcess(args, 1, "", "cannot read reference table\n")
            return git(home, *args, **options)

        with (
            patch.object(core, "_git", side_effect=fail_lookup),
            self.assertRaisesRegex(core.HomeError, "cannot check Git operation state for REVERT_HEAD"),
        ):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("rev-parse", "HEAD"), opening)
        self.assertEqual(index.read_bytes(), before)
        self.assertFalse(index.with_name("index.lock").exists())
        self.assertFalse(list(index.parent.glob("workspace-index-*")))
        self.assertEqual(report.read_text(), "Synthetic workspace output\n")

    def test_later_git_failure_preserves_recorded_workspace_commit_and_exact_index(self):
        name = "workspace/report.md"
        report = self.write(name)
        self.write("USER.md", "An older staged description\n")
        self.git("add", "--", "USER.md")
        self.write("USER.md", "The newer worktree description\n")
        opening = self.git("rev-parse", "HEAD").strip()
        index = self.home / ".git/index"
        prior_index = index.read_bytes()
        git = core._git

        def fail_after_publication(home, *args, **options):
            result = git(home, *args, **options)
            if "commit" in args:
                self.assertEqual(result.returncode, 0)
                result.returncode = 73
                result.stderr = "Synthetic failure after real Git ref publication"
            return result

        with (
            patch.object(core, "_git", side_effect=fail_after_publication),
            self.assertRaisesRegex(core.HomeError, "Git recorded workspace commit .* and its index was installed"),
        ):
            core.commit(self.home, workspace_files=[name])

        result = self.git("rev-parse", "HEAD").strip()
        self.assertNotEqual(result, opening)
        self.assertEqual(self.git("rev-parse", "HEAD^").strip(), opening)
        self.assertEqual(self.git("show", f"{result}:{name}"), report.read_text())
        self.assertEqual(self.git("show", "HEAD:USER.md"), "The newer worktree description\n")
        self.assertNotEqual(index.read_bytes(), prior_index)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertFalse(index.with_name("index.lock").exists())
        self.assertFalse(list(index.parent.glob("workspace-index-*")))

    def test_later_git_failure_does_not_install_a_diverged_temporary_index(self):
        name = "workspace/report.md"
        report = self.write(name)
        opening = self.git("rev-parse", "HEAD").strip()
        index = self.home / ".git/index"
        prior_index = index.read_bytes()
        git = core._git

        def fail_with_changed_index(home, *args, **options):
            result = git(home, *args, **options)
            if "commit" in args:
                self.assertEqual(result.returncode, 0)
                git(home, "update-index", "--force-remove", "--", name, index=options["index"])
                result.returncode = 73
                result.stderr = "Synthetic failed cleanup also changed tentative staging"
            return result

        with (
            patch.object(core, "_git", side_effect=fail_with_changed_index),
            self.assertRaisesRegex(core.HomeError, "Git recorded workspace commit .* but its index could not"),
        ):
            core.commit(self.home, workspace_files=[name])

        self.assertEqual(self.git("rev-parse", "HEAD^").strip(), opening)
        self.assertEqual(self.git("show", f"HEAD:{name}"), report.read_text())
        self.assertEqual(index.read_bytes(), prior_index)
        self.assertFalse(index.with_name("index.lock").exists())
        self.assertFalse(list(index.parent.glob("workspace-index-*")))
