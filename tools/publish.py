"""Write the public copy of this repo: python3 tools/publish.py <empty folder>

Takes what git tracks at HEAD, less what.gitattributes leaves out. Comments keep their reasons but lose the dates and
note numbers of review demos, which nobody else can look up. Stops if something private is left.
"""
import io
import re
import subprocess
import sys
import tarfile
import textwrap
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAY = r'\d{1,2} Dec(?:ember)?(?: 2026)?'
TIME = r'\d{1,2}:\d{2}'
NOTES = r'notes? \d+(?:(?:-|, | and |, and | to )\d+)*(?! ?(?:units|degrees|seconds|%))'
# As in: 24 December 16:15, note N; 17:49 review, notes N-M; 23:01, notes N, M
REF = rf'(?:(?:the )?(?:{DAY},? ?(?:{TIME})?|{TIME})(?: (?:review|demo|round))?(?:,? (?:its )?{NOTES})?|{NOTES}|the user, {DAY})'
PRIVATE = [r'/home/(?!runner)\w+', r'[\w.]+@(?!users\.noreply)[\w-]+\.(?:com|net|org)\b(?<!git@github.com)', r'\b\w+\.lan\b', r'\b192\.168\.',
           r'\bssh \w']


def clean(text):
    """Take the references out of one comment."""
    def inside(m):
        rest = re.sub(REF, '', m[1])
        rest = re.sub(r'^[\s,;:.]+|[\s,;:]+$', '', re.sub(r'([;,:])(?:\s*[;,:])+', r'\1', rest))
        rest = re.sub(r'^(?:and|again in|in)\b\s*$', '', rest)
        return f'({rest})' if re.search(r'\w', rest) else ''
    text = re.sub(r'\(([^()]*)\)', lambda m: inside(m) if re.search(REF, m[1]) else m[0], text)
    text = re.sub(r'[ \t]+([.,;:)])', r'\1', text)
    return text


def comments(source):
    """Clean the comments and docstrings of a Python file; code stays as it is."""
    lines = source.splitlines()
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    edits, block = [], []

    def flush():
        if block:
            first, last, col = block[0][0], block[-1][0], block[0][1]
            text = ' '.join(t[1:].strip() for _, _, t in block)
            new = clean(text)
            if new != text:
                new = re.sub(r' {2,}', ' ', new).strip()
                pad = ' '*col+'# '
                edits.append((first, last, textwrap.wrap(new, 118, initial_indent=pad, subsequent_indent=pad, break_on_hyphens=False) if re.search(r'\w', new) else []))
            block.clear()
    before = tokenize.NEWLINE
    for t in tokens:
        row, col = t.start
        if t.type == tokenize.COMMENT:
            if lines[row-1][:col].strip():                      # behind code
                flush()
                new = clean(t.string)
                if new != t.string:
                    head = lines[row-1][:col]
                    edits.append((row, row, [(head+new).rstrip() if re.search(r'\w', new) else head.rstrip()]))
            else:
                if '----' in t.string:                         # a heading
                    flush()
                    continue
                if block and (block[-1][0] != row-1 or block[-1][1] != col):
                    flush()
                block.append((row, col, t.string))
            continue
        if t.type in (tokenize.NL, tokenize.INDENT, tokenize.DEDENT):
            continue
        flush()
        if t.type == tokenize.STRING and before in (tokenize.NEWLINE, tokenize.INDENT) and t.string.lstrip('rf').startswith('"""'):
            new = clean(t.string)
            if new != t.string:
                new = re.sub(r'(\S) {2,}', r'\1 ', new)
                head, tail = lines[row-1][:col], lines[t.end[0]-1][t.end[1]:]
                edits.append((row, t.end[0], (head+new+tail).splitlines()))
        before = t.type
    flush()
    for first, last, new in sorted(edits, reverse=True):
        lines[first-1:last] = new
    return '\n'.join(lines)+'\n'


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith('-'):
        raise SystemExit(__doc__)
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(p.name != '.git' for p in out.iterdir()):
        raise SystemExit(f'{out} is not empty')
    data = subprocess.run(['git', 'archive', 'HEAD'], cwd=ROOT, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(out, filter='data')
    left, private = [], []
    for path in sorted(p for p in out.rglob('*') if p.is_file() and '.git' not in p.relative_to(out).parts[:1]):
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        name = path.relative_to(out)
        if path.suffix == '.py':
            path.write_text(text := comments(text))
        for i, line in enumerate(text.splitlines(), 1):
            if path.suffix == '.py' and re.search(rf'\b{TIME} (?:review|demo)|\b{DAY}\b|\(notes? \d', line):
                left.append(f'{name}:{i}: {line.strip()[:150]}')
            if any(re.search(p, line) for p in PRIVATE):
                private.append(f'{name}:{i}: {line.strip()[:150]}')
    print(*left, sep='\n')
    print(f'{len(left)} lines still name a review')
    if private:
        raise SystemExit('PRIVATE:\n'+'\n'.join(private))


if __name__ == '__main__':
    main()
