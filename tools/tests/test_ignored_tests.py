"""Check ignored test accounting against libtest output."""
from contextlib import redirect_stderr
import io
from pathlib import Path
import runpy
import unittest

TOOLS = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(TOOLS/'check-ignored-tests.py'))['check']


class IgnoredTests(unittest.TestCase):
    def test_accounting(self):
        row = 'test module::fixture ... ignored, needs display'
        summary = 'test result: ok. 1 passed; 0 failed; 1 ignored;'
        inventory = ['host module::fixture needs display']
        check([row, summary], inventory)
        for lines in ([], [row], [row, row, summary], [row.replace('display', 'device'), summary],
                      ['test module::fixture ... ignored', summary], [row.replace('fixture', 'other'), summary]):
            with self.subTest(lines=lines), redirect_stderr(io.StringIO()), self.assertRaises(ValueError):
                check(lines, inventory)

    def test_integration_inventory(self):
        cases = runpy.run_path(str(TOOLS/'test-integration.py'))['CASES']
        inventory = (TOOLS/'ignored-tests.txt').read_text().splitlines()
        self.assertCountEqual([row.split()[1] for row in inventory if row.startswith('integration ')],
                              [name for names in cases.values() for name in names])

    def test_performance_inventory(self):
        runner = runpy.run_path(str(TOOLS/'test-performance.py'))
        inventory = (TOOLS/'ignored-tests.txt').read_text().splitlines()
        # The helper and library compile the same CPU sampling fixture.
        latency = [name for _, name in runner['LATENCY']]
        latency.append('cpu_metrics::tests::cached_cpu_sampling_latency')
        for group, expected in [('latency', latency), ('endurance', [runner['ENDURANCE'][1]])]:
            self.assertCountEqual([row.split()[1] for row in inventory if row.startswith(group+' ')],
                                  expected)
