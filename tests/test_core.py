from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from soulsteads.core import (
    HomeError,
    _write_private,
    commit,
    configure,
    create,
    history,
    install_skill,
    load,
    revert,
)

TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


class CoreTests(unittest.TestCase):
    def test_configure_replaces_hardlinked_manifest_without_mutating_external_target(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            home = create("ada", "opencode", base=root / "agents")
            manifest = home / "soulsteads.json"
            external = root / "external.json"
            original = manifest.read_bytes()
            os.link(manifest, external)

            with self.assertRaises(HomeError):
                configure(home, "codex")

            self.assertEqual(external.read_bytes(), original)
            self.assertEqual(manifest.read_bytes(), original)
            self.assertEqual(load(home)["runtime"], "opencode")

    def test_write_private_preserves_preexisting_colliding_temp_file(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            target = Path(temporary) / "private.txt"
            collision = Path(temporary) / ".private.txt.collision.tmp"
            collision.write_bytes(b"pre-existing")

            with (
                patch("soulsteads.core.secrets.token_hex", return_value="collision"),
                self.assertRaises(FileExistsError),
            ):
                _write_private(target, "replacement")

            self.assertEqual(collision.read_bytes(), b"pre-existing")
            self.assertFalse(target.exists())

    def test_install_skill_preserves_source_executable_files_as_owner_executable(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            home = create("ada", "opencode", base=root / "agents")
            source = root / "source"
            scripts = source / "scripts"
            scripts.mkdir(parents=True)
            (source / "SKILL.md").write_text(
                "---\nname: executable-skill\ndescription: A useful skill.\n---\n",
                encoding="utf-8",
            )
            check = scripts / "check.sh"
            check.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            check.chmod(0o700)

            installed = install_skill(home, source)

            self.assertEqual(
                stat.S_IMODE((installed / "scripts/check.sh").stat().st_mode), 0o700
            )

    def test_install_skill_accepts_only_literal_quoted_or_bare_slug_names(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            home = create("ada", "opencode", base=root / "agents")
            for name_line in (
                "name: 'single-quoted-skill'",
                "name: bare-skill",
            ):
                with self.subTest(name_line=name_line):
                    source = root / f"source-{name_line.split(': ')[1].strip(chr(39) + chr(34))}"
                    source.mkdir()
                    (source / "SKILL.md").write_text(
                        f"---\n{name_line}\ndescription: A useful skill.\n---\n",
                        encoding="utf-8",
                    )
                    installed = install_skill(home, source)
                    expected = name_line.split(": ", 1)[1].strip("'\\\"")
                    self.assertEqual(installed, home / "skills" / expected)

            for malformed, expected_path in (
                ('name: "mismatched-slug\'', "mismatched-slug"),
                ('name: "bad/slug"', "bad-slug"),
            ):
                with self.subTest(malformed=malformed):
                    source = root / f"invalid-{expected_path}"
                    source.mkdir()
                    (source / "SKILL.md").write_text(
                        f"---\n{malformed}\ndescription: A useful skill.\n---\n",
                        encoding="utf-8",
                    )
                    before = sorted(path.name for path in (home / "skills").iterdir())
                    with self.assertRaises(HomeError):
                        install_skill(home, source)
                    self.assertEqual(
                        sorted(path.name for path in (home / "skills").iterdir()), before
                    )

    def test_install_skill_requires_safe_valid_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            home = create("ada", "opencode", base=root / "agents")
            source = root / "source"
            source.mkdir()
            (source / "SKILL.md").write_text(
                "---\nname: useful-skill\ndescription: A useful skill.\n---\n\n# Skill\n",
                encoding="utf-8",
            )
            installed = install_skill(home, source)
            self.assertEqual(installed, home / "skills" / "useful-skill")
            self.assertTrue((installed / "SKILL.md").is_file())
            with self.assertRaises(HomeError):
                install_skill(home, source)
            unsafe = root / "unsafe"
            unsafe.mkdir()
            (unsafe / "SKILL.md").write_text(
                "---\nname: bad\ndescription: x\n---\n", encoding="utf-8"
            )
            (unsafe / ".env").write_text("no", encoding="utf-8")
            with self.assertRaises(HomeError):
                install_skill(home, unsafe)

    def test_commit_uses_safe_allowlist_and_restore_snapshot(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            home = create("ada", "opencode", base=Path(temporary) / "agents")
            initial = subprocess.run(
                ["git", "-C", str(home), "rev-parse", "HEAD"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            original_soul = (home / "SOUL.md").read_text(encoding="utf-8")
            (home / "SOUL.md").write_text("# Soul\n\nChanged.\n", encoding="utf-8")
            change = commit(home, "Change soul")
            self.assertIn("Change soul", history(home))
            (home / "credentials").write_text("do-not-stage", encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(home), "add", "-f", "credentials"], check=True
            )
            with self.assertRaises(HomeError):
                commit(home, "must fail")
            subprocess.run(
                ["git", "-C", str(home), "reset", "--", "credentials"], check=True
            )
            (home / "credentials").unlink()
            restored = revert(home, initial)
            self.assertNotEqual(restored, change)
            self.assertIn("Restore", history(home))
            self.assertEqual(
                (home / "SOUL.md").read_text(encoding="utf-8"), original_soul
            )

    def test_revert_keeps_private_files_private_under_normal_umask(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            home = create("ada", "pi", base=Path(temporary), with_skills=False)
            baseline = subprocess.check_output(
                ["git", "-C", str(home), "rev-parse", "HEAD"], text=True
            ).strip()
            soul = home / "SOUL.md"
            original = soul.read_bytes()
            soul.write_bytes(original + b"Changed.\n")
            commit(home, "Update SOUL.md")
            previous = os.umask(0o022)
            try:
                revert(home, baseline)
            finally:
                os.umask(previous)
            self.assertEqual(soul.read_bytes(), original)
            self.assertEqual(stat.S_IMODE(soul.stat().st_mode), 0o600)

    def test_revert_restores_crlf_settings_bytes(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            home = create(
                "ada", "pi", base=Path(temporary) / "agents", with_skills=False
            )
            subprocess.run(
                ["git", "-C", str(home), "config", "core.autocrlf", "false"],
                check=True,
            )
            settings = home / ".pi" / "settings.json"
            original = b'{\r\n  "defaultModel": "qa-baseline"\r\n}\r\n'
            settings.write_bytes(original)
            baseline = commit(home, "Baseline native Pi settings")
            settings.write_bytes(b'{\r\n  "defaultModel": "qa-updated"\r\n}\r\n')
            commit(home, "Change model")
            restored = revert(home, baseline)
            self.assertNotEqual(restored, baseline)
            self.assertEqual(settings.read_bytes(), original)
            self.assertIn(f"Restore {baseline}", history(home))

    def test_revert_signing_failure_leaves_home_ready_to_retry(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            home = create("helper", "pi", base=root / "agents", with_skills=False)

            def git(*args):
                return subprocess.check_output(["git", "-C", str(home), *args])

            baseline = git("rev-parse", "HEAD").decode().strip()
            soul = home / "SOUL.md"
            updated = b"# Updated inventory instructions\n"
            soul.write_bytes(updated)
            before = commit(home, "Update inventory instructions")
            index = git("ls-files", "--stage", "-z")
            ignored = home / "workspace" / "report.txt"
            ignored.write_bytes(b"local report\n")
            signer = root / "refuse-signing"
            signer.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            signer.chmod(0o700)
            git("config", "gpg.format", "openpgp")
            git("config", "gpg.program", str(signer))
            git("config", "commit.gpgsign", "true")

            with self.assertRaisesRegex(HomeError, "failed to sign"):
                revert(home, baseline)
            self.assertEqual(git("rev-parse", "HEAD").decode().strip(), before)
            self.assertEqual(git("ls-files", "--stage", "-z"), index)
            self.assertEqual(git("status", "--porcelain"), b"")
            self.assertEqual(soul.read_bytes(), updated)
            self.assertEqual(ignored.read_bytes(), b"local report\n")

            git("config", "commit.gpgsign", "false")
            restored = revert(home, baseline)
            self.assertEqual(git("rev-parse", f"{restored}^"), (before + "\n").encode())
            self.assertEqual(git("rev-parse", f"{restored}^{{tree}}"),
                             git("rev-parse", f"{baseline}^{{tree}}"))
            self.assertEqual(ignored.read_bytes(), b"local report\n")

    def test_load_reads_only_standalone_manifest(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            home = create("ada", "opencode", base=Path(temporary) / "agents")
            manifest = load(home)
            self.assertEqual(
                {key: manifest[key] for key in ("schema_version", "name", "runtime")},
                {"schema_version": 1, "name": "ada", "runtime": "opencode"},
            )
            self.assertIn("managed_files", manifest)
            (home / "soulsteads.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(HomeError):
                load(home)

    def test_create_rejects_existing_target_invalid_name_and_nested_git(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            root = Path(temporary)
            with self.assertRaises(HomeError):
                create("Not a slug", "opencode", base=root)
            existing = root / "agents" / "ada"
            existing.mkdir(parents=True)
            with self.assertRaises(HomeError):
                create("ada", "opencode", base=root / "agents")
            nested = root / "parent"
            nested.mkdir()
            subprocess.run(["git", "-C", str(nested), "init", "--quiet"], check=True)
            with self.assertRaises(HomeError):
                create("ada", "opencode", base=nested / "agents")

    def test_create_makes_private_git_home_with_generic_identity_files(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temporary:
            base = Path(temporary) / "agents"
            home = create("ada", "opencode", base=base)
            self.assertEqual(home, base / "ada")
            self.assertTrue((home / ".git").is_dir())
            self.assertEqual(
                json.loads((home / "soulsteads.json").read_text())["name"], "ada"
            )
            for relative in (
                "USER.md",
                "SOUL.md",
                "AGENTS.md",
                "MEMORY.md",
                "workspace/.gitkeep",
            ):
                self.assertTrue((home / relative).is_file(), relative)
            self.assertEqual(stat.S_IMODE(home.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((home / "USER.md").stat().st_mode), 0o600)
            self.assertEqual(
                subprocess.run(
                    ["git", "-C", str(home), "log", "-1", "--format=%an <%ae>"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip(),
                "Soulsteads <soulsteads@localhost>",
            )


if __name__ == "__main__":
    unittest.main()
