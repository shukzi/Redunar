"""Own each validation subprocess and its descendants until cleanup finishes."""
from contextlib import ExitStack
import os
import signal
import subprocess


def stop_process(process):
    """Release only this runner's process group, including fixture descendants."""
    # A second interruption must not skip escalation or leave a child behind.
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
    try:
        stop_group(process)
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def stop_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=3)


def start_owned(cleanup, command, **options):
    # Defer interruption until cleanup owns the new session. Blocking the
    # signals with a thread mask would also block them in the child.
    interrupted = []

    def defer(signum, _frame):
        interrupted.append(signum)

    with ExitStack() as restore:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous = signal.signal(signum, defer)
            restore.callback(signal.signal, signum, previous)
        process = subprocess.Popen(command, start_new_session=True, **options)
        cleanup.callback(stop_process, process)
    if interrupted:
        raise KeyboardInterrupt(signal.Signals(interrupted[0]).name)
    return process


def run_owned(command, **options):
    with ExitStack() as cleanup:
        process = start_owned(cleanup, command, **options)
        stdout, stderr = process.communicate()
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
