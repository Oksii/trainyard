"""tie.py <pk3> <views.json> <view> [n]: the coplanar pairs the overlap check sees from a camera. Run from the repo root."""
import sys, json
from pathlib import Path
sys.path[:0] = ['.','tools']
import numpy as np
from math import radians, cos, sin
import check_overlap as co
from claude_map import bsp
pk3, views, name = sys.argv[1:4]
data = bsp.load(Path(pk3)); tris, normals, shaders = data.triangles(0)
cam = {c['name']:c for c in json.loads(Path(views).read_text())['views']}[name]
width,height=240,135
eye = np.array([cam[k] for k in ('x','y','z')]); p,y = map(radians,[cam.get('pitch',0),cam['yaw']])
axes = np.array([[cos(p)*cos(y),cos(p)*sin(y),-sin(p)],[sin(y),-cos(y),0],[sin(p)*cos(y),sin(p)*sin(y),cos(p)]])
rel = tris-eye; vis = (normals*rel[:,0]).sum(1) < -1e-4; view = rel@axes.T
vis &= view[:,:,0].max(1)>=1
nearest=np.full((height,width),-1); depth=np.full((height,width),np.inf); pairs={}
for i,q in co.clip_near(view,vis):
    s=q[:,1:]/q[:,:1]*width/2+[width/2,height/2]
    x0,y0=np.maximum(0,np.floor(s.min(0))).astype(int); x1,y1=np.minimum([width,height],np.ceil(s.max(0))).astype(int)
    if x1<=x0 or y1<=y0: continue
    yy,xx=np.mgrid[y0:y1,x0:x1]; smp=np.stack([xx+.467,yy+.517,np.ones_like(xx)],-1)
    try: w=smp@np.linalg.inv(np.column_stack([s,np.ones(3)]))
    except np.linalg.LinAlgError: continue
    ins=(w>0).all(2)
    if not ins.any(): continue
    X,Y=xx[ins],yy[ins]; z=1/(w[ins]@(1/q[:,0])); d=z-depth[Y,X]
    tied=abs(d)<.001
    for a,b in zip(Y[tied],X[tied]):
        j=nearest[a,b]
        if j>=0 and np.linalg.norm(normals[j]-normals[i])<.001: pairs[(min(i,j),max(i,j))]=pairs.get((min(i,j),max(i,j)),0)+1
    c=d<-.001; depth[Y[c],X[c]]=z[c]; nearest[Y[c],X[c]]=i
def desc(i):
    t=tris[i]; u=320+t[:,0]/30; v=1020-t[:,1]/30
    return f"{data.shader_names[shaders[i]].replace('textures/','')} u{u.min():.2f}-{u.max():.2f} v{v.min():.2f}-{v.max():.2f} z{t[:,2].min():.0f}-{t[:,2].max():.0f} n{np.round(normals[i],2)}"
for (i,j),n in sorted(pairs.items(),key=lambda k:-k[1])[:int(sys.argv[4]) if len(sys.argv)>4 else 6]:
    print(n,'|',desc(i),'|',desc(j))
