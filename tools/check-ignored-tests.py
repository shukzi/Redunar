"""Compare the active Linux test inventory with the reviewed exclusions."""
from collections import Counter
from pathlib import Path
import re
import sys


def check(lines, inventory):
    expected = Counter()
    for entry in inventory:
        group, name, reason = entry.split(' ', 2)
        if group not in {'integration', 'latency', 'endurance', 'host'} or not reason.strip():
            raise ValueError(f'Invalid ignored test entry for {name}')
        expected[name, reason] += 1
    actual = Counter()
    total = 0
    for line in lines:
        match = re.fullmatch(r'test (\S+) \.\.\. ignored(?:, (.*))?', line)
        if match:
            name, reason = match.groups()
            if not reason or not reason.strip():
                raise ValueError(f'Missing ignore reason for {name}')
            actual[name, reason] += 1
        summary = re.match(r'^test result: ok\. \d+ passed; 0 failed; (\d+) ignored;', line)
        if summary:
            total += int(summary[1])
    if actual != expected:
        for label, difference in [('Unreviewed', actual - expected), ('Missing', expected - actual)]:
            for name, reason in difference.elements():
                print(f'{label} ignored test {name} ({reason})', file=sys.stderr)
        raise ValueError('Review the test selection and tools/ignored-tests.txt.')
    if not expected or total != actual.total():
        raise ValueError('Ignored test names do not match the Rust test totals.')


if __name__ == '__main__':
    try:
        check(Path(sys.argv[1]).read_text().splitlines(),
              Path(__file__).with_name('ignored-tests.txt').read_text().splitlines())
    except ValueError as error:
        sys.exit(str(error))
