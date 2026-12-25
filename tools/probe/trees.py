"""Trees whose leaves or limbs stand inside solid parts of a finished map: trees.py PK3 [--fail]"""
import sys,struct,zipfile,numpy as np; sys.path.insert(0,'.')
from math import cos,sin,tau
from layouts import trainyard as m
d=zipfile.ZipFile(sys.argv[1]).read('maps/trainyard.bsp'); L=[d[a:a+n] for a,n in(struct.unpack_from('<ii',d,8+8*i) for i in range(17))]
P=np.frombuffer(L[2],'<f4').reshape(-1,4).astype(float); B=np.frombuffer(L[8],'<i4').reshape(-1,3); SD=np.frombuffer(L[9],'<i4').reshape(-1,2); m0=np.frombuffer(L[7],'<i4').reshape(-1,10)[0]
N=[L[1][i:i+64].split(b'\0')[0].decode() for i in range(0,len(L[1]),72)]; F=[struct.unpack_from('<II',L[1],i+64) for i in range(0,len(L[1]),72)]
S=[]
for a,n,s in B[m0[8]:m0[8]+m0[9]]:
    t=[N[k] for k in SD[a:a+n,1]]
    if any('leaves' in q or 'wood_m06a' in q for q in t) or all('common/' in q for q in t): continue
    q=P[SD[a:a+n,0]]; S.append((q,[-q[0,3],-q[2,3],-q[4,3]],[q[1,3],q[3,3],q[5,3]],[q for q in t if 'common' not in q][0]))
lo=np.array([s[1] for s in S]); hi=np.array([s[2] for s in S])
def parts(u,v,h,floor):
    x,y=m.xy(u,v); X=[]
    for r,z in ((.13,.44),(.25,.6),(.23,.76),(.1,.9)): X+=[(x+h*r*cos(k*tau/7+u),y+h*r*sin(k*tau/7+u),floor+h*z) for k in range(7)]
    for i in range(9):
        t=i*2.4+u; r=h*(.19+.03*(i%3)); c=(x+r*cos(t),y+r*sin(t),floor+h*(.48+i*.043)); a=t+1.57*(i%2); z=.59*h
        for j in (0,1,2):
            for k in (-1,0,1):
                al=z*(.15*j-.07*k*k); cr=z*.5*k; X.append((c[0]+cos(a)*al-sin(a)*cr,c[1]+sin(a)*al+cos(a)*cr,c[2]+z*(j*.5-.25)))
    return np.array(X)
def bad(X):
    out=[]
    near=np.flatnonzero(((lo<X.max(0))&(hi>X.min(0))).all(1))
    for i in near:
        q,_,_,t=S[i]; k=(X@q[:,:3].T-q[:,3]<-2).all(1); out+=[t.split('/')[-1]]*int(k.sum())
    return out
real=m.Yard.tree; log=[]
def tree(self,u,v,h,floor=None): log.append((u,v,h,m.height(u,v) if floor is None else floor)); return real(self,u,v,h,floor)
m.Yard.tree=tree; m.Yard().build()
from collections import Counter
found=0
for u,v,h,f in log:
    b=bad(parts(u,v,h,f)); found+=bool(b)
    if b: print(f'tree at u{u:.1f} v{v:.1f}: {len(b)} of 109 points inside',dict(Counter(b).most_common(3)))
print(found,'of',len(log),'trees stand in a wall')
