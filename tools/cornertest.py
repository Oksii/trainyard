"""Corner test room in the real engine: the guide's three designs, and a 1-unit sill with and without a wedge."""
import sys,re,zipfile,os,math; from pathlib import Path
from pathlib import Path as _P; _R=_P(__file__).resolve().parents[1]; sys.path[:0]=[str(_R/'tools'),str(_R)]
import build,ingame,subprocess
from check_trainyard import SETUP
from claude_map.mapfile import Box,Entity,column,write_map
T=Path(os.environ['T']); N='ty_corner'; O=T/N; (O/'maps').mkdir(parents=True,exist_ok=True); ETL=Path.home()/'Games/ETLegacy-dev'
W='miltary_wall/concrete_c02'; F=('+x','-x','+y','-y','+z','-z'); box=lambda a,b,c,d,e,f:Box((a,b,c),(d,e,f),{n:W for n in F})
world=[box(-1600,-1600,-32,1600,1600,0),box(-1600,-1600,400,1600,1600,432),box(-1632,-1600,-32,-1600,1600,432),box(1600,-1600,-32,1632,1600,432),box(-1600,-1632,-32,1600,-1600,432),box(-1600,1600,-32,1600,1632,432)]
def put(ox,oy,polys,tex=W):
    for p in polys: world.append(column([(ox+x,oy+y) for x,y in p],0,128,tex,tex,tex,detail=True))
D={'butted':[[(0,168),(128,168),(128,192),(0,192)],[(128,192),(128,168),(232,64),(256,64)],[(232,64),(256,64),(256,-64),(232,-64)]],
   'one':[[(0,168),(0,192),(128,192),(256,64),(256,-64),(0,-64)]],
   'overlap':[[(0,168),(152,168),(128,192),(0,192)],[(104,192),(128,192),(256,64),(256,40)],[(232,88),(256,64),(256,-64),(232,-64)]]}
at={'butted':(-1200,600),'one':(-200,600),'overlap':(800,600)}
for k,v in D.items(): put(*at[k],v)
ents=[Entity('worldspawn',{'ambient':'80'},world)]
ents.append(Entity('script_multiplayer',{'scriptname':'game_manager','origin':'0 -1200 40'}))
for i in range(6):
    for team,c,y in (('allies','team_CTF_bluespawn',-600),('axis','team_CTF_redspawn',-900)):
        ents.append(Entity(c,{'origin':f'{i*80} {y} 40','angle':'90','spawnflags':'3'}))
        ents.append(Entity('info_player_deathmatch',{'origin':f'{i*80} {y-100} 40','angle':'90'})) if i<1 else None
ents.append(Entity('team_WOLF_objective',{'origin':'0 -600 60','description':'Allied','spawnflags':'2'})); ents.append(Entity('team_WOLF_objective',{'origin':'0 -900 60','description':'Axis','spawnflags':'1'}))
ents.append(Entity('info_player_intermission',{'origin':'0 -1000 200'}))
m=O/'maps'/f'{N}.map'; write_map(m,ents)
q=str(build.find_q3map2(None))
for a in (['-meta'],['-vis','-fast'],['-light','-fast']):
    r=subprocess.run([q,'-game','et','-fs_basepath',str(ETL),'-fs_homepath',str(O),*a,str(m)],capture_output=True,text=True); assert r.returncode==0,r.stdout[-500:]
pk=O/f'{N}.pk3'
with zipfile.ZipFile(pk,'w') as z:
    z.write(m.with_suffix('.bsp'),f'maps/{N}.bsp'); z.writestr(f'maps/{N}.script','game_manager\n{\n\tspawn\n\t{\n\t}\n}\n')
    for f in O.glob('maps/**/*.tga'): z.write(f,str(f.relative_to(O)))
# along the angled wall and the flat walls, both ways, pushing in at several angles
runs=[]
for k,(ox,oy) in at.items():
    for name,x,y,wall in (('up',250,130,135),('down',60,216,0),('low',280,-40,90),('in',190,190,-45)):
        for push in (10,25,40,55,70):
            yaw=(wall+(push if name in('up','low') else -push)) 
            runs.append((k,name,push,ox+x,oy+y,yaw))
acts='set cg_bobup 0\nset timescale 1\nset fixedtime 8\nset pmove_fixed 0\n'
for r in runs: acts+=f'setviewpos {r[3]} {r[4]} 66 0 {r[5]} 0 1\nwait 40\n+forward\n'+'wait 30\nviewpos\n'*14+'-forward\nwait 20\n'
home=O/'home'; 
import shutil; shutil.rmtree(home,ignore_errors=True); home.mkdir()
ingame.write_cfgs(home,N,[])
setup=SETUP.replace("wait 120\nwait 260","wait 180").replace("set timescale 2","set fixedtime 70\nset timescale 1")
(home/'legacy/ingame/shots.cfg').write_text(setup+acts+'\nquit\n')
ingame.offscreen(N,ETL,home,pk,'320x200',400).check_returncode()
log=re.sub(r'\x1b\[[0-9;]*m','',(home/'client.log').read_text(errors='replace'))
e=[tuple(map(int,g)) for g in re.findall(r'\((-?\d+) (-?\d+) (-?\d+)\) :',log)][-14*len(runs):]; print(len(e),len(runs)*14)
for i,r in enumerate(runs):
    p=e[14*i:14*i+14]; d=[round(math.dist(a[:2],b[:2])) for a,b in zip(p,p[1:])]; ox,oy=at[r[0]]
    print(*r[:3],'STOPS' if 0 in d[2:] or 1 in d[2:] else 'ok   ',d,'end',p[-1][0]-ox,p[-1][1]-oy)
