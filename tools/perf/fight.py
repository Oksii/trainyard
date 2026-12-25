"""One recorded fight on several versions of a map, taking turns.

    python3 tools/perf/bench.py record trainyard build/trainyard/trainyard.pk3 --nav omnibot --scene 24
    python3 tools/perf/fight.py build/trainyard/trainyard.pk3 a.pk3 b.pk3... [--rounds 3]

First the package the demo was recorded on: a demo plays with no other. Each version to try lies over it as a second
package. They must have the same entities. Prints average fps, 1% low and frames over 2 ms, from every frame's best round.
"""
import argparse
import shutil
import tempfile
from pathlib import Path

import numpy as np

import bench


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('recorded', type=Path)
    parser.add_argument('versions', type=Path, nargs='+')
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--bots', type=int, default=24)
    a = parser.parse_args()
    name, install, over = a.recorded.stem, bench.install, []

    def both(home, etl, pk3, mod):
        base = install(home, etl, pk3, mod)
        (Path(home)/'etmain').mkdir(exist_ok=True)
        shutil.copy(over[-1], Path(home)/'etmain'/'zz_over.pk3')
        return base
    bench.install, bench.SCENES = both, (a.bots,)
    times = {}
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(bench.OUT/f'{name}_{a.bots}.dm_84', d)
        for i in range(a.rounds):
            for version in a.versions:
                out = Path(d)/f'{version.stem}_{i}'
                out.mkdir()
                over.append(version.resolve())
                bench.play_here(name, a.recorded.resolve(), bench.mod_pk3(), bench.ETL, 1, out, 'gamescope')
                for renderer in bench.RENDERERS:
                    times.setdefault((renderer, version.stem), []).append(np.loadtxt(out/f'{name}_{a.bots}_{renderer}_0.txt')/1000)
    for renderer in bench.RENDERERS:
        n = min(len(run) for (r, _), runs in times.items() if r == renderer for run in runs)-100      # not the start
        for version in a.versions:
            runs = np.array([run[-n:] for run in times[renderer, version.stem]])
            best = runs.min(0)
            print(f'{renderer:8s} {version.stem:16s} {1000/best.mean():4.0f} fps, 1% low {1000/np.sort(best)[-(n//100):].mean():4.0f}, '
                  f'over 2 ms {100*(best > 2).mean():4.1f}%, single rounds {[round(1000/r.mean()) for r in runs]}')


if __name__ == '__main__':
    main()
