"""Check the real release scripts with local files and a disposable key."""
import hashlib
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / 'tools/lib/release-assets.sh'
PACKAGES = ['redunar-app-linux-' + suffix for suffix in (
    'amd64.deb', 'opensuse-x86_64.rpm', 'x86_64.pkg.tar.zst',
    'x86_64.rpm', 'x86_64.tar.gz')]


class ReleaseAssets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        # Git hooks can export a different working tree and index to child processes.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        for name in PACKAGES:
            (self.root / name).write_text(name)
        (self.root / 'VERSION').write_text('1.2.3\n')
        self.check('write_package_checksums', '.')
        self.manifest = self.root / 'SHA256SUMS'
        self.manifest.write_bytes(self.check('release_manifest', '.'))
        self.digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def check(self, *args, valid=True):
        result = subprocess.run(
            ['bash', '-euo', 'pipefail', '-c', 'source "$0"; "$@"', LIB, *args],
            cwd=self.root, capture_output=True, timeout=10,
            env={**self.env, 'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'remote.origin.url',
                 'GIT_CONFIG_VALUE_0': str(self.root), 'GIT_ALLOW_PROTOCOL': 'file'})
        self.assertEqual(result.returncode == 0, valid, result.stderr)
        return result.stdout

    def test_retention_copies_only_qualified_unsigned_bytes(self):
        for name in ('SHA256SUMS.sig', 'install.sh', 'release-private.pem'):
            (self.root / name).write_text('test fixture')
        output = self.root / 'candidate'
        self.check('retain_qualified_assets', '.', output, self.digest)
        expected = set(PACKAGES + [name + '.sha256' for name in PACKAGES] + ['SHA256SUMS', 'VERSION'])
        self.assertEqual({p.name for p in output.iterdir()}, expected)
        for name in expected:
            self.assertEqual((output / name).read_bytes(), (self.root / name).read_bytes())
        self.assertEqual((self.root / 'candidate.sha256').read_text().strip(), self.digest)
        self.check('retain_qualified_assets', '.', output, self.digest, valid=False)

    def test_retention_rejects_replaced_package_even_with_new_manifest(self):
        (self.root / PACKAGES[1]).write_text('changed metadata')
        self.check('write_package_checksums', '.')
        self.manifest.write_bytes(self.check('release_manifest', '.'))
        self.check('retain_qualified_assets', '.', 'candidate', self.digest, valid=False)
        self.assertFalse((self.root / 'candidate').exists())

    def test_preparation_consumes_the_gate_output_without_rebuilding(self):
        # The fixture has no package builders. Only validation can supply files.
        tools = self.root / 'tools'
        (tools / 'lib').mkdir(parents=True)
        shutil.copy2(LIB, tools / 'lib')
        shutil.copy2(ROOT / 'tools/prepare-release.sh', tools)
        shutil.copy2(ROOT / 'tools/source-snapshot.py', tools)
        (self.root / '.gitignore').write_text('.redunar-build/\n')
        check = tools / 'check-release-inputs.sh'
        check.write_text('#!/bin/sh\nexit 0\n')
        check.chmod(0o755)
        validate = tools / 'validate.sh'
        validate.write_text("""#!/usr/bin/env bash
set -euo pipefail
test "$1" = release
source tools/lib/release-assets.sh
digest=$(sha256sum SHA256SUMS)
retain_qualified_assets . "$2" "${digest%% *}"
test "$REDUNAR_REPORT_DIGEST" = 1
echo "${digest%% *}" >&3
if [[ $CHANGE_AFTER_CHECK == source ]]; then
  cp tools/validate.sh .redunar-build/original
  echo '# temporary edit' >>tools/validate.sh
fi
python3 tools/source-snapshot.py --manifest-only "$PWD" "$2/source-manifest.json"
if [[ $CHANGE_AFTER_CHECK == source ]]; then
  cp .redunar-build/original tools/validate.sh
fi
if [[ $CHANGE_AFTER_CHECK == yes ]]; then
  echo replaced >"$2/${release_packages[0]}"
  write_package_checksums "$2"
  release_manifest "$2" >"$2/SHA256SUMS"
  sha256sum "$2/SHA256SUMS" | cut -d' ' -f1 >"$2.sha256"
fi
""")
        validate.chmod(0o755)
        for args in (['init', '-q'], ['add', '.'], ['commit', '-qm', 'Fixture'], ['tag', 'v1.2.3']):
            subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                            '-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false', *args],
                           cwd=self.root, env=self.env, check=True)
        def prepare(change):
            return subprocess.run([tools / 'prepare-release.sh', 'v1.2.3', '--print-digest'], cwd=self.root,
                                  env={**self.env, 'CHANGE_AFTER_CHECK': change},
                                  capture_output=True, text=True, timeout=10)

        frozen = self.root / '.redunar-build/frozen'
        frozen.parent.mkdir(exist_ok=True)
        manifest = frozen.parent/'inputs.json'
        subprocess.run(['python3', tools/'source-snapshot.py', '--manifest-only', self.root, manifest],
                       check=True, env=self.env)
        self.check('freeze_package_source', self.root, frozen, manifest)
        check.write_text('changed during packaging')
        self.assertEqual((frozen/'tools/check-release-inputs.sh').read_text(), '#!/bin/sh\nexit 0\n')
        self.check('freeze_package_source', self.root, frozen.parent/'changed', manifest, valid=False)
        shutil.copy2(frozen/'tools/check-release-inputs.sh', check)

        result = prepare('yes')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('INCOMPLETE', result.stderr)
        candidates = self.root / '.redunar-build/candidates'
        self.assertFalse(list(candidates.glob('*/RELEASE_TAG')))
        candidates.rename(self.root / '.redunar-build/failed')
        result = prepare('source')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('compatibility build source differs', result.stderr)
        self.assertFalse(list(candidates.glob('*/RELEASE_TAG')))
        candidates.rename(self.root / '.redunar-build/source-mismatch')
        result = prepare('no')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), self.digest)
        retained, = candidates.glob('*/RELEASE_TAG')
        self.check('check_qualified_assets', retained.parent, self.digest)
        self.assertNotEqual(prepare('no').returncode, 0)

    def test_exact_manifest_and_signing(self):
        expected = ''.join(
            f'{hashlib.sha256((self.root / name).read_bytes()).hexdigest()}  {name}\n'
            for name in PACKAGES + ['VERSION'])
        self.assertEqual(self.manifest.read_text(), expected)
        key = self.root / 'key.pem'
        public = self.root / 'public.pem'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt',
                        'rsa_keygen_bits:2048', '-out', key], check=True, capture_output=True)
        subprocess.run(['openssl', 'pkey', '-in', key, '-pubout', '-out', public], check=True)
        sign = [ROOT / 'tools/sign-release-assets.sh', self.root, key, public]
        env = {**self.env, 'QUALIFIED_DIGEST': self.digest}
        for invalid in ('', '0' * 64):
            result = subprocess.run(sign, env={**env, 'QUALIFIED_DIGEST': invalid},
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.root / 'SHA256SUMS.sig').exists())
        subprocess.run(sign, env=env, check=True, capture_output=True)
        self.check('check_qualified_assets', '.', self.digest)

    def test_missing_pair_or_extra_package(self):
        for name in ('redunar-app-linux-extra.rpm', 'other.rpm', '.extra.deb', 'extra.sha256'):
            with self.subTest(name=name):
                extra = self.root / name
                extra.write_text('extra')
                self.check('release_manifest', '.', valid=False)
                extra.unlink()
        (self.root / PACKAGES[0]).unlink()
        (self.root / (PACKAGES[0] + '.sha256')).unlink()
        self.check('release_manifest', '.', valid=False)

    def test_changed_files_and_replaced_manifest(self):
        package = self.root / PACKAGES[0]
        checksum = self.root / (PACKAGES[0] + '.sha256')
        checksum.write_bytes((self.root / (PACKAGES[1] + '.sha256')).read_bytes())
        self.check('release_manifest', '.', valid=False)
        self.check('write_package_checksums', '.')
        package.write_text('changed')
        self.check('release_manifest', '.', valid=False)
        self.check('write_package_checksums', '.')
        self.check('check_qualified_assets', '.', self.digest, valid=False)
        self.manifest.write_bytes(self.check('release_manifest', '.'))
        self.check('check_qualified_assets', '.', self.digest, valid=False)

    def test_wrong_version_or_link(self):
        version = self.root / 'VERSION'
        version.write_text('1.2.4\n')
        self.check('check_qualified_assets', '.', self.digest, valid=False)
        version.unlink()
        version.symlink_to(PACKAGES[0])
        self.check('release_manifest', '.', valid=False)

    def test_current_moved_and_missing_tags(self):
        def git(*args):
            return subprocess.check_output(
                ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                 '-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false', *args],
                cwd=self.root, env=self.env, text=True).strip()

        git('init', '-q')
        git('commit', '-qm', 'First', '--allow-empty')
        commit = git('rev-parse', 'HEAD')
        self.check('check_release_tag', 'v1.2.3', commit, valid=False)
        git('tag', 'v1.2.3')
        git('tag', '-a', 'v1.2.4', '-m', 'Annotated')
        for tag in ('v1.2.3', 'v1.2.4'):
            self.check('check_release_tag', tag, commit)
        git('commit', '-qm', 'Second', '--allow-empty')
        git('tag', '-f', 'v1.2.3')
        self.check('check_release_tag', 'v1.2.3', commit, valid=False)
