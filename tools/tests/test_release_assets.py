"""Check the real release scripts with local files and a disposable key."""
import hashlib
import os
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
            env={**os.environ, 'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'remote.origin.url',
                 'GIT_CONFIG_VALUE_0': str(self.root), 'GIT_ALLOW_PROTOCOL': 'file'})
        self.assertEqual(result.returncode == 0, valid, result.stderr)
        return result.stdout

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
        env = {**os.environ, 'QUALIFIED_DIGEST': self.digest}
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
                cwd=self.root, text=True).strip()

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
