"""Run the PR gate against disposable local branches and merge commits."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / 'tools/check-pr.py'
TEMPLATE = (ROOT / '.github/pull_request_template.md').read_text()


class PullRequestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.org')
        self.base = self.commit('base.txt', 'Base')
        self.git('switch', '-qc', 'task')
        self.head = self.commit('change.txt', 'Change')
        self.body = (TEMPLATE.replace('## How was', 'Fix stale state.\n\n## How was')
                     .replace('- Revision:', '- Revision: ' + self.head[:12])
                     .replace('- Checks:', '- Checks: Reload after saving')
                     .replace('- Results:', '- Results: New edits survived')
                     .replace('- Limitations:', '- Limitations: None')
                     + '\nRevert if settings fail to load.\n')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, env=self.env,
                                       text=True).strip()

    def commit(self, name, text):
        (self.root / name).write_text(text + '\n')
        self.git('add', name)
        self.git('commit', '-qm', 'Fixture')
        return self.git('rev-parse', 'HEAD')

    def check(self, body, error=None, event=False):
        path = self.root / 'input'
        if event:
            path.write_text(json.dumps({'pull_request': {
                'base': {'sha': self.base}, 'head': {'sha': self.head}, 'body': body}}))
            args = ['--event', path]
        else:
            path.write_text(body)
            args = ['--base', self.base, '--body', path]
        result = subprocess.run(['python3', CHECK, *args], env=self.env, cwd=self.root,
                                capture_output=True, text=True, timeout=10)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_exact_merge_and_edited_body(self):
        self.check(self.body)
        self.check(self.body, 'Checkout', event=True)
        self.git('switch', '-q', 'main')
        self.git('merge', '--no-ff', '-qm', 'Merge', 'task')
        self.check(self.body.replace('\n', '\r\n'), event=True)
        self.check(None, 'headings', event=True)
        self.check(self.body.replace('New edits survived', 'TODO'), 'Results', event=True)
        self.base, self.head = self.head, self.base
        self.check(self.body, 'Checkout', event=True)

    def test_stale_branch_even_when_merge_is_clean(self):
        self.git('switch', '-q', 'main')
        self.base = self.commit('other.txt', 'New base')
        self.git('switch', '-q', 'task')
        self.check(self.body, 'update the branch')

    def test_committed_diff_with_clean_worktree(self):
        for text in ('trailing ', '<<<<<<< conflict'):
            self.commit('bad.txt', text)
            self.assertEqual(self.git('diff', '--check'), '')
            self.check(self.body, 'git diff --check')
        self.base = self.git('rev-parse', 'HEAD')
        self.check(self.body, 'no changes')

    def test_incomplete_or_stale_description(self):
        self.check(TEMPLATE, 'What changes')
        for original, replacement, field in (
                ('Fix stale state.', '<!-- hidden -->', 'What changes'),
                ('Reload after saving', '', 'Checks'),
                ('New edits survived', 'TBD', 'Results'),
                ('New edits survived', 'TBD!', 'Results'),
                ('New edits survived', 'T.B.D.', 'Results'),
                ('New edits survived', '[](/docs)', 'Results'),
                ('New edits survived', '[TODO](#anchor)', 'Results'),
                ('Reload after saving', 'TODO:', 'Checks'),
                ('Reload after saving', '<br>', 'Checks'),
                ('New edits survived', '<b>&nbsp;</b>', 'Results'),
                ('None', '...', 'Limitations'),
                ('Revert if settings fail to load.', '', 'What could'),
                (self.head[:12], self.base, 'current PR head'),
                (self.head[:12], self.head[:7], 'current PR head'),
                ('- Checks:', '- Checks: extra\n- Checks:', 'Checks')):
            with self.subTest(field=field):
                self.check(self.body.replace(original, replacement), field)

    def test_description_is_data(self):
        self.check(self.body.replace('Fix stale state.', 'Check $(touch unexpected) literally.'))
        self.assertFalse((self.root / 'unexpected').exists())
