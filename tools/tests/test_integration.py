"""Test integration selection and failure handling without Cargo or a display."""
from contextlib import redirect_stdout
import fcntl
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    'integration', Path(__file__).resolve().parents[1] / 'test-integration.py')
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class IntegrationTests(unittest.TestCase):
    def test_exact_selection_and_lock_handoff(self):
        def cargo(command, **kwargs):
            names = RUNNER.CASES[command[command.index('-p') + 1]]
            self.assertEqual(command[-len(names):], list(names))
            for option in ('--offline', '--locked', '--ignored', '--exact', '--lib'):
                self.assertIn(option, command)
            self.assertTrue(Path(kwargs['env']['TMPDIR']).is_dir())
            output = ''.join(f'test {name} ... ok\n' for name in names)
            return subprocess.CompletedProcess(command, 0, stdout=output)

        def webkit(command, **kwargs):
            self.assertEqual(command[1:], ['tools/test-ui.py', '--integration'])
            with (RUNNER.BUILD / 'validation.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return 2

        with tempfile.TemporaryDirectory() as root, patch.object(RUNNER, 'BUILD', Path(root)), \
                patch.object(subprocess, 'run', side_effect=cargo) as run, \
                patch.object(subprocess, 'call', side_effect=webkit), redirect_stdout(io.StringIO()):
            self.assertEqual(RUNNER.main(), 2)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(len({name for names in RUNNER.CASES.values() for name in names}), 7)

    def test_missing_duplicate_and_failed_tests_stop_before_webkit(self):
        name = next(iter(RUNNER.CASES.values()))[0]
        for count, code in ((0, 0), (2, 0), (1, 1)):
            output = subprocess.CompletedProcess([], code, stdout=f'test {name} ... ok\n' * count)
            with self.subTest(count=count, code=code), tempfile.TemporaryDirectory() as root, \
                    patch.object(RUNNER, 'BUILD', Path(root)), \
                    patch.object(subprocess, 'run', return_value=output), \
                    patch.object(subprocess, 'call') as webkit, redirect_stdout(io.StringIO()):
                with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
                    RUNNER.main()
                webkit.assert_not_called()
