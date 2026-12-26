"""Test suite discovery, build identity, prerequisites and bounded child cleanup."""
from contextlib import nullcontext, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('ui_runner', ROOT/'tools/test-ui.py')
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class UiRunnerTests(unittest.TestCase):
    def test_every_webview_suite_has_exactly_one_group(self):
        listed = [name+'-webview.py' for names in RUNNER.GROUPS.values() for name in names]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), {path.name for path in RUNNER.TESTS.glob('*-webview.py')})

    def test_integration_requires_recorded_checks(self):
        self.assertEqual(set(RUNNER.INTEGRATION), {
            'game-profile', 'replay-inventory', 'startup-inventory', 'player-updates'})
        playback = ['Real decoded playback advances with accessible position updates']
        cases = [(checks, []) for checks in (None, [], 'oops', [None], ['  '], ['playback', 3], ['unrelated'], playback)]
        for checks, failures in cases + [(playback, False), (playback, ['cleanup error'])]:
            with self.subTest(checks=checks, failures=failures), tempfile.TemporaryDirectory() as root, \
                    patch.object(RUNNER, 'ROOT', Path(root)), \
                    patch.object(RUNNER, 'private_display', return_value=nullcontext({})), \
                    patch.object(RUNNER, 'run_child') as child:
                directory = Path(root) / 'player-updates'

                def record(*args):
                    if checks is not None:
                        (directory / 'fixture-result.json').write_text(
                            json.dumps({'status': 'passed', 'checks': checks,
                                        'cleanup_failures': failures, 'unexpected_commands': []}))
                    return {'status': 'passed'}

                child.side_effect = record
                result = RUNNER.run_suite('player-updates', 'media', directory, 1)
                self.assertEqual(result['status'], 'passed' if checks == playback and failures == [] else 'failed')

    def test_extended_suites_need_evidence_and_preserve_process_failures(self):
        for name in ('layout', 'replay', 'game-profile'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root, \
                    patch.object(RUNNER, 'ROOT', Path(root)), \
                    patch.object(RUNNER, 'private_display', return_value=nullcontext({})), \
                    patch.object(RUNNER, 'run_child') as child:
                directory = Path(root) / name
                child.return_value = {'status': 'passed'}
                self.assertEqual(RUNNER.run_suite(name, 'generic', directory, 1)['status'], 'failed')
                for i, contents in enumerate(('{', '{"status":"failed","checks":[]}')):
                    target = directory / str(i)

                    def record(*args):
                        (target / 'fixture-result.json').write_text(contents)
                        return {'status': 'failed', 'reason': 'Suite deadline exceeded'}

                    child.side_effect = record
                    self.assertEqual(RUNNER.run_suite(name, 'generic', target, 1)['reason'],
                                     'Suite deadline exceeded')

    def test_missing_cairo_blocks_screenshots(self):
        with tempfile.TemporaryDirectory() as root, patch.object(RUNNER, 'ROOT', Path(root)), \
                patch.object(sys, 'argv', ['test-ui.py', '--group', 'generic', '--group', 'pointer', '--group', 'media', '--preflight']), \
                patch.object(RUNNER, 'source_snapshot', return_value={}), \
                patch.object(RUNNER, 'build_problem', return_value=None), \
                patch.object(RUNNER, 'prerequisites', return_value=[]), \
                patch.object(subprocess, 'run', return_value=SimpleNamespace(returncode=1)), \
                redirect_stdout(io.StringIO()) as output:
            self.assertEqual(RUNNER.main(), 2)
            required = json.loads(output.getvalue())['prerequisites']
            self.assertIn('Cairo', required['game-profile'][0])
            for name in ('ui-polish', 'overview-wheel', 'regular-usage', 'replay', 'layout', 'trash-bin'):
                self.assertIn('Cairo', required[name][0])
            self.assertNotIn('player-updates', required)
            self.assertNotIn('clip-scrolling', required)
            self.assertFalse(required['media'])

    def test_build_identity_rejects_changed_source_and_tampered_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            assets = root/'output/tauri-redunar/ui/dist'
            assets.mkdir(parents=True)
            (assets/'index.html').write_text('built fixture')
            report = root/'.redunar-build/ui-build.json'
            report.parent.mkdir()
            snapshot = {'source_sha256': 'source'}
            with patch.object(RUNNER, 'ROOT', root):
                self.assertIn('missing', RUNNER.build_problem(snapshot))
                report.write_text(json.dumps({'source_sha256': 'source', 'assets': RUNNER.asset_hashes(assets)}))
                self.assertIsNone(RUNNER.build_problem(snapshot))
                self.assertIn('Source differs', RUNNER.build_problem({'source_sha256': 'changed'}))
                (assets/'index.html').write_text('stale replacement')
                self.assertIn('Served assets differ', RUNNER.build_problem(snapshot))

    def test_private_x11_requires_a_live_server_and_complete_display_number(self):
        for reply, status in [(b'', None), (b'bad\n', None), (b'3', None), (b'3\n', 1), (b'42\n', None)]:
            with self.subTest(reply=reply, status=status), patch.object(subprocess, 'Popen') as launch, \
                    patch.dict(RUNNER.start_owned.__globals__, stop_process=Mock()) as owned:
                def start(args, **kwargs):
                    self.assertIn('-noreset', args)
                    RUNNER.os.write(kwargs['pass_fds'][0], reply)
                    return SimpleNamespace(poll=lambda: status)

                launch.side_effect = start
                if reply == b'42\n':
                    with RUNNER.private_display('pointer', None) as env:
                        self.assertEqual(env['DISPLAY'], ':42')
                else:
                    with self.assertRaises(RuntimeError), RUNNER.private_display('pointer', None):
                        self.fail('Invalid private display reached a suite')
                owned['stop_process'].assert_called_once()

    def test_broadway_exit_after_socket_creation_blocks_the_suite(self):
        def start(command, **kwargs):
            Path(kwargs['env']['XDG_RUNTIME_DIR'], 'http.sock').touch()
            return SimpleNamespace(poll=lambda: 1)

        with patch.object(subprocess, 'Popen', side_effect=start), patch.dict(RUNNER.start_owned.__globals__, stop_process=Mock()) as owned:
            with self.assertRaisesRegex(RuntimeError, 'Broadway display exited'), \
                    RUNNER.private_display('generic', None):
                self.fail('Suite started after the display exited')
            owned['stop_process'].assert_called_once()

    def test_split_display_number_uses_one_deadline(self):
        with patch.object(RUNNER.select, 'select', return_value=([1], [], [])) as ready, \
                patch.object(RUNNER.os, 'read', side_effect=[b'87', b'\n']), \
                patch.object(time, 'monotonic', side_effect=[10, 11, 13]):
            self.assertEqual(RUNNER.read_display_number(1), '87')
            self.assertEqual([call.args[-1] for call in ready.call_args_list], [4, 2])

    def test_prerequisite_probe_cannot_initialize_the_desktop(self):
        desktop = dict(DISPLAY=':48', WAYLAND_DISPLAY='wayland-7', WAYLAND_SOCKET='4',
                       BROADWAY_DISPLAY=':8', XAUTHORITY='/unused')
        with patch.dict(os.environ, desktop, XDG_RUNTIME_DIR='/host', DBUS_SESSION_BUS_ADDRESS='unix:path=/host/bus'), \
                patch.object(subprocess, 'run') as probe:
            probe.return_value.returncode = 0
            RUNNER.prerequisites('pointer')
            self.assertFalse(desktop.keys() & probe.call_args.kwargs['env'].keys())
            env = probe.call_args.kwargs['env']
            self.assertEqual(env['GDK_BACKEND'], 'x11')
            self.assertNotEqual(env['XDG_RUNTIME_DIR'], '/host')
            self.assertEqual(env['DBUS_SESSION_BUS_ADDRESS'], 'unix:path='+env['XDG_RUNTIME_DIR']+'/no-bus')

    def test_gtk_probe_supports_both_generations_of_pygobject(self):
        with tempfile.TemporaryDirectory() as root:
            gi = Path(root) / 'gi'
            gi.mkdir()
            (gi / '__init__.py').write_text('''import os
disabled = False
if os.environ['MODERN'] == '1':
    def disable_legacy_autoinit():
        global disabled
        disabled = True
def require_version(name, version):
    assert (name, version) in [('Gtk', '3.0'), ('WebKit2', '4.1')]
''')
            (gi / 'repository.py').write_text('''from gi import disabled, os
assert disabled == (os.environ['MODERN'] == '1')
assert os.environ['GDK_BACKEND'] == 'x11' and 'DISPLAY' not in os.environ
Gtk = WebKit2 = object()
''')
            with patch.object(RUNNER.shutil, 'which', return_value='/fixture'):
                for modern in ('0', '1'):
                    with patch.dict(os.environ, PYTHONPATH=root, MODERN=modern, DISPLAY=':98'):
                        self.assertEqual(RUNNER.prerequisites('generic'), [])
                (gi / 'repository.py').write_text('raise ImportError("WebKit unavailable")')
                with patch.dict(os.environ, PYTHONPATH=root, MODERN='0'):
                    self.assertEqual(RUNNER.prerequisites('generic'), ['Cannot import Python GI, GTK3 or WebKitGTK 4.1.'])

    def test_missing_pointer_display_is_blocked_without_using_the_host_display(self):
        with patch.object(RUNNER.shutil, 'which', return_value=None), \
                patch.object(RUNNER.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            self.assertIn('Xvfb is unavailable', RUNNER.prerequisites('pointer'))

    def test_termination_during_launch_reaps_the_new_session(self):
        launch = subprocess.Popen
        children = []

        def interrupt(*args, **kwargs):
            children.append(launch(*args, **kwargs))
            RUNNER.signal.raise_signal(RUNNER.signal.SIGTERM)
            return children[0]

        with patch.object(subprocess, 'Popen', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            RUNNER.run_child([sys.executable, '-c', 'import time; time.sleep(10)'], {}, None, 15)
        self.assertIsNotNone(children[0].poll())

    def test_termination_reaps_the_active_suite(self):
        script = """
import os, runpy, sys
runner = runpy.run_path('tools/test-ui.py')
command = [sys.executable, '-c', 'import os,time;print(os.getpid(),flush=True);time.sleep(10)']
runner['cli'].__globals__['main'] = lambda: runner['run_child'](command, os.environ, None, 15)
sys.exit(runner['cli']())
"""
        with subprocess.Popen([sys.executable, '-c', script], cwd=ROOT, stdout=subprocess.PIPE,
                              text=True) as runner:
            try:
                import select
                self.assertTrue(select.select([runner.stdout], [], [], 5)[0])
                child = int(runner.stdout.readline())
                runner.terminate()
                self.assertEqual(runner.wait(timeout=6), 130)
                with self.assertRaises(ProcessLookupError):
                    os.kill(child, 0)
            finally:
                runner.kill()

    def test_signal_and_numeric_exit_are_distinct(self):
        for command, code, message in [('import os; os.kill(os.getpid(), 15)', -15, 'signal 15'),
                                       ('raise SystemExit(143)', 143, 'status 143')]:
            with self.subTest(code=code):
                result = RUNNER.run_child([sys.executable, '-c', command], {}, None, 5)
                self.assertEqual(result['exit_code'], code)
                self.assertIn(message, result['reason'])

    def test_second_interruption_cannot_skip_cleanup(self):
        script = """
import os, runpy, sys
runner = runpy.run_path('tools/test-ui.py')
command = [sys.executable, '-c', 'import os,signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);print(os.getpid(),flush=True);time.sleep(12)']
runner['cli'].__globals__['main'] = lambda: runner['run_child'](command, os.environ, None, 15)
sys.exit(runner['cli']())
"""
        with subprocess.Popen([sys.executable, '-c', script], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as runner:
            try:
                import select
                self.assertTrue(select.select([runner.stdout], [], [], 5)[0])
                child = int(runner.stdout.readline())
                runner.send_signal(RUNNER.signal.SIGINT)
                time.sleep(.15)
                runner.terminate()
                self.assertEqual(runner.wait(timeout=7), 130)
                with self.assertRaises(ProcessLookupError):
                    os.kill(child, 0)
            finally:
                runner.kill()

    def test_timed_out_child_is_stopped(self):
        with tempfile.TemporaryFile(mode='w+') as log:
            started = time.monotonic()
            result = RUNNER.run_child([sys.executable, '-c', 'import time; time.sleep(30)'], {}, log, .05)
            self.assertEqual(result['status'], 'failed')
            self.assertIn('deadline', result['reason'])
            self.assertLess(time.monotonic()-started, 3)

    def test_interruption_survives_failed_final_git_check(self):
        before = {'commit': 'revision', 'source_sha256': 'source'}
        failure = subprocess.CalledProcessError(-15, ['git'])
        with tempfile.TemporaryDirectory() as root, patch.object(RUNNER, 'ROOT', Path(root)), \
                patch.object(sys, 'argv', ['test-ui.py', '--suite', 'clip-scrolling']), \
                patch.object(RUNNER, 'source_snapshot', side_effect=[before, failure]), \
                patch.object(RUNNER, 'build_problem', return_value=None), \
                patch.object(RUNNER, 'prerequisites', return_value=[]), \
                patch.object(RUNNER, 'run_suite', side_effect=KeyboardInterrupt('SIGTERM')), \
                redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(KeyboardInterrupt, 'SIGTERM'):
                RUNNER.main()
            report = json.loads(next(Path(root).rglob('results.json')).read_text())
            self.assertIsNone(report['source_unchanged'])
            self.assertTrue(report['assets_unchanged'])
            self.assertEqual(report['verification_errors'], {'source_unchanged': 'CalledProcessError'})
            self.assertIn('SIGTERM', report['suites']['clip-scrolling']['reason'])
            self.assertEqual(report['suites']['layout']['status'], 'not_run')

    def test_unverified_assets_fail_an_otherwise_successful_run(self):
        before = {'commit': 'revision', 'source_sha256': 'source'}
        with tempfile.TemporaryDirectory() as root, patch.object(RUNNER, 'ROOT', Path(root)), \
                patch.object(sys, 'argv', ['test-ui.py', '--suite', 'clip-scrolling']), \
                patch.object(RUNNER, 'source_snapshot', return_value=before), \
                patch.object(RUNNER, 'asset_hashes', side_effect=[{}, PermissionError()]), \
                patch.object(RUNNER, 'build_problem', return_value=None), \
                patch.object(RUNNER, 'prerequisites', return_value=[]), \
                patch.object(RUNNER, 'run_suite', return_value={'status': 'passed'}), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(RUNNER.main(), 1)
            report = json.loads(next(Path(root).rglob('results.json')).read_text())
            self.assertTrue(report['source_unchanged'])
            self.assertIsNone(report['assets_unchanged'])

    def test_blocked_preflight_never_starts_a_suite(self):
        args = SimpleNamespace(list=False, integration=False, group=['media'], suite=[], preflight=True, timeout=1)
        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(RUNNER, 'ROOT', Path(temporary)), \
                patch.object(RUNNER, 'arguments', return_value=args), \
                patch.object(RUNNER, 'source_snapshot', return_value={'source_sha256': 'source'}), \
                patch.object(RUNNER, 'build_problem', return_value='Build missing'), \
                patch.object(RUNNER, 'prerequisites', return_value=[]), \
                patch.object(RUNNER, 'run_suite') as run, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(RUNNER.main(), 2)
            self.assertEqual(json.loads(output.getvalue())['build_problem'], 'Build missing')
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
