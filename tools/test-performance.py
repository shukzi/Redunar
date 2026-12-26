#!/usr/bin/env python3
"""Measure synthetic CPU latency and exercise paced replay storage stalls."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/'.redunar-build'
run_owned = runpy.run_path(str(ROOT/'tools/validation-process.py'))['run_owned']
LATENCY = (
    ('redunar-platform', 'linux::cpu_metrics::tests::cached_cpu_sampling_latency'),
    ('redunar-platform', 'linux::cpu_power_reader::tests::cpu_power_ipc_latency'),
    ('redunar-capture-opengl', 'overlay::tests::metric_canvas_cpu_latency'),
    ('redunar-capture-vulkan', 'overlay::tests::metric_plan_cpu_latency'),
)
ENDURANCE = ('redunar-daemon', 'replay_pipeline::tests::recovery::paced_fifteen_minute_pipeline_survives_repeated_storage_stalls')


def measure(directory, package, name, optimized):
    command = ['cargo', 'test', '--locked', '--offline', '--lib', '-p', package,
               '--target-dir', str(BUILD/'checks/performance')]
    if optimized:
        command.append('--release')
    command.extend(['--', '--ignored', '--exact', name, '--test-threads=1',
                    '--nocapture', '--format=pretty', '--color=never'])
    log = directory/(name.split('::')[-1]+'.log')
    print(f'Starting {name}', flush=True)
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='rd-') as temporary, log.open('w') as stream:
        result = run_owned(command, cwd=ROOT, env=dict(os.environ, TMPDIR=temporary),
                           stdout=stream, stderr=subprocess.STDOUT)
    output = log.read_text()
    print(output, flush=True)
    result.check_returncode()
    # Cargo can return success when a renamed filter selects no tests.
    if (output.count(f'test {name} ... ') != 1 or output.count('test result:') != 1
            or 'test result: ok. 1 passed; 0 failed; 0 ignored;' not in output):
        raise RuntimeError(f'Expected exactly one passing test for {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', nargs='?', choices=['all', 'latency', 'endurance'], default='all')
    mode = parser.parse_args().mode
    reports = BUILD/'reports/performance'
    reports.mkdir(parents=True, exist_ok=True)
    with (BUILD/'performance.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        directory = Path(tempfile.mkdtemp(prefix=mode+'.', dir=reports))
        print(f'Reports: {directory}', flush=True)
        started = time.monotonic()
        stage = 'setup'
        status = 1
        detail = 'runner_error'
        try:
            snapshot = [sys.executable, str(ROOT/'tools/source-snapshot.py'), '--manifest-only', str(ROOT)]
            subprocess.run([*snapshot, directory/'source.json'], check=True)
            selected = list(LATENCY) if mode != 'endurance' else []
            if mode != 'latency':
                selected.append(ENDURANCE)
            for package, stage in selected:
                measure(directory, package, stage, (package, stage) in LATENCY)
            stage = 'source-verification'
            subprocess.run([*snapshot, directory/'final-source.json'], check=True)
            if (directory/'source.json').read_bytes() != (directory/'final-source.json').read_bytes():
                raise RuntimeError('Source changed during performance validation.')
            status = 0
            detail = 'passed'
        except subprocess.CalledProcessError as error:
            code = error.returncode
            detail = f'child_signal={-code}' if code < 0 else f'child_exit={code}'
            raise
        except RuntimeError as error:
            detail = str(error)
            raise
        except KeyboardInterrupt as error:
            status = 143 if str(error) == 'SIGTERM' else 130
            detail = f'runner_signal={error or "SIGINT"}'
            print(f'Runner interrupted by {error or "SIGINT"} during {stage}', file=sys.stderr)
        finally:
            (directory/'status.log').write_text(
                f'stage={stage} exit_status={status} elapsed_seconds={time.monotonic()-started:.3f} {detail}\n')
        return status


if __name__ == '__main__':
    def interrupt(signum, _frame):
        raise KeyboardInterrupt(signal.Signals(signum).name)

    signal.signal(signal.SIGTERM, interrupt)
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Performance validation failed. {error}')
