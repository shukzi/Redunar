"""Check the committed change and the evidence supplied for its exact revision."""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def check_change(base, head):
    for revision in (base, head):
        if not re.fullmatch('[0-9a-f]{40}', revision):
            raise ValueError('Expected full base and head commit IDs.')
    if subprocess.run(['git', 'merge-base', '--is-ancestor', base, head]).returncode:
        raise ValueError('Fetch the complete history and update the branch with the target commit.')
    if git('rev-parse', base + '^{tree}') == git('rev-parse', head + '^{tree}'):
        raise ValueError('The pull request contains no changes.')
    # Keep arbitrary diff contents out of the workflow log.
    result = subprocess.run(['git', 'diff', '--check', base, head, '--'],
                            stdout=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError(f'Check whitespace and conflict markers with git diff --check {base} {head}.')


def require_answer(text, field):
    # Ignore formatting and punctuation around common template placeholders.
    plain = html.unescape(re.sub(r'</?[a-zA-Z][^<>]*>', '', text))
    # Only the label of an inline link is visible to reviewers.
    plain = re.sub(r'\]\([^()]*\)', ']', plain)
    answer = ''.join(re.findall(r'[^\W_]+', plain.casefold()))
    if field == 'Limitations' and answer == 'none':
        return
    if not answer or answer in (
            'x', 'todo', 'tbd', 'pending', 'na', 'none', 'skip', 'unknown',
            'ok', 'yes', 'no', 'tobedetermined'):
        raise ValueError(f'Complete the PR template field "{field}".')


def check_body(body, head):
    # Read the description as data. Template instructions are never evidence.
    visible = re.sub(r'<!--.*?(?:-->|\Z)', '', body.replace('\r\n', '\n'), flags=re.S)
    sections = re.split(r'^##[ \t]+(.+?)[ \t]*$', visible, flags=re.M)
    headings = ['What changes and why?', 'How was it verified?', 'What could go wrong?']
    if sections[1::2] != headings:
        raise ValueError('Use the three headings in .github/pull_request_template.md in order.')
    change, verification, risk = sections[2::2]
    require_answer(change, headings[0])
    require_answer(risk, headings[2])
    for label in ('Revision', 'Checks', 'Results', 'Limitations'):
        values = re.findall(r'^- ' + label + r':[ \t]*(.*)$', verification, re.M)
        if len(values) != 1:
            raise ValueError(f'Include exactly one "- {label}:" line in the verification section.')
        value = values[0].strip()
        if label == 'Revision':
            revision = value.strip('`').lower()
            if len(revision) < 12 or not head.startswith(revision):
                raise ValueError(f'Update verification for the current PR head {head}.')
        else:
            require_answer(value, label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--event', type=Path, help='GitHub pull_request event JSON')
    source.add_argument('--base', help='verified local target ref or commit')
    parser.add_argument('--body', type=Path, help='local PR description')
    args = parser.parse_args()
    if args.event:
        pr = json.loads(args.event.read_text(encoding='utf-8'))['pull_request']
        base, head = pr['base']['sha'], pr['head']['sha']
        body = pr['body'] or ''
        # Actions tests a synthetic merge. An up-to-date branch must produce
        # the same tree as the revision described by the contributor.
        if git('show', '-s', '--format=%P', 'HEAD').split() != [base, head]:
            raise ValueError('Checkout does not match the event base and head. Check the latest PR run.')
        if git('rev-parse', 'HEAD^{tree}') != git('rev-parse', head + '^{tree}'):
            raise ValueError('The merge changes the tested tree. Update the branch and retest.')
    else:
        if not args.body:
            parser.error('--base requires --body')
        base = git('rev-parse', '--verify', '--end-of-options', args.base + '^{commit}')
        head = git('rev-parse', 'HEAD')
        body = args.body.read_text(encoding='utf-8')
    check_change(base, head)
    check_body(body, head)
    print(f'Checked PR description and committed diff from {base} to {head}.')


if __name__ == '__main__':
    try:
        main()
    except (KeyError, TypeError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f'PR verification failed. {error}')
