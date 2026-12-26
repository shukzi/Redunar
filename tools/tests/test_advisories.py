"""Exercise the advisory gate without network access or installed scanners."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    'advisories', Path(__file__).resolve().parents[1] / 'check-advisories.py')
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def clean_report():
    lock = json.loads((GATE.FRONTEND / 'package-lock.json').read_text())
    total = len(lock['packages']) - 1
    return {
        'auditReportVersion': 2,
        'vulnerabilities': {},
        'metadata': {
            'dependencies': {'prod': 2, 'dev': total - 1, 'optional': 1,
                             'peer': 0, 'peerOptional': 0, 'total': total},
            'vulnerabilities': dict.fromkeys(
                ('info', 'low', 'moderate', 'high', 'critical', 'total'), 0),
        },
    }


class AdvisoryTests(unittest.TestCase):
    def run_gate(self, *, offline='false', rust_error=None, npm_code=0, report=None):
        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs['cwd']))
            if command[0] == 'cargo':
                if rust_error and rust_error[0] in command:
                    raise rust_error[1]
                return subprocess.CompletedProcess(command, 0)
            output = json.dumps(clean_report()) if report is None else report
            return subprocess.CompletedProcess(command, npm_code, stdout=output)

        with patch.object(subprocess, 'check_output', return_value=offline), \
                patch.object(subprocess, 'run', side_effect=run), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = GATE.main()
        return status, calls

    def test_both_locked_workspaces_and_frontend_tooling(self):
        status, calls = self.run_gate()
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 3)
        for (command, cwd), manifest in zip(calls, ['Cargo.toml', 'output/tauri-redunar/src-tauri/Cargo.toml']):
            self.assertEqual(cwd, GATE.ROOT)
            self.assertEqual(command[:2], ['cargo', 'deny'])
            self.assertEqual(command[command.index('--manifest-path') + 1], manifest)
            self.assertIn('--locked', command)
            self.assertEqual(command[-2:], ['check', 'advisories'])
        command, cwd = calls[-1]
        self.assertEqual(cwd, GATE.FRONTEND)
        self.assertEqual(command[:2], ['npm', 'audit'])
        for flag in ('--package-lock-only', '--ignore-scripts', '--include=dev', '--audit-level=low'):
            self.assertIn(flag, command)
        self.assertNotIn('fix', command)

    def test_single_rust_failure_blocks_but_other_scans_run(self):
        for manifest in ('Cargo.toml', 'output/tauri-redunar/src-tauri/Cargo.toml'):
            for error in (subprocess.CalledProcessError(1, 'cargo'), FileNotFoundError(),
                          subprocess.TimeoutExpired('cargo', 180)):
                with self.subTest(manifest=manifest, error=error):
                    status, calls = self.run_gate(rust_error=(manifest, error))
                    self.assertEqual(status, 1)
                    self.assertEqual(len(calls), 3)

    def test_offline_npm_must_not_report_success(self):
        status, calls = self.run_gate(offline='true\n')
        self.assertEqual(status, 1)
        self.assertEqual(len(calls), 2)

    def test_npm_failures_and_incomplete_evidence(self):
        self.assertEqual(self.run_gate(npm_code=1)[0], 1)
        for report in ('', 'null', '{}', 'unavailable', '{"error":"registry error"}'):
            with self.subTest(report=report):
                self.assertEqual(self.run_gate(report=report)[0], 1)
        for section, key, value in (
                ('dependencies', 'total', 0), ('dependencies', 'total', 1),
                ('dependencies', 'total', 9999), ('dependencies', 'dev', 0),
                ('dependencies', 'prod', False), ('dependencies', 'optional', -1),
                ('dependencies', 'peer', 9999), ('dependencies', 'dev', 1),
                ('vulnerabilities', 'low', 1), ('vulnerabilities', 'high', None),
                ('vulnerabilities', 'total', 1)):
            with self.subTest(key=key):
                report = clean_report()
                report['metadata'][section][key] = value
                self.assertEqual(self.run_gate(report=json.dumps(report))[0], 1)
        report = clean_report()
        report['vulnerabilities']['example'] = {'severity': 'low'}
        self.assertEqual(self.run_gate(report=json.dumps(report))[0], 1)
