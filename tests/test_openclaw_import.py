import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from soulsteads import core
from soulsteads.cli import main


class OpenClawImportTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.source = self.root / 'workspace'
        self.source.mkdir(mode=0o700)
        self.target = self.root / 'helper'
        for name in ('AGENTS.md', 'SOUL.md', 'USER.md', 'MEMORY.md', 'IDENTITY.md'):
            (self.source / name).write_text(f'private fixture {name}\n', encoding='utf-8')
        (self.source / '.env').write_text('PRIVATE_ENV_SENTINEL\n', encoding='utf-8')
        (self.source / 'memory').mkdir(mode=0o700)
        (self.source / 'memory' / 'daily.md').write_text('private daily log', encoding='utf-8')

    def call(self, *flags):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = main(['import-openclaw', 'helper', '--workspace', str(self.source),
                           '--path', str(self.target), '--runtime', 'pi', *flags])
        return result, out.getvalue(), err.getvalue()

    def test_inspect_reports_selection_without_opening_or_printing_excluded_content(self):
        (self.source / 'MEMORY.md').unlink()
        (self.source / 'MEMORY.md').symlink_to(self.root / 'missing')
        status, out, err = self.call()
        self.assertEqual((status, err), (0, ''))
        report = json.loads(out)
        self.assertEqual(report['files'], ['AGENTS.md', 'SOUL.md', 'USER.md'])
        self.assertEqual(report['identity'], 'not-transferred')
        self.assertEqual(report['curated_memory'], 'not-selected')
        self.assertFalse(report['activation_ready'])
        self.assertNotIn(str(self.root), out)
        self.assertNotIn('private fixture', out)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_apply_creates_new_home_with_selected_files_and_no_runtime_state(self):
        status, out, err = self.call('--apply', '--include-memory')
        self.assertEqual((status, err), (0, ''))
        self.assertEqual(json.loads(out)['status'], 'imported')
        self.assertEqual(core.load(self.target)['learning']['mode'], 'off')
        for name in ('SOUL.md', 'USER.md', 'MEMORY.md'):
            self.assertEqual((self.target / name).read_bytes(), (self.source / name).read_bytes())
        self.assertIn('private fixture AGENTS.md', (self.target / 'AGENTS.md').read_text())
        self.assertTrue((self.target / '.runtime/openclaw/IMPORT-RECEIPT.json').is_file())
        for name in ('memory', 'IDENTITY.md', '.env'):
            self.assertFalse((self.target / name).exists())
        self.assertEqual(core._git(self.target, 'status', '--porcelain').stdout, '')
        self.assertTrue((self.source / 'memory/daily.md').exists())

    def verify(self, *flags):
        return subprocess.run(
            [sys.executable, '-m', 'soulsteads', 'verify', str(self.target), *flags],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
            timeout=15, check=False,
        )

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_reports_historical_openclaw_import_without_source_access(self):
        status, out, err = self.call('--apply')
        self.assertEqual((status, err), (0, ''))
        imported = json.loads(out)
        self.source.rename(self.root / 'archived-workspace')

        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report['scope'], 'offline-structural')
        self.assertFalse(report['activation_ready'])
        self.assertIn('runtime-execution', report['not_verified'])
        self.assertIn('openclaw_migration', report)
        migration = report['openclaw_migration']
        self.assertEqual(migration['status'], 'recorded')
        self.assertEqual(migration['imported_documents'], imported['files'])
        self.assertEqual(migration['not_transferred'], imported['not_transferred'])
        self.assertIn('confirm model access', migration['next_action'])
        self.assertNotIn(str(self.root), result.stdout)
        self.assertNotIn('private fixture', result.stdout)

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_reports_unavailable_openclaw_history_without_echoing_invalid_values(self):
        status, _, err = self.call('--apply')
        self.assertEqual((status, err), (0, ''))
        receipt = self.target / '.runtime/openclaw/IMPORT-RECEIPT.json'
        legitimate = receipt.read_bytes()
        bad = json.loads(legitimate)
        bad['files'] = ['PRIVATE_DOCUMENT_SENTINEL']
        for body in (b'{', json.dumps(bad).encode(), b'{"status":1,"status":2}'):
            with self.subTest(body=body):
                receipt.write_bytes(body)
                result = self.verify()
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report['status'], 'passed')
                self.assertEqual(report.get('openclaw_migration'), {'status': 'unavailable'})
                self.assertNotIn('PRIVATE_DOCUMENT_SENTINEL', result.stdout)
                self.assertEqual(receipt.read_bytes(), body)

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_rejects_conflicting_curated_memory_history(self):
        status, _, err = self.call('--apply', '--include-memory')
        self.assertEqual((status, err), (0, ''))
        receipt = self.target / '.runtime/openclaw/IMPORT-RECEIPT.json'
        data = json.loads(receipt.read_bytes())
        good = self.verify()
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn('MEMORY.md', json.loads(good.stdout)['openclaw_migration']['imported_documents'])

        data['curated_memory'] = 'not-selected'
        receipt.write_text(json.dumps(data), encoding='utf-8')
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout).get('openclaw_migration'), {'status': 'unavailable'})

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_does_not_follow_a_linked_openclaw_receipt(self):
        status, _, err = self.call('--apply')
        self.assertEqual((status, err), (0, ''))
        receipt = self.target / '.runtime/openclaw/IMPORT-RECEIPT.json'
        outside = self.root / 'outside-receipt'
        receipt.rename(outside)
        receipt.symlink_to(outside)

        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report.get('openclaw_migration'), {'status': 'unavailable'})
        self.assertIn('private-storage', {finding['id'] for finding in report['findings']})
        self.assertNotIn(str(self.root), result.stdout)

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_keeps_openclaw_history_when_structural_checks_fail(self):
        status, _, err = self.call('--apply')
        self.assertEqual((status, err), (0, ''))
        (self.target / '.git/index').write_bytes(b'invalid index')

        result = self.verify()
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report.get('openclaw_migration', {}).get('status'), 'recorded')

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_verify_text_summary_is_opt_in_and_preserves_exit_codes(self):
        status, _, err = self.call('--apply')
        self.assertEqual((status, err), (0, ''))
        default = self.verify()
        explicit = self.verify('--format', 'json')
        self.assertEqual((explicit.returncode, explicit.stdout), (0, default.stdout))
        self.assertIn('openclaw_migration', json.loads(default.stdout))

        result = self.verify('--format', 'text')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Home checks (offline): passed', result.stdout)
        self.assertIn('Selected runtime: pi (execution not tested)', result.stdout)
        self.assertIn('OpenClaw import history: copied documents: AGENTS.md, SOUL.md, USER.md', result.stdout)
        self.assertIn('Before first launch, confirm model access', result.stdout)
        self.assertIn('Not transferred at import:', result.stdout)
        self.assertNotIn(str(self.root), result.stdout)

        (self.target / 'MEMORY.md').unlink()
        failure = self.verify('--format', 'text')
        self.assertEqual(failure.returncode, 1, failure.stderr)
        self.assertIn('Home checks (offline): failed', failure.stdout)
        self.assertIn('Restore the required Home documents.', failure.stdout)
        self.assertLess(failure.stdout.index('Restore the required Home documents.'),
                        failure.stdout.index('Not tested:'))

    def test_apply_refuses_existing_destination(self):
        self.target.mkdir(mode=0o700)
        keep = self.target / 'keep'
        keep.write_bytes(b'kept')
        status, out, err = self.call('--apply')
        self.assertNotEqual(status, 0)
        self.assertEqual(out, '')
        self.assertIn('destination already exists', err)
        self.assertEqual(keep.read_bytes(), b'kept')

    def test_selected_document_cannot_be_a_link(self):
        (self.source / 'SOUL.md').unlink()
        (self.source / 'SOUL.md').symlink_to(self.source / '.env')
        status, out, err = self.call('--apply')
        self.assertNotEqual(status, 0)
        self.assertEqual(out, '')
        self.assertNotIn('PRIVATE_ENV_SENTINEL', err)
        self.assertFalse(self.target.exists())

    def test_apply_refuses_destination_inside_source(self):
        self.target = self.source / 'nested' / 'helper'
        status, out, err = self.call('--apply')
        self.assertNotEqual(status, 0)
        self.assertEqual(out, '')
        self.assertIn('must not overlap', err)
        self.assertFalse(self.target.parent.exists())

    def test_document_only_inspects_without_yaml_dependency(self):
        with patch('soulsteads.hermes_import.require_yaml', side_effect=AssertionError):
            status, _, err = self.call()
        self.assertEqual((status, err), (0, ''))

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_imports_only_requested_workspace_skills(self):
        (self.source / 'skills').mkdir(mode=0o700)
        for name in ('choose', 'skip'):
            skill = self.source / 'skills' / name
            skill.mkdir(mode=0o700)
            (skill / 'SKILL.md').write_text(
                f'---\nname: {name}\ndescription: A fixture skill\n---\n\n# {name}\n', encoding='utf-8'
            )
            helper = skill / 'helper.sh'
            helper.write_text('exit 99\n', encoding='utf-8')
            helper.chmod(0o700)
        status, out, err = self.call('--apply', '--skill', 'choose')
        self.assertEqual((status, err), (0, ''))
        self.assertEqual(json.loads(out)['skills'], ['choose'])
        self.assertEqual(sorted(p.name for p in (self.target / 'skills').iterdir() if p.is_dir()), ['choose'])
        self.assertEqual((self.target / 'skills/choose/helper.sh').read_bytes(), b'exit 99\n')
        self.assertTrue(os.access(self.target / 'skills/choose/helper.sh', os.X_OK))

    @unittest.skipUnless(sys.platform in {'linux', 'darwin'}, 'Atomic import publication requires Linux or macOS')
    def test_imported_quoted_skill_can_be_reinstalled_with_supporting_files(self):
        skill = self.source / 'skills' / 'qa-release-notes'
        skill.mkdir(parents=True, mode=0o700)
        (skill / 'SKILL.md').write_text(
            '---\nname: qa-release-notes\ndescription: Summarize fixture release notes.\n---\n\nSummarize release notes.\n',
            encoding='utf-8',
        )
        (skill / 'sample.txt').write_text('fixture support data\n', encoding='utf-8')

        status, out, err = self.call('--apply', '--skill', 'qa-release-notes')
        self.assertEqual((status, err), (0, ''))
        self.assertEqual(json.loads(out)['skills'], ['qa-release-notes'])
        imported_skill = self.target / 'skills' / 'qa-release-notes'
        self.assertIn('name: "qa-release-notes"',
                      (imported_skill / 'SKILL.md').read_text(encoding='utf-8'))

        second_home = core.create('second-home', 'opencode', path=self.root / 'second-home')
        installed = core.install_skill(second_home, imported_skill)

        self.assertEqual(installed, second_home / 'skills' / 'qa-release-notes')
        self.assertEqual((installed / 'sample.txt').read_bytes(), b'fixture support data\n')
        result = subprocess.run(
            [sys.executable, '-m', 'soulsteads', 'verify', str(second_home),
             '--no-credential-check'],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
            timeout=15, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'], 'passed')

    def test_conditional_skill_is_not_silently_made_unconditional(self):
        (self.source / 'skills').mkdir(mode=0o700)
        skill = self.source / 'skills' / 'guarded'
        skill.mkdir(mode=0o700)
        (skill / 'SKILL.md').write_text(
            '---\nname: guarded\ndescription: Conditional fixture\n'
            'metadata: {openclaw: {requires: {env: [PRIVATE_ENV_SENTINEL]}}}\n---\n\nBody\n',
            encoding='utf-8',
        )
        status, out, err = self.call('--skill', 'guarded')
        self.assertNotEqual(status, 0)
        self.assertEqual(out, '')
        self.assertIn('OpenClaw-specific skill metadata', err)
        self.assertNotIn('PRIVATE_ENV_SENTINEL', err)
