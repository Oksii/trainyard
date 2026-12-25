import sys, struct, collections
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from claude_map.checks import LUMP_SURFACES, LUMP_MODELS, LUMP_LEAFSURFACES, LUMP_LEAFS
p=sys.argv[1]; data=open(p,'rb').read()
def lump(n):
    o,l=struct.unpack_from('<ii',data,8+8*n); return data[o:o+l]
shaders=lump(1); names=[shaders[i*72:i*72+64].split(b'\0')[0].decode() for i in range(len(shaders)//72)]
S=lump(LUMP_SURFACES); n=len(S)//104
models=lump(LUMP_MODELS); wf,wc=struct.unpack_from('<ii',models,24)
tris=[]; kind=[]; sh=[]
for i in range(n):
    shader,fog,stype,fv,nv,fi,ni=struct.unpack_from('<7i',S,i*104)
    tris.append(ni//3); sh.append(names[shader]); kind.append(stype)
ent=sum(tris)-sum(tris[wf:wf+wc])
print('surfaces',n,'world tris',sum(tris[wf:wf+wc]),'entity tris',ent,'models',len(models)//40)
by=collections.Counter(); 
for i in range(wf,wf+wc): by[sh[i]]+=tris[i]
for k,v in by.most_common(15): print(f'{v:7d} {k}')
bk=collections.Counter()
for i in range(n): bk[kind[i]]+=tris[i]
print('by type (1 planar,2 patch,3 trisoup/model,4 flare)',dict(bk))
# entity models
for m in range(1,len(models)//40):
    f,c=struct.unpack_from('<ii',models,m*40+24); t=sum(tris[f:f+c])
    if t>300: print('model',m,t)
# clusters per surface
LS=lump(LUMP_LEAFSURFACES); ls=struct.unpack(f'<{len(LS)//4}i',LS)
L=lump(LUMP_LEAFS); sc=collections.defaultdict(set)
for i in range(len(L)//48):
    c,_=struct.unpack_from('<ii',L,i*48); f,k=struct.unpack_from('<ii',L,i*48+32)
    if c>=0:
        for s in ls[f:f+k]: sc[s].add(c)
nc=len({c for v in sc.values() for c in v})
import numpy as np
w=np.array([tris[s] for s in sc]); m=np.array([len(sc[s]) for s in sc])
for lo,hi in ((1,1),(2,5),(6,20),(21,100),(101,10000)):
    sel=(m>=lo)&(m<=hi); print(f'surfaces in {lo}-{hi} clusters: {sel.sum():6d} surfaces, {w[sel].sum():7d} tris')
big=sorted(sc,key=lambda s:-len(sc[s])*tris[s])[:8]
for s in big: print('  ',sh[s],tris[s],'tris in',len(sc[s]),'clusters')
