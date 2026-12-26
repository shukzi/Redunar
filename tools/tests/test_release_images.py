"""Exercise image setup and package preflight without a container engine."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ReleaseImageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        tools = self.root / 'tools'
        (tools / 'lib').mkdir(parents=True)
        for script in ('bootstrap-release-images.sh', 'build-tauri-arch-package.sh',
                       'build-install-assets.sh', 'check-tauri-release.sh', 'validate.sh',
                       'lib/release-images.sh', 'lib/release-paths.sh', 'lib/release-checks.sh'):
            shutil.copy2(ROOT / 'tools' / script, tools / script)
        shutil.copytree(ROOT / 'packaging/arch', self.root / 'packaging/arch')
        shutil.copy2(ROOT / 'packaging/redunar-app.spec', self.root / 'packaging')
        self.log = self.root / 'calls'
        self.env = dict(os.environ, PATH=f'{self.root}:{os.environ["PATH"]}', LOG=str(self.log))
        self.env.pop('REDUNAR_RELEASE_ROOT', None)
        self.executable('podman', '''#!/usr/bin/env python3
import json, os, sys
with open(os.environ['LOG'], 'a') as log:
    print(json.dumps(sys.argv[1:]), file=log)
sys.exit(int(os.environ.get('STATUS_' + sys.argv[1], '0')))
''')
        self.executable('tools/stage-tauri-package.sh', '#!/bin/sh\nmkdir -p "$1/usr"\n')
        self.executable('git', '#!/bin/sh\nexit 0\n')
        (tools / 'source-snapshot.py').write_text('')

    def executable(self, name, content):
        path = self.root / name
        path.write_text(content)
        path.chmod(0o755)

    def invoke(self, script, *args, **env):
        self.log.write_text('')
        result = subprocess.run([self.root / 'tools' / script, *args],
                                env=dict(self.env, **env), cwd=self.root,
                                capture_output=True, text=True, timeout=10)
        return result, [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_explicit_bootstrap_and_cached_packaging_use_same_pin(self):
        result, calls = self.invoke('bootstrap-release-images.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        build, pull, check = calls
        self.assertEqual(build[0], 'build')
        self.assertIn('--network=host', build)
        self.assertEqual(pull[0], 'pull')
        self.assertRegex(pull[1], r'^docker\.io/library/archlinux@sha256:[a-f0-9]{64}$')
        self.assertEqual(check, ['image', 'exists', pull[1]])
        # Simulate eviction between the cache check and container startup.
        result, calls = self.invoke('build-tauri-arch-package.sh', STATUS_run='73')
        self.assertEqual(result.returncode, 73, result.stderr)
        cached, run = calls
        self.assertEqual(cached, check)
        self.assertEqual(run[0], 'run')
        for argument in ('--pull=never', '--network=none', pull[1]):
            self.assertIn(argument, run)

    def test_missing_image_stops_before_build_or_output_changes(self):
        previous = self.root / 'target/install-assets/VERSION'
        previous.parent.mkdir(parents=True)
        previous.write_text('previous')
        for command in [('build-tauri-arch-package.sh',), ('build-install-assets.sh',),
                        ('check-tauri-release.sh',), ('validate.sh', 'release')]:
            with self.subTest(command=command):
                result, calls = self.invoke(*command, STATUS_image='1')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('tools/bootstrap-release-images.sh', result.stdout + result.stderr)
                self.assertEqual([call[:2] for call in calls], [['image', 'exists']])
                self.assertEqual(previous.read_text(), 'previous')

    def test_failed_compatibility_build_preserves_installer_assets(self):
        output = self.root / 'target/install-assets'
        output.mkdir(parents=True)
        for name in ('VERSION', 'SHA256SUMS', 'redunar-app-linux-x86_64.rpm'):
            (output / name).write_text('previous')
        self.executable('tools/build-linux-release.sh', '#!/bin/sh\nexit 125\n')
        result, calls = self.invoke('build-install-assets.sh', output, self.root / 'key')
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertEqual([call[:2] for call in calls], [['image', 'exists']])
        for name in ('VERSION', 'SHA256SUMS', 'redunar-app-linux-x86_64.rpm'):
            self.assertEqual((output / name).read_text(), 'previous')

    def test_storage_and_bootstrap_failures_propagate(self):
        result, calls = self.invoke('build-tauri-arch-package.sh', STATUS_image='125')
        self.assertEqual(result.returncode, 125)
        self.assertNotIn('bootstrap-release-images', result.stderr)
        self.assertEqual(len(calls), 1)
        for operation, count in [('build', 1), ('pull', 2), ('image', 3)]:
            with self.subTest(operation=operation):
                result, calls = self.invoke('bootstrap-release-images.sh',
                                            **{'STATUS_' + operation: '125'})
                self.assertEqual(result.returncode, 125)
                self.assertEqual(len(calls), count)

    def test_workflow_prepares_images_before_qualification(self):
        workflow = (ROOT / '.github/workflows/release.yml').read_text()
        self.assertLess(workflow.index('run: tools/bootstrap-release-images.sh'),
                        workflow.index('tools/prepare-release.sh'))
