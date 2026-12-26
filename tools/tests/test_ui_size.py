"""Exercise the frontend budgets without a production build."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import tempfile
import unittest

SIZE = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'check-ui-size.py'))


class FrontendSizeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(redirect_stdout(io.StringIO()))
        for name in ('index.html', 'main.js', 'main.css'):
            (self.root / name).write_bytes(b'x')

    def test_split_output_counts_together_at_each_boundary(self):
        chunks = self.root / 'chunks'
        chunks.mkdir()
        for kind, extension in [('JavaScript', '.mjs'), ('CSS', '.css'), ('HTML', '.html')]:
            with self.subTest(kind=kind):
                path = chunks / ('extra' + extension)
                path.write_bytes(b'x' * (SIZE['LIMITS'][kind] - 1))
                SIZE['check'](self.root)
                with path.open('ab') as stream:
                    stream.write(b'x')
                with self.assertRaisesRegex(ValueError, kind):
                    SIZE['check'](self.root)
                path.write_bytes(b'')

    def test_empty_or_missing_outputs_fail(self):
        with self.assertRaises(ValueError):
            SIZE['check'](self.root / 'missing')
        for name in ('index.html', 'main.js', 'main.css'):
            with self.subTest(name=name):
                (self.root / name).write_bytes(b'')
                with self.assertRaises(ValueError):
                    SIZE['check'](self.root)
                (self.root / name).write_bytes(b'x')
