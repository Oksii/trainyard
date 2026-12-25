"""aim.py <pk3> <notes.tsv> [eye]: where each note's crosshair lands (plan u,v,z, texture, distance)."""
import sys, csv, math
import numpy as np
sys.path.insert(0,'.')
from claude_map import bsp
b=bsp.load(sys.argv[1])
T,N,S=b.triangles(0)
eye=float(sys.argv[3]) if len(sys.argv)>3 else 40
v0=T[:,0]; e1=T[:,1]-v0; e2=T[:,2]-v0
def cast(o,d):
    p=np.cross(d,e2); det=(e1*p).sum(1); ok=np.abs(det)>1e-9
    inv=np.where(ok,1/np.where(ok,det,1),0); s=o-v0
    u=(s*p).sum(1)*inv; q=np.cross(s,e1); v=(q*d).sum(1)*inv; t=(e2*q).sum(1)*inv
    hit=ok&(u>=0)&(v>=0)&(u+v<=1)&(t>1)
    if not hit.any(): return None
    i=np.where(hit)[0][np.argmin(t[hit])]; return t[i],i
for r in csv.DictReader(open(sys.argv[2]),delimiter='\t'):
    x,y,z,p,yw=(float(r[k]) for k in ('x','y','z','pitch','yaw'))
    o=np.array([x,y,z+eye]); P,Y=math.radians(p),math.radians(yw)
    d=np.array([math.cos(P)*math.cos(Y),math.cos(P)*math.sin(Y),-math.sin(P)])
    h=cast(o,d)
    if h is None: print(r['note'],'sky/none |',r['message']); continue
    t,i=h; q=o+d*t; n=N[i]
    print(f"{r['note']:>2} cam u{320+x/30:.1f} v{1020-y/30:.1f} z{z:.0f} -> u{320+q[0]/30:.2f} v{1020-q[1]/30:.2f} z{q[2]:.0f} d{t:.0f} n({n[0]:.1f},{n[1]:.1f},{n[2]:.1f}) {b.shader_names[S[i]].replace('textures/','')} | {r['message']}")
