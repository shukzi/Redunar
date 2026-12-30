#!/usr/bin/env python3
"""Run synthetic UI suites on a private display, using verified production assets."""
import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT/'output/tauri-redunar/tests'
GROUPS = {
    'generic': ('capture-diagnostics', 'clip-rail-layout', 'clip-scrolling', 'game-profile', 'history-motion', 'interactions',
                'layout', 'library-tabs', 'motion', 'overlay-metrics', 'overview-scroll', 'performance',
                'refinements', 'replay-inventory', 'startup-inventory', 'steam-integration', 'thumbnail', 'toasts', 'trash-bin', 'workspace'),
    'media': ('audio-controls', 'clip-naming', 'player-updates', 'replay'),
    'pointer': ('overview-wheel', 'regular-usage', 'ui-polish'),
}
# These two suites only capture diagnostic screenshots on failure.
SCREENSHOT_SUITES = {name for names in GROUPS.values() for name in names} - {
    'clip-scrolling', 'player-updates',
}
# Require the behaviors behind each CI selection, even if a suite exits early.
INTEGRATION = {
    'game-profile': ('Discard restores the inherited value and keeps it editable',
                     'Save clears overrides across tabs'),
    'replay-inventory': ('Failed inventory preserves the previous visible recordings and selection',
                         'Recovered inventory is acknowledged once'),
    'startup-inventory': ('Overview loads clips without fetching saved session timelines',
                          'A failed first History read shows the error and retries'),
    'player-updates': ('Real decoded playback advances with accessible position updates',),
}
PROBES = ('tools/run-tauri-vulkan-session-acceptance.sh', 'tools/run-tauri-vulkan-replay-acceptance.sh',
          'tools/run-opengl-overlay-acceptance.sh', 'tools/run-opengl-replay-acceptance.sh')


def source_snapshot():
    return runpy.run_path(str(ROOT/'tools/source-snapshot.py'))['snapshot'](ROOT)


def asset_hashes(directory):
    return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(directory.rglob('*')) if path.is_file()}


def build_problem(snapshot):
    path = ROOT/'.redunar-build/ui-build.json'
    if not path.is_file():
        return 'Build evidence is missing. Run npm --prefix output/tauri-redunar run build.'
    try:
        build = json.loads(path.read_text())
        if build['source_sha256'] != snapshot['source_sha256']:
            return 'Source differs from the UI build. Rebuild the production frontend.'
        assets = asset_hashes(ROOT/'output/tauri-redunar/ui/dist')
        if not assets or build['assets'] != assets:
            return 'Served assets differ from the verified UI build. Rebuild the production frontend.'
    except (OSError, ValueError, KeyError) as error:
        return 'Invalid UI build evidence: '+str(error)
    return None


def isolated_environment():
    # GTK can initialize on import, before the private server is available.
    return {name: value for name, value in os.environ.items()
            if name not in {'DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'BROADWAY_DISPLAY', 'XAUTHORITY'}}


def desktop_environment(temporary):
    private = Path(temporary)
    return dict(isolated_environment(), XDG_RUNTIME_DIR=temporary, XDG_CONFIG_HOME=str(private/'config'),
                XDG_CACHE_HOME=str(private/'cache'), XDG_STATE_HOME=str(private/'state'),
                DBUS_SESSION_BUS_ADDRESS='unix:path='+str(private/'no-bus'),
                GSETTINGS_BACKEND='memory', GIO_USE_VFS='local', GTK_USE_PORTAL='0')


def prerequisites(group):
    missing = []
    display = 'Xvfb' if group == 'pointer' else 'broadwayd'
    for name in [display, *(['ffmpeg', 'ffprobe'] if group in ('media', 'pointer') else [])]:
        if shutil.which(name) is None:
            missing.append(name+' is unavailable')
    # PyGObject 3.48 initializes GTK on import and lacks the opt-out. Limit
    # the probe to X11 with no DISPLAY so it cannot discover a host session.
    probe = """
import gi
if hasattr(gi, 'disable_legacy_autoinit'):
    gi.disable_legacy_autoinit()
gi.require_version('Gtk', '3.0')
gi.require_version('WebKit2', '4.1')
from gi.repository import Gtk, WebKit2
"""
    with tempfile.TemporaryDirectory(prefix='rd-probe-') as temporary:
        result = subprocess.run([sys.executable, '-c', probe],
                                env=dict(desktop_environment(temporary), GDK_BACKEND='x11'),
                                capture_output=True, timeout=10)
    if result.returncode:
        missing.append('Cannot import Python GI, GTK3 or WebKitGTK 4.1.')
    return missing


start_owned = runpy.run_path(str(ROOT/'tools/validation-process.py'))['start_owned']


def read_display_number(fd):
    # Xvfb can write the digits and newline separately.
    deadline = time.monotonic() + 5
    reply = b''
    while len(reply) < 32:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError('Private X11 display did not start')
        chunk = os.read(fd, 32 - len(reply))
        if not chunk:
            break
        reply += chunk
        display, newline, _ = reply.partition(b'\n')
        if newline:
            if display.isdigit():
                return display.decode('ascii')
            break
    raise RuntimeError('Private X11 display did not report a display number')


@contextmanager
def private_display(group, log):
    with tempfile.TemporaryDirectory(prefix='rd-webview-') as temporary, ExitStack() as cleanup:
        private = Path(temporary)
        private.chmod(0o700)
        environment = desktop_environment(temporary)
        environment.update(XAUTHORITY=str(private/'Xauthority'), REDUNAR_PRIVATE_DESKTOP_FIXTURE='1')
        if group == 'pointer':
            # -displayfd chooses a free display. No host display or input is used.
            read_fd, write_fd = os.pipe()
            # Keep the read end open until shutdown. Some servers announce
            # the display again when the last probe client disconnects.
            cleanup.callback(os.close, read_fd)
            try:
                daemon = start_owned(cleanup,
                    ['Xvfb', '-noreset', '-displayfd', str(write_fd), '-screen', '0',
                     '2560x1600x24', '-nolisten', 'tcp'], env=environment, stdout=log,
                    stderr=log, pass_fds=(write_fd,))
            finally:
                os.close(write_fd)
            display = read_display_number(read_fd)
            if daemon.poll() is not None:
                raise RuntimeError('Private X11 display exited during startup')
            environment.update(GDK_BACKEND='x11', DISPLAY=':'+display)
        else:
            environment.update(GDK_BACKEND='broadway', BROADWAY_DISPLAY=':1')
            socket = private/'http.sock'
            daemon = start_owned(cleanup, ['broadwayd', '--unixsocket='+str(socket), ':1'], env=environment,
                                      stdout=log, stderr=log)
            deadline = time.monotonic()+5
            while not socket.exists():
                if daemon.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('Private Broadway display did not start')
                time.sleep(.05)
            if daemon.poll() is not None:
                raise RuntimeError('Private Broadway display exited during startup')
        yield environment


def run_child(command, environment, log, timeout):
    with ExitStack() as cleanup:
        process = start_owned(cleanup, command, cwd=ROOT, env=environment, stdout=log, stderr=log)
        try:
            result = process.wait(timeout=timeout)
            if result < 0:
                return {'status': 'failed', 'exit_code': result,
                        'reason': f'Suite terminated by {signal.strsignal(-result)} (signal {-result})'}
            if result:
                return {'status': 'failed', 'exit_code': result, 'reason': f'Suite exited with status {result}'}
            return {'status': 'passed', 'exit_code': 0}
        except subprocess.TimeoutExpired:
            return {'status': 'failed', 'reason': 'Suite deadline exceeded', 'timeout_seconds': timeout}


def run_suite(name, group, directory, timeout):
    directory.mkdir(parents=True)
    with (directory/'output.log').open('w') as log:
        with private_display(group, log) as environment:
            environment['REDUNAR_UI_ARTIFACTS'] = str(directory)
            result = run_child([sys.executable, str(TESTS/(name+'-webview.py'))], environment, log, timeout)
    result['artifacts'] = str(directory.relative_to(ROOT))
    # A terminated process may leave a partial report. Keep its failure intact.
    if result['status'] != 'passed':
        return result
    evidence = directory/'fixture-result.json'
    if not evidence.is_file():
        result.update(status='failed', reason='No WebKit checks recorded')
        return result
    details = json.loads(evidence.read_text())
    checks = details.get('checks')
    if not isinstance(checks, list) or not checks or not all(isinstance(item, str) and item.strip() for item in checks):
        result.update(status='failed', reason='Missing or invalid WebKit check names')
        return result
    result['checks'] = len(checks)
    missing = [check for check in INTEGRATION.get(name, ()) if check not in checks]
    if missing:
        result.update(status='failed', reason='Missing required checks', missing=missing)
    # Replay owns its standalone bridge and writes evidence after cleanup.
    if details.get('status') != 'passed' or (name != 'replay' and (
            details.get('unexpected_commands') != [] or details.get('cleanup_failures') != [])):
        result.update(status='failed', reason='Fixture reported failure')
    return result


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='List suites, prerequisites and separate native probes without launching them')
    parser.add_argument('--integration', action='store_true', help='Run the WebKit suites selected for CI')
    parser.add_argument('--group', action='append', choices=tuple(GROUPS), default=[])
    parser.add_argument('--suite', action='append', choices=tuple(name for names in GROUPS.values() for name in names), default=[])
    parser.add_argument('--preflight', action='store_true', help='Report prerequisite/build problems without starting a display or suite')
    parser.add_argument('--timeout', type=int, default=300, help='Maximum seconds per suite (default: 300)')
    return parser.parse_args()


def finish_report(run, report, before):
    path = run/'results.json'

    def save():
        pending = run/'results.tmp'
        pending.write_text(json.dumps(report, indent=2)+'\n')
        pending.replace(path)

    # Preserve the suite outcomes before running Git or reading build files.
    # A missing comparison must never count as a successful verification.
    report.update(source_unchanged=None, assets_unchanged=None)
    save()
    print('Report: '+str(path), flush=True)
    comparisons = (
        ('source_unchanged', source_snapshot, before),
        ('assets_unchanged', lambda: asset_hashes(ROOT/'output/tauri-redunar/ui/dist'), report['assets']),
    )
    for field, read, expected in comparisons:
        try:
            report[field] = read() == expected
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            report.setdefault('verification_errors', {})[field] = type(error).__name__
            print(f'Could not verify {field} ({type(error).__name__})', file=sys.stderr)
    save()


def main():
    args = arguments()
    if args.list:
        for group, names in GROUPS.items():
            print(group+': '+', '.join(names))
        print('Integration suites: '+', '.join(INTEGRATION))
        print('Screenshot suites require Python GI Cairo bindings.')
        print('All groups require Python GI, GTK3, WebKitGTK 4.1 and a verified production UI build.')
        print('generic/media use broadwayd. media also requires FFmpeg/FFprobe and WebKit video codecs.')
        print('pointer requires Xvfb, FFmpeg/FFprobe and X11 input libraries. Host displays are never used.')
        print('Native/hardware probes remain separate and need explicit runtime authorization: '+', '.join(PROBES))
        return 0
    if args.timeout <= 0:
        raise SystemExit('--timeout must be positive')
    if args.integration:
        args.suite.extend(INTEGRATION)
    groups = args.group or ([] if args.suite else ['generic'])
    selected = {name for group in groups for name in GROUPS[group]} | set(args.suite)
    if not selected or selected.difference(*GROUPS.values()):
        raise SystemExit('Unknown or empty WebKit suite selection')
    build_root = ROOT/'.redunar-build'
    build_root.mkdir(exist_ok=True)
    with (build_root/'validation.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Validation is already running in this checkout.')
        before = source_snapshot()
        problem = build_problem(before)
        required = {group: prerequisites(group) for group, names in GROUPS.items() if set(names) & selected}
        if selected.intersection(SCREENSHOT_SUITES):
            with tempfile.TemporaryDirectory(prefix='rd-cairo-') as temporary:
                cairo = subprocess.run([sys.executable, '-c', 'import gi; gi.require_foreign("cairo")'],
                                       env=desktop_environment(temporary), capture_output=True, timeout=10)
            if cairo.returncode:
                for name in selected.intersection(SCREENSHOT_SUITES):
                    required[name] = ['Python GI Cairo bindings are required for screenshots']
        if args.preflight:
            print(json.dumps({'build_problem': problem, 'prerequisites': required}, indent=2))
            return 2 if problem or any(required.values()) else 0
        reports = build_root/'reports/ui'
        reports.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-'), dir=reports))
        report = {'commit': before['commit'], 'source_sha256': before['source_sha256'], 'synthetic_native_commands': True,
                  'assets': asset_hashes(ROOT/'output/tauri-redunar/ui/dist'),
                  'suites': {name: {'group': group, 'status': 'not_run'}
                             for group, names in GROUPS.items() for name in names}}
        try:
            for group, names in GROUPS.items():
                for name in names:
                    result = report['suites'][name]
                    if name not in selected:
                        continue
                    reasons = ([problem] if problem else [])+required[group]+required.get(name, [])
                    if reasons:
                        result.update(status='blocked', reasons=reasons)
                    else:
                        print(f'Starting WebKit suite {name}', flush=True)
                        started = time.monotonic()
                        try:
                            result.update(run_suite(name, group, run/name, args.timeout))
                        except KeyboardInterrupt as error:
                            result.update(status='failed', reason=f'Runner interrupted by {error or "SIGINT"}')
                            raise
                        except Exception as error:
                            result.update(status='failed', reason=str(error))
                        finally:
                            result['elapsed_seconds'] = round(time.monotonic() - started, 3)
                    detail = ' '.join(reasons) or result.get('reason', '')
                    print(name+': '+result['status']+(' — '+detail if detail else ''), flush=True)
        finally:
            finish_report(run, report, before)
        statuses = {item['status'] for item in report['suites'].values()}
        if 'failed' in statuses or not report['source_unchanged'] or not report['assets_unchanged']:
            return 1
        return 2 if 'blocked' in statuses else 0


def cli():
    # The display and suite have their own sessions. Unwind their cleanup
    # handlers even when the caller terminates only this process.
    def interrupt(signum, _frame):
        raise KeyboardInterrupt(signal.Signals(signum).name)

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        return main()
    except KeyboardInterrupt as error:
        print(f'WebKit runner interrupted by {error or "SIGINT"}', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(cli())
