import random, traceback
from collections import Counter, defaultdict
import simular
from cartas import BARALHOS, CATALOGO

random.seed(9090)
rng=random.Random(9090)
results=[]; errors=[]; by=Counter()

def run(label, fn):
    try:
        r=fn(); r['label']=label; results.append(r); by[label.split('|')[0]]+=1
        if r.get('erros'): errors.append((label,'RULE:'+str(r['erros'][:2])))
    except Exception:
        errors.append((label, traceback.format_exc(limit=2)))

names=list(BARALHOS.keys())
levels=[1,2,3,4,5]
# 150 random
for k in range(150):
    n0=levels[k%5]; n1=levels[(k+3)%5]
    d0=simular.baralho_aleatorio(rng); d1=simular.baralho_aleatorio(rng)
    run(f'rand|{n0}v{n1}', lambda d0=d0,d1=d1,n0=n0,n1=n1,k=k: simular.partida(d0,d1,n0,n1,60000+k))
# 100 premade
pairs=[(a,b) for a in names for b in names if a!=b]; rng.shuffle(pairs)
for k,(a,b) in enumerate(pairs[:100]):
    n0,n1=(3,3) if k%2==0 else (4,5)
    run(f'premade|{n0}v{n1}', lambda a=a,b=b,n0=n0,n1=n1,k=k: simular.partida(BARALHOS[a],BARALHOS[b],n0,n1,70000+k))
# 120 combos
combos=[
    (['Wong','White Tiger','Odin','Ironheart'],'double-onreveal'),
    (['Mystique','Iron Man','Onslaught','Blue Marvel'],'ongoing-math'),
    (['Hela','Blade','Lady Sif','Apocalypse'],'discard-order'),
    (['Galactus','Knull','Venom','Deathlok'],'destroy-combo'),
    (['Mister Negative','Bishop','Ironheart','Darkhawk'],'negative-math'),
    (['Storm','Juggernaut','Magneto','Aero'],'move-order'),
    (['Shuri','Red Skull','Taskmaster','Arnim Zola'],'power-double'),
    (['Sera','Kitty Pryde','Angela','Hit-Monkey'],'cost-order'),
    (['Killmonger','Nova','Bucky Barnes','Carnage'],'destroy-trigger-order'),
    (['Cosmo','Armor','Professor X','Leech'],'lock-tech'),
    (['Sebastian Shaw','Silver Surfer','Brood','Okoye'],'buff-math'),
    (['The Collector','Devil Dinosaur','Moon Girl','Agent 13'],'hand-size'),
    (['Arishem','Loki','Quinjet','Thanos'],'start-hand'),
    (['Alioth','Wave','Electro','Leader'],'big-turn6'),
    (['Annihilus','Viper','Debrii','Sentry'],'junk-order'),
]
for k in range(120):
    must,label=combos[k%len(combos)]
    must2=[m for m in must if m in CATALOGO][:3]
    d0=simular.baralho_aleatorio(rng,must2); d1=simular.baralho_aleatorio(rng)
    n0=levels[k%5]; n1=levels[(k+2)%5]
    run(f'combo|{label}', lambda d0=d0,d1=d1,n0=n0,n1=n1,k=k: simular.partida(d0,d1,n0,n1,80000+k))
# 125 ladder (5x5x5)
for n0 in [1,2,3,4,5]:
    for n1 in [1,2,3,4,5]:
        for k in range(5):
            d0=simular.baralho_aleatorio(rng); d1=simular.baralho_aleatorio(rng)
            run(f'ladder|{n0}v{n1}', lambda d0=d0,d1=d1,n0=n0,n1=n1,k=k: simular.partida(d0,d1,n0,n1,90000+n0*1000+n1*100+k))
# 5 mirror
for k in range(5):
    name=names[k%len(names)]
    run('mirror|premade', lambda name=name,k=k: simular.partida(BARALHOS[name],BARALHOS[name],5,5,99000+k))

total=len(results); clean=sum(1 for r in results if not r.get('erros'))
print(f'TOTAL={total} CLEAN={clean} ERRORS={len(errors)} TYPES={dict(by)}')
print(f'W0={sum(r["venc"]==0 for r in results)} W1={sum(r["venc"]==1 for r in results)} TIE={sum(r["venc"] is None for r in results)}')
stats=defaultdict(lambda:[0,0,0])
for r in results:
    if r['label'].startswith('ladder|'):
        m=r['label'].split('|')[1]; stats[m][0]+=1
        if r['venc']==0: stats[m][1]+=1
        elif r['venc']==1: stats[m][2]+=1
for k in sorted(stats):
    g,w0,w1=stats[k]; print(f'LADDER {k} games={g} p0wins={w0} p1wins={w1} ties={g-w0-w1}')
for lbl,e in errors[:12]:
    print('ERR:',lbl); print(e[:700])
