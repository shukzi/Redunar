"""Exercise validation with disposable Cargo fixtures and no timed workload."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

TOOLS = Path(__file__).resolve().parents[1]


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tools = self.root/'tools'
        self.tools.mkdir()
        for name in ('test-performance.py', 'test-integration.py', 'validation-process.py'):
            shutil.copy2(TOOLS/name, self.tools/name)
        (self.tools/'source-snapshot.py').write_text("import sys, pathlib; pathlib.Path(sys.argv[-1]).touch()")
        (self.root/'lvp_icd.json').touch()
        self.env = dict(os.environ, PATH=f'{self.root}:{os.environ["PATH"]}', REDUNAR_LVP_DIR=str(self.root))
        self.cargo = self.root/'cargo'
        self.cargo.touch(mode=0o700)

    def test_exact_selection_and_failure(self):
        self.cargo.write_text("""#!/bin/bash
[[ " $* " == *" --ignored --exact "* && -d $TMPDIR && $TMPDIR != /tmp ]] || exit 2
while [[ $1 != --exact ]]; do shift; done
echo "$2" >> calls
if [[ ${SIGNAL:-} == yes ]]; then kill -TERM $$; fi
for ((i=0; i<${REPEATS:-1}; i++)); do
    echo "test $2 ... ok"
    echo "test result: ok. ${COUNT:-1} passed; 0 failed; 0 ignored;"
done
exit "${STATUS:-0}"
""")
        command = [sys.executable, self.tools/'test-performance.py']
        subprocess.run(command, env=self.env, check=True, capture_output=True)
        self.assertEqual(len(set((self.root/'calls').read_text().splitlines())), 5)
        for change in (dict(COUNT='0'), dict(COUNT='2'), dict(STATUS='1'), dict(REPEATS='2')):
            result = subprocess.run([*command, 'endurance'], env={**self.env, **change}, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        for change, expected in [(dict(STATUS='143'), 'child_exit=143'), (dict(SIGNAL='yes'), 'child_signal=15'),
                                 (dict(COUNT='0'), 'Expected exactly one')]:
            result = subprocess.run([*command, 'endurance'], env={**self.env, **change}, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            report = Path(result.stdout.splitlines()[0].removeprefix('Reports: '))
            self.assertIn(expected, (report/'status.log').read_text())

    def test_termination_reaches_cargo_descendants(self):
        self.cargo.write_text("""#!/bin/bash
trap 'wait; exit 1' TERM
bash -c 'trap "touch stopped; exit 0" TERM; touch ready; sleep 20' &
wait
""")
        for script in ('test-integration.py', 'test-performance.py'):
            with self.subTest(script=script), subprocess.Popen(
                    [sys.executable, self.tools/script], env=self.env,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as runner:
                try:
                    deadline = time.monotonic()+5
                    while not (self.root/'ready').exists() and time.monotonic() < deadline:
                        time.sleep(.02)
                    self.assertTrue((self.root/'ready').exists())
                    runner.send_signal(signal.SIGTERM)
                    _, error = runner.communicate(timeout=6)
                    self.assertNotEqual(runner.returncode, 0)
                    self.assertIn('SIGTERM', error)
                    self.assertTrue((self.root/'stopped').exists())
                    for marker in ('ready', 'stopped'):
                        (self.root/marker).unlink()
                finally:
                    runner.kill()
