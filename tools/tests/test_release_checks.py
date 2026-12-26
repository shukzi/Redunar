"""Exercise release exclusions without building packages or running an installer."""
from pathlib import Path
import subprocess
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]


class ReleaseCheckTests(unittest.TestCase):
    def run_check(self, *args, expected=0):
        result = subprocess.run(
            ['bash', '-euo', 'pipefail', '-c',
             'source tools/lib/release-checks.sh; "$@"; echo continued',
             'release-check', *args],
            cwd=TOOLS.parent, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stdout, '' if expected else 'continued\n')
        if expected:
            self.assertIn('Release check failed' if expected == 1
                          else 'Release check incomplete', result.stderr)

    def test_opensuse_package_requirements(self):
        requirements = ('gtk3\nlibwebkit2gtk-4_1-0\nlibdrm2\n/usr/bin/parec\n/usr/bin/pactl\n'
                        'libopus0\ngstreamer-plugins-libav\nudev\n'
                        '/usr/lib64/gstreamer-1.0/libgstautodetect.so\n'
                        '/usr/lib64/gstreamer-1.0/libgstpulseaudio.so')
        self.run_check('check_opensuse_requirements', requirements)
        self.run_check('check_opensuse_requirements', requirements.replace('udev', ''), expected=1)
        self.run_check('check_opensuse_requirements', requirements + '\nlibavcodec-freeworld', expected=1)

    def test_helper_message_in_native_or_ui_source(self):
        with tempfile.TemporaryDirectory() as directory:
            native = Path(directory) / 'src'
            native.mkdir()
            host = native / 'helper.rs'
            ui = Path(directory) / 'app.js'
            host.write_text('Ready')
            ui.write_text('Ready')
            self.run_check('check_helper_wording', native, ui)
            for path in (host, ui):
                with self.subTest(path=path.name):
                    path.write_text('restricted helper was not authorized')
                    self.run_check('check_helper_wording', native, ui, expected=1)
                    path.write_text('Ready')
            self.run_check('check_helper_wording', native, ui.with_suffix('.missing'),
                           expected=2)

    def test_installer_placeholders_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / 'install.sh'
            self.run_check('check_installer_placeholders', installer, expected=2)
            installer.write_text('echo ready')
            self.run_check('check_installer_placeholders', installer)
            for field in ('GITHUB_REPOSITORY', 'RELEASE_PUBLIC_KEY_PEM', 'CONFIGURATION_HELPER'):
                with self.subTest(field=field):
                    installer.write_text(f'value=@REDUNAR_{field}@')
                    self.run_check('check_installer_placeholders', installer, expected=1)

    def test_rpm_exclusions(self):
        clean = ['/usr/bin/ffmpeg\nlibavcodec-freeworld(x86-64)', '',
                 'postinstall scriptlet\n/usr/bin/udevadm control --reload-rules']
        self.run_check('check_rpm_exclusions', *clean)
        for index, values in enumerate((
                ('ffmpeg', 'ffmpeg-free >= 6', 'ffmpeg-libs'),
                ('FFmpeg', 'libavcodec-freeworld'),
                ('pkexec', 'polkit', 'Steam', '/usr/bin/sudo'))):
            for value in values:
                with self.subTest(value=value):
                    inputs = clean.copy()
                    inputs[index] += '\n' + value
                    self.run_check('check_rpm_exclusions', *inputs, expected=1)

    def test_search_error_is_not_a_clean_result(self):
        self.run_check('require_absent', 'Invalid pattern', '-E', '[', '/dev/null',
                       expected=2)
