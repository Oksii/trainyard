"""near.py u v z r [texfilter]: boxes and polys within r plan units of a point (true vertex bounds), with caller."""
import sys, inspect, itertools; sys.path.insert(0,'.')
import numpy as np
from layouts import trainyard as m
from claude_map import mapfile
tag={}
for cls in (mapfile.Box, mapfile.Brush):
    oi=cls.__init__
    def init(self,*a,_oi=oi,**k):
        _oi(self,*a,**k); st=inspect.stack()
        tag[id(self)]=' < '.join(f"{s.function}:{s.lineno}" for s in st[1:5] if 'mapfile' not in s.filename and '<string>' not in s.filename)
    cls.__init__=init
y=m.Yard(); y.build()
def verts(b):
    P=[]
    for a,c,d,t in b.planes:
        a,c,d=map(np.array,(a,c,d)); n=np.cross(c-a,d-a); n=n/np.linalg.norm(n); P.append((n,n@a))
    pts=[]
    for (n1,d1),(n2,d2),(n3,d3) in itertools.combinations(P,3):
        M=np.array([n1,n2,n3])
        if abs(np.linalg.det(M))<1e-9: continue
        p=np.linalg.solve(M,[d1,d2,d3])
        if all(abs(n@p-d)<.01 or True for n,d in P): pts.append(p)
    # keep points inside all planes (choose orientation via b.inside)
    good=[]
    for p in pts:
        ok=True
        for n,d in P:
            s=np.sign(n@np.array(b.inside)-d)
            if s*(n@p-d)< -0.01: ok=False;break
        if ok: good.append(p)
    return np.array(good)
allb=[(b,'w') for b in y.brushes]+[(b,e.classname) for e in y.entities for b in e.brushes]
cache={}
for q in sys.argv[1:]:
  w=q.split(); u,v,z,r=map(float,w[:4]); f=w[4] if len(w)>4 else ''
  X,Y,R=(u-320)*30,(1020-v)*30,r*30
  print('##',q)
  for b,own in allb:
      if hasattr(b,'mins'): lo,hi=np.array(b.mins),np.array(b.maxs); tex=' '.join(sorted(set(b.textures.values())))
      elif hasattr(b,'planes'):
          V=cache.get(id(b))
          if V is None: V=cache[id(b)]=verts(b)
          if len(V)==0: continue
          lo,hi=V.min(0),V.max(0); tex=' '.join(sorted({t for *_,t in b.planes if t}))
      else: continue
      if lo[0]-R<=X<=hi[0]+R and lo[1]-R<=Y<=hi[1]+R and lo[2]-R<=z<=hi[2]+R and f in tex:
          print(f"{own[:6]} u{320+lo[0]/30:.2f}-{320+hi[0]/30:.2f} v{1020-hi[1]/30:.2f}-{1020-lo[1]/30:.2f} z{lo[2]:.0f}-{hi[2]:.0f} {tex[:40]} {tag.get(id(b),'')}")
