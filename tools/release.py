"""Release the package that was walked: python3 tools/release.py [--go] [--replace]

Without --go it only looks and says what it would do. It releases the package as it is and never builds: what players get
is the file somebody has walked. The notes are releases/<version>.md. Always a full release, never a pre-release.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = 'Oksii/trainyard'
BOTS = ('trainyard.way', 'trainyard.gm', 'trainyard_goals.gm')


def run(*cmd, cwd=ROOT, check=True):
    done = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if check and done.returncode:
        sys.exit(f"{' '.join(map(str, cmd[:4]))}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip() if check else done


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--go', action='store_true', help='release it')
    parser.add_argument('--replace', action='store_true', help='take down the release of the same version first')
    parser.add_argument('--walked', type=Path, default=Path.home()/'Games/ETLegacy/etmain', help='etmain of the client it was walked in')
    args = parser.parse_args()
    version = re.search(r"^VERSION = '(\w+)'", (ROOT/'layouts/trainyard.py').read_text(), re.M)[1]
    package, notes = ROOT/f'build/trainyard/trainyard_{version}.pk3', ROOT/f'releases/{version}.md'
    wrong = [f'{p} is missing' for p in (package, notes, *(ROOT/'omnibot'/b for b in BOTS)) if not p.is_file()]
    if f'version {version} ' not in (ROOT/'layouts/trainyard_readme.txt').read_text():
        wrong.append(f'layouts/trainyard_readme.txt names another version than {version}')
    if notes.is_file() and f'trainyard_{version}.pk3' not in notes.read_text():
        wrong.append(f'{notes.name} does not name trainyard_{version}.pk3')
    if package.is_file():
        with zipfile.ZipFile(package) as z:
            if not any(f'version {version} '.encode() in z.read(n) for n in z.namelist() if 'readme' in n.lower()):
                wrong.append(f"the package's readme names another version than {version}")
        walked = args.walked/package.name
        if not walked.is_file() or sha(walked) != sha(package):
            wrong.append(f'{args.walked} does not hold this package: nobody has walked it')
    if run('git', 'status', '--porcelain'):
        wrong.append('there are changes that are not committed')
    out = run('gh', 'release', 'view', version, '-R', REPO, '--json', 'publishedAt', check=False)
    there = json.loads(out.stdout)['publishedAt'] if out.returncode == 0 else None
    if out.returncode and 'not found' not in out.stderr:
        wrong.append(f'cannot ask GitHub: {out.stderr.strip()}')
    if there and not args.replace:
        wrong.append(f'{version} was released on {there}: --replace takes that one down')
    for line in wrong:
        print('NO:', line)
    if wrong:
        sys.exit(1)
    print(f'trainyard {version}, {package.stat().st_size} bytes, sha256 {sha(package)[:16]}, from {run("git", "log", "-1", "--format=%h %s")}')
    print(f'{"replaces the release of "+there if there else "a new release"} on {REPO}')
    if not args.go:
        print('nothing done: --go releases it')
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        export, public, bots = tmp/'export', tmp/'public', tmp/f'trainyard_{version}_omnibot.zip'
        export.mkdir()
        run(sys.executable, ROOT/'tools/publish.py', export)
        with zipfile.ZipFile(bots, 'w', zipfile.ZIP_DEFLATED) as z:
            for b in BOTS:
                z.write(ROOT/'omnibot'/b, b)
        credit = run('git', 'log', '-1', '--format=%(trailers:key=Co-Authored-By)')
        # The public copy has its own history, under GitHub's no-reply address.
        run('git', 'clone', '-q', f'git@github.com:{REPO}.git', public)
        for key in ('name', 'email'):
            run('git', 'config', f'user.{key}', run('git', 'log', '-1', f'--format=%a{key[0]}', cwd=public), cwd=public)
        run('git', 'rm', '-q', '-r', '.', cwd=public)
        run('cp', '-a', f'{export}/.', public)
        run('git', 'add', '-A', cwd=public)
        if run('git', 'status', '--porcelain', cwd=public):
            run('git', 'commit', '-q', '-m', '\n\n'.join(filter(None, (f'Trainyard {version}', credit))), cwd=public)
            run('git', 'push', '-q', 'origin', 'HEAD:main', cwd=public)
        if there:
            run('gh', 'release', 'delete', version, '-R', REPO, '--cleanup-tag', '--yes')
        print(run('gh', 'release', 'create', version, '-R', REPO, '--target', run('git', 'rev-parse', 'HEAD', cwd=public), '--latest',
                  '--title', f'Trainyard {version} (beta)', '--notes-file', notes, package, bots))
        run('gh', 'release', 'download', version, '-R', REPO, '-p', package.name, '-D', tmp)
        if sha(tmp/package.name) != sha(package):
            sys.exit('what GitHub serves is not this package')
        print('downloaded again: the same file')


if __name__ == '__main__':
    main()
