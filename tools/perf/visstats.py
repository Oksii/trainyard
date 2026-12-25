import sys, numpy as np
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from claude_map.checks import visible_triangles
for p in sys.argv[1:]:
    c = np.array(visible_triangles(p))
    print(f"{p.split('/')[-1]:28s} clusters {len(c):5d}  mean {c.mean():8.0f}  median {np.median(c):8.0f}  p90 {np.percentile(c,90):8.0f}  max {c.max():8.0f}")
