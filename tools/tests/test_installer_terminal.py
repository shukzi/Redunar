"""Exercise the published installer with piped input and an isolated terminal."""

import errno
import hashlib
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
MENU = "Choose 1 or 2, or press Enter to cancel:"
CONFIRM = "Type y to confirm, or press Enter to cancel [y/N]:"
EXIT = "Press Enter to exit."


class Terminal:
    def __init__(self, path, env):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execvpe("sh", ["sh", "-c", 'cat "$1" | sh', "installer", str(path)], env)
        self.output = ""

    def read(self, timeout):
        if not select.select([self.fd], [], [], timeout)[0]:
            return True
        try:
            data = os.read(self.fd, 65536)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            return False
        self.output += data.decode(errors="replace").replace("\r\n", "\n")
        return bool(data)

    def expect(self, text, reply):
        start = len(self.output)
        deadline = time.monotonic() + 8
        while text not in self.output[start:] and time.monotonic() < deadline:
            if not self.read(deadline - time.monotonic()):
                break
        if text not in self.output[start:]:
            raise AssertionError(f"Did not see {text!r} in {self.output!r}")
        os.write(self.fd, reply.encode() + b"\n")

    def finish(self):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and self.read(deadline - time.monotonic()):
            pass
        # The PTY can close before the kernel makes the child waitable.
        while True:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.pid = None
                return os.waitstatus_to_exitcode(status)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(f"Installer did not exit: {self.output!r}")
            time.sleep(min(0.01, remaining))

    def close(self):
        if self.pid is not None:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
        os.close(self.fd)


class InstallerTerminalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        cls.private_key = directory / "private.pem"
        public_key = directory / "public.pem"
        cls.installer = directory / "installer.sh"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-out", cls.private_key],
                       check=True, capture_output=True, timeout=10)
        subprocess.run(["openssl", "pkey", "-in", cls.private_key, "-pubout", "-out", public_key],
                       check=True, capture_output=True, timeout=10)
        subprocess.run([ROOT / "tools/render-public-installer.sh", "example/redunar",
                        cls.installer, public_key], check=True, capture_output=True, timeout=10)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        os_release = self.root / "os-release"
        os_release.write_text("ID=cachyos\nID_LIKE=arch\n")
        self.home = self.root / "home"
        self.state = self.home / ".local/state/redunar"
        self.state.mkdir(parents=True)
        self.history = self.state / "session-history-v1.tsv"
        self.history.write_bytes(b"fixture history\n")
        self.prefs = self.state / "replay-preferences-v1.txt"
        self.cache = self.home / ".cache/redunar/updates"
        self.cache.mkdir(parents=True)
        (self.cache / "pending.txt").write_bytes(b"fixture update cache\n")
        self.default_replays = self.home / "Videos/Redunar Replays"
        self.default_replays.mkdir(parents=True)
        (self.default_replays / "clip.mkv").write_bytes(b"default replay")
        self.outside = self.home / "other-user-data"
        self.outside.mkdir()
        (self.outside / "keep.txt").write_bytes(b"outside app directories")
        (self.cache / "link-outside").symlink_to(self.outside, target_is_directory=True)
        self.unrelated_state = self.state / "unrelated.txt"
        self.unrelated_state.write_bytes(b"unrelated user file in custom XDG directory")
        self.installed = self.root / "installed"
        self.installed.write_text("0.1.8-1\n")
        self.log = self.root / "calls"
        self.log.touch()
        self.feed = self.root / "feed"
        self.feed.mkdir()
        self.asset = self.feed / "redunar-app-linux-x86_64.pkg.tar.zst"
        self.asset.write_bytes(b"isolated package fixture")
        payloads = (self.feed / "VERSION", self.asset)
        payloads[0].write_bytes(b"0.1.8\n")
        manifest = self.feed / "SHA256SUMS"
        manifest.write_text("".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in payloads
        ))
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.private_key,
                        "-out", self.feed / "SHA256SUMS.sig", manifest],
                       check=True, capture_output=True, timeout=10)

        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        make_command(fake_bin / "id", "printf '0\\n'")
        make_command(fake_bin / "ps", 'printf "%s\\n" "$FIXTURE_RUNNING"')
        make_command(fake_bin / "dpkg-query",
                     '[ -f "$FIXTURE_INSTALLED" ] && printf "installed %s\\n" "$(cat "$FIXTURE_INSTALLED")"')
        make_command(fake_bin / "rpm", '[ -f "$FIXTURE_INSTALLED" ] && cat "$FIXTURE_INSTALLED"')
        for manager in ("apt-get", "dnf", "zypper"):
            make_command(fake_bin / manager, 'printf "%s %s\\n" "$(basename "$0")" "$*" >>"$FIXTURE_LOG"\n'
                         'rm "$FIXTURE_INSTALLED"')
        make_command(fake_bin / "pacman", r'''
case "$1" in
  -Q)
    if [ "$2" = redunar-app ] && [ -f "$FIXTURE_INSTALLED" ]; then
      printf 'redunar-app %s\n' "$(cat "$FIXTURE_INSTALLED")"
    else
      exit 1
    fi
    ;;
  -R)
    printf 'pacman %s\n' "$*" >>"$FIXTURE_LOG"
    [ "$FIXTURE_REMOVE_FAILED" = 0 ] || exit 1
    rm "$FIXTURE_INSTALLED"
    ;;
  *) printf 'pacman %s\n' "$*" >>"$FIXTURE_LOG" ;;
esac
''')
        make_command(fake_bin / "curl", r'''
while [ "$1" != -o ]; do shift; done
destination=$2
asset=$(basename "$3")
printf 'download %s\n' "$asset" >>"$FIXTURE_LOG"
cp "$FIXTURE_FEED/$asset" "$destination"
''')
        self.env = {
            "PATH": f"{fake_bin}:{os.defpath}", "HOME": str(self.home),
            "FIXTURE_RUNNING": "", "FIXTURE_REMOVE_FAILED": "0",
            "FIXTURE_INSTALLED": str(self.installed), "FIXTURE_LOG": str(self.log),
            "FIXTURE_FEED": str(self.feed),
            "REDUNAR_OS_RELEASE_FILE": str(os_release), "REDUNAR_ARCHITECTURE": "x86_64",
            "REDUNAR_GLIBC_VERSION": "2.36", "REDUNAR_RELEASE_BASE_URL": "https://fixture.invalid",
        }

    def terminal(self):
        terminal = Terminal(self.installer, self.env)
        self.addCleanup(terminal.close)
        return terminal

    def delete_prompt(self):
        if os.getuid() == 0:
            self.skipTest("Configuration removal requires a non-root user")
        terminal = self.terminal()
        terminal.expect(MENU, "2")
        terminal.expect(MENU, "1")
        return terminal

    def test_absent_package_installs_without_a_menu(self):
        self.installed.unlink()
        terminal = self.terminal()
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertNotIn("Uninstall Redunar", terminal.output)
        self.assertIn("Redunar installed successfully.", terminal.output)
        self.assertIn("pacman -U", self.log.read_text())

    def test_current_package_waits_without_downloading_an_asset(self):
        terminal = self.terminal()
        terminal.expect(MENU, "1")
        terminal.expect(EXIT, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertIn("Redunar is up to date.", terminal.output)
        self.assertNotIn("Install Redunar", terminal.output)
        self.assertNotIn(self.asset.name, self.log.read_text())

    def test_outdated_package_uses_signed_update(self):
        self.installed.write_text("0.1.7-1\n")
        terminal = self.terminal()
        terminal.expect(MENU, "1")
        terminal.expect(EXIT, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertIn(f"download {self.asset.name}", self.log.read_text())
        self.assertIn("pacman -U", self.log.read_text())

    def test_tampered_version_cannot_trigger_update(self):
        (self.feed / "VERSION").write_bytes(b"9.9.9\n")
        terminal = self.terminal()
        terminal.expect(MENU, "1")
        self.assertEqual(terminal.finish(), 1, terminal.output)
        self.assertIn("downloaded release checksum does not match", terminal.output)
        self.assertNotIn("pacman -U", self.log.read_text())

    def test_keep_configuration_uninstalls_without_downloading(self):
        terminal = self.terminal()
        terminal.expect(MENU, "2")
        terminal.expect(MENU, "2")
        terminal.expect(EXIT, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertEqual(self.log.read_text(), "pacman -R --noconfirm redunar-app\n")
        self.assertTrue(self.history.is_file())
        self.assertTrue(self.cache.is_dir())

    def test_cancel_configuration_deletion_preserves_the_install(self):
        terminal = self.delete_prompt()
        terminal.expect(CONFIRM, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertIn(f"Replay folder to keep (default)\n  {self.default_replays}", terminal.output)
        self.assertEqual(self.log.read_text(), "")
        self.assertTrue(self.installed.is_file())

    def test_delete_configuration_preserves_default_and_nested_replays(self):
        spool = self.state / "replay-spool-v1"
        custom_parent = spool / "custom"
        custom_replays = custom_parent / "Redunar Replays"
        custom_replays.mkdir(parents=True)
        (spool / "stale-segment").write_bytes(b"fixture temporary segment")
        (custom_replays / "clip.mp4").write_bytes(b"custom replay")
        self.prefs.write_text(
            f"redunar-replay-preferences-v8\nsave-parent={os.fsencode(custom_parent).hex()}\n"
            "output-format=mkv\n"
        )
        terminal = self.delete_prompt()
        terminal.expect(CONFIRM, "y")
        terminal.expect(EXIT, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertIn(f"Replay folder to keep (custom)\n  {custom_replays}", terminal.output)
        self.assertFalse(self.installed.exists())
        self.assertFalse(self.history.exists())
        self.assertFalse(self.cache.exists())
        self.assertFalse(self.prefs.exists())
        self.assertFalse((spool / "stale-segment").exists())
        self.assertEqual(self.unrelated_state.read_bytes(), b"unrelated user file in custom XDG directory")
        self.assertEqual((self.outside / "keep.txt").read_bytes(), b"outside app directories")
        self.assertEqual((custom_replays / "clip.mp4").read_bytes(), b"custom replay")
        self.assertEqual((self.default_replays / "clip.mkv").read_bytes(), b"default replay")

    def test_legacy_replay_folder_survives_through_a_symlink(self):
        stored = self.state / "legacy-storage"
        stored.mkdir()
        (stored / "keep.mkv").write_bytes(b"legacy replay")
        (self.state / "replays-v1").symlink_to(stored, target_is_directory=True)
        terminal = self.delete_prompt()
        terminal.expect(CONFIRM, "y")
        terminal.expect(EXIT, "")
        self.assertEqual(terminal.finish(), 0, terminal.output)
        self.assertEqual((self.state / "replays-v1/keep.mkv").read_bytes(), b"legacy replay")
        self.assertFalse(self.history.exists())

    def test_failed_package_removal_leaves_configuration(self):
        self.env["FIXTURE_REMOVE_FAILED"] = "1"
        terminal = self.delete_prompt()
        terminal.expect(CONFIRM, "y")
        self.assertEqual(terminal.finish(), 1, terminal.output)
        self.assertIn("Package removal failed. Configuration was kept.", terminal.output)
        self.assertTrue(self.history.is_file())

    def test_unknown_preferences_stop_before_package_removal(self):
        self.prefs.write_bytes(b"unrecognized format")
        terminal = self.delete_prompt()
        self.assertEqual(terminal.finish(), 1, terminal.output)
        self.assertIn("Could not verify what to keep", terminal.output)
        self.assertEqual(self.log.read_text(), "")
        self.assertTrue(self.installed.is_file())

    def test_uninstall_refuses_to_interrupt_running_redunar(self):
        self.env["FIXTURE_RUNNING"] = "redunar-tauri"
        terminal = self.terminal()
        terminal.expect(MENU, "2")
        terminal.expect(MENU, "2")
        self.assertEqual(terminal.finish(), 1, terminal.output)
        self.assertIn("Quit Redunar", terminal.output)
        self.assertEqual(self.log.read_text(), "")

    def test_explicit_noninteractive_uninstall_keeps_configuration(self):
        child = subprocess.run(
            ["sh", "-s", "--", "--uninstall"], input=self.installer.read_bytes(),
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True, timeout=10,
        )
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertNotIn(EXIT.encode(), child.stdout)
        self.assertEqual(self.log.read_text(), "pacman -R --noconfirm redunar-app\n")
        self.assertTrue(self.history.is_file())

    def test_other_distributions_remove_only_the_named_package(self):
        expected = {
            "debian": "apt-get remove -y redunar-app\n",
            "fedora": "dnf --setopt=clean_requirements_on_remove=False remove -y redunar-app\n",
            "opensuse-tumbleweed": "zypper --non-interactive remove redunar-app\n",
        }
        for distribution, command in expected.items():
            with self.subTest(distribution=distribution):
                Path(self.env["REDUNAR_OS_RELEASE_FILE"]).write_text(f"ID={distribution}\n")
                self.installed.write_text("0.1.8-1\n")
                self.log.write_text("")
                terminal = self.terminal()
                terminal.expect(MENU, "2")
                terminal.expect(MENU, "2")
                terminal.expect(EXIT, "")
                self.assertEqual(terminal.finish(), 0, terminal.output)
                self.assertEqual(self.log.read_text(), command)
                self.assertTrue(self.history.is_file())


def make_command(path, body):
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
