"""Run socket, software Vulkan and media fixtures, then the built frontend in WebKit."""
import fcntl
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / '.redunar-build'
run_owned = runpy.run_path(str(ROOT/'tools/validation-process.py'))['run_owned']

# Never select all ignored tests. Other fixtures require a game, GPU or long run.
CASES = {
    'redunar-capture-vulkan': (
        'overlay::tests::blend_pipeline_is_accepted_by_headless_vulkan',
        'fd_transport::tests::named_sender_path_survives_descriptor_transfer',
    ),
    'redunar-daemon': (
        'capture_session::tests::active_session_can_be_failed_after_its_producer_exits',
        'capture_session::tests::replay_release_returns_to_the_socket_that_exported_the_frame',
        'capture_session::tests::session_handle_binds_private_socket_and_cleans_state',
        'replay_matroska::tests::audio_video_matroska_reports_h264_and_opus_streams',
        'replay_mp4::tests::audio_video_mp4_reports_h264_and_opus_streams',
        'replay_mp4::tests::fragmented_mp4_is_recognized_by_ffprobe',
    ),
}


def run_cases(package, names, temporary):
    command = ['cargo', 'test', '--locked', '--offline', '--lib', '-p', package,
               '--target-dir', str(BUILD / 'checks/root'), '--', '--ignored', '--exact',
               '--test-threads=1', '--format=pretty', '--color=never', *names]
    env = dict(os.environ, TMPDIR=temporary)
    if package == 'redunar-capture-vulkan':
        directory = Path(env.get('REDUNAR_LVP_DIR', '/usr/share/vulkan/icd.d'))
        for filename in ('lvp_icd.x86_64.json', 'lvp_icd.json'):
            manifest = directory / filename
            if manifest.is_file():
                break
        else:
            raise RuntimeError('Mesa Lavapipe is required for the headless Vulkan test.')
        # Older loaders read VK_ICD_FILENAMES. Keep both overrides local to this run.
        env.pop('VK_ADD_DRIVER_FILES', None)
        env['VK_DRIVER_FILES'] = env['VK_ICD_FILENAMES'] = str(manifest.absolute())
    print(f'Starting native integration tests for {package}', flush=True)
    result = run_owned(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    print(result.stdout, flush=True)
    if result.returncode < 0:
        raise RuntimeError(f'{package} terminated by signal {-result.returncode}')
    result.check_returncode()
    # libtest succeeds when a renamed filter selects zero tests.
    lines = result.stdout.splitlines()
    for name in names:
        if lines.count(f'test {name} ... ok') != 1:
            raise RuntimeError(f'Expected one passing test for {name}')


def main():
    BUILD.mkdir(exist_ok=True)
    with (BUILD / 'validation.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Validation is already running in this checkout.') from None
        # Keep the longest producer reply path within Linux's 107-byte limit.
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='') as temporary:
            for package, names in CASES.items():
                run_cases(package, names, temporary)
    # The UI runner acquires its own validation lock and checks the build hashes.
    # Hand signals directly to the runner that owns the display and suite.
    print('Starting WebKit integration tests', flush=True)
    return os.execv(sys.executable, [sys.executable, str(ROOT/'tools/test-ui.py'), '--integration'])


if __name__ == '__main__':
    def interrupt(signum, _frame):
        raise KeyboardInterrupt(signal.Signals(signum).name)

    signal.signal(signal.SIGTERM, interrupt)
    try:
        sys.exit(main())
    except KeyboardInterrupt as error:
        sys.exit(f'Native integration runner interrupted by {error or "SIGINT"}')
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Integration checks failed. {error}')
