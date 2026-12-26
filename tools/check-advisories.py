"""Run online advisory checks separately from offline build validation."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / 'output/tauri-redunar'
TIMEOUT = 180


def check_rust(manifest):
    subprocess.run(['cargo', 'deny', '--manifest-path', manifest, '--locked',
                    '--target', 'x86_64-unknown-linux-gnu', 'check', 'advisories'],
                   cwd=ROOT, timeout=TIMEOUT, check=True)


def check_npm():
    # npm can return a clean report without querying the registry in offline mode.
    offline = subprocess.check_output(['npm', 'config', 'get', 'offline'],
                                      cwd=FRONTEND, timeout=TIMEOUT, text=True)
    if offline.strip() != 'false':
        raise ValueError('npm must be online to check advisories.')
    result = subprocess.run(
        ['npm', 'audit', '--package-lock-only', '--ignore-scripts', '--include=dev',
         '--include=optional', '--include=peer', '--audit-level=low', '--json'],
        cwd=FRONTEND, timeout=TIMEOUT, stdout=subprocess.PIPE, text=True)
    report = json.loads(result.stdout)
    if not isinstance(report, dict) or report.get('auditReportVersion') != 2 or 'error' in report:
        raise ValueError('npm did not return a valid advisory report.')
    dependencies = report['metadata']['dependencies']
    # npm counts the root in prod, but excludes it from total. Optional and
    # peer packages can also be development dependencies, so counts overlap.
    lock = json.loads((FRONTEND / 'package-lock.json').read_text(encoding='utf-8'))
    total = len(lock['packages']) - 1
    if type(dependencies['total']) is not int or dependencies['total'] != total:
        raise ValueError('The npm dependency count differs from the lockfile.')
    groups = ('dev', 'optional', 'peer', 'peerOptional')
    for group in ('prod', *groups):
        if type(dependencies[group]) is not int or not 0 <= dependencies[group] <= total:
            raise ValueError(f'Invalid npm dependency count for {group}.')
    prod = dependencies['prod'] - 1
    if prod < 1 or dependencies['dev'] < 1:
        raise ValueError('Expected runtime and development dependencies.')
    remaining = [dependencies[group] for group in groups]
    if not max(remaining) <= total - prod <= sum(remaining):
        raise ValueError('npm returned inconsistent dependency counts.')
    findings = report['vulnerabilities']
    if not isinstance(findings, dict):
        raise ValueError('npm returned malformed vulnerability data.')
    if findings:
        names = json.dumps(sorted(findings))
        raise ValueError(f'Run npm audit in output/tauri-redunar to review {names}.')
    counts = report['metadata']['vulnerabilities']
    for level in ('info', 'low', 'moderate', 'high', 'critical', 'total'):
        if type(counts[level]) is not int or counts[level] != 0:
            raise ValueError('Review the findings with npm audit in output/tauri-redunar.')
    result.check_returncode()


def main():
    checks = [
        ('Rust workspace', lambda: check_rust('Cargo.toml')),
        ('Tauri workspace', lambda: check_rust('output/tauri-redunar/src-tauri/Cargo.toml')),
        ('Frontend', check_npm),
    ]
    failed = False
    for name, check in checks:
        print(f'Checking advisories for {name}', flush=True)
        try:
            check()
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
            print(f'{name} advisory check failed. {error}', file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
