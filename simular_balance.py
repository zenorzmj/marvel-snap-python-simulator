"""Focused balance sim: Discard vs Destroy and Move vs Control.
Run: python simular_balance.py [n] [seed]
"""
import random, json, sys, os
from collections import Counter, defaultdict

import cpu
from cartas import BARALHOS, CATALOGO
import json, os
_CUSTOM = os.path.join(os.path.dirname(__file__) or ".", "custom_decks.json")
if os.path.isfile(_CUSTOM):
    try:
        _data = json.load(open(_CUSTOM, encoding="utf-8"))
        for _name, _cards in _data.items():
            if isinstance(_cards, list) and len(_cards) == 12 and all(c in CATALOGO for c in _cards):
                BARALHOS[_name] = _cards
    except Exception:
        pass
from efeitos import Jogo

PAIRINGS = [("Discard","Destroy"), ("Move","Control")]

def play_game(deck0_name, deck1_name, n0, n1, seed):
    d0, d1 = BARALHOS[deck0_name], BARALHOS[deck1_name]
    random.seed(seed)
    j = Jogo(d0, d1, seed)
    # stats
    power_by_turn = []  # (turn, p0_total, p1_total)
    unspent = [0,0]
    played = [Counter(), Counter()]
    turn_win = None
    while j.turno < j.ultimo:
        energia = j.novo_turno()
        cpu.mover_cartas(j,0,n0); cpu.mover_cartas(j,1,n1)
        p0 = cpu.planejar(j,0,energia[0],n0)
        jog0=[(j.lados[0].mao[x],i) for x,i in p0]
        p1 = cpu.planejar(j,1,energia[1],n1)
        jog1=[(j.lados[1].mao[x],i) for x,i in p1]
        for p,jogadas in ((0,jog0),(1,jog1)):
            for c,_ in jogadas:
                played[p][c.nome]+=1
                if c in j.lados[p].mao: j.lados[p].mao.remove(c)
        spent0 = sum(j.custo_efetivo(c,0) for c,_ in jog0)  # approx
        spent1 = sum(j.custo_efetivo(c,1) for c,_ in jog1)
        # better: use actual cost at play? but we removed; use base custo as fallback
        unspent[0] += max(0, energia[0]-spent0)
        unspent[1] += max(0, energia[1]-spent1)
        j.revelar_jogadas(jog0, jog1)
        j.fim_turno([0, 0])
        p0tot = sum(j.total(i,0) for i in range(3))
        p1tot = sum(j.total(i,1) for i in range(3))
        power_by_turn.append((j.turno, p0tot, p1tot))
    venc,a,b = j.placar()
    # "turn of victory" proxy: first turn where winner was ahead at end and stayed? use final turn reached
    return {
        "venc": venc, "lanes":[a,b], "turns": j.turno,
        "power_by_turn": power_by_turn,
        "unspent": unspent,
        "played":[dict(played[0]), dict(played[1])],
        "final_power":[sum(j.total(i,0) for i in range(3)), sum(j.total(i,1) for i in range(3))],
        "decks":[deck0_name, deck1_name],
    }

def avg(xs): return sum(xs)/len(xs) if xs else 0

def run_pair(a,b,n,seed0):
    games=[]
    for k in range(n):
        # alternate sides
        if k%2==0:
            r=play_game(a,b,2,2,seed0*1000+k); r["side"]=(a,b)
        else:
            r=play_game(b,a,2,2,seed0*1000+k); r["side"]=(b,a)
            # normalize to a,b perspective
        games.append(r)
    return games

def summarize_pair(a,b,games):
    # normalize so perspective is a vs b
    wins={a:0,b:0,"tie":0}
    turn_wins=[]
    per_turn=defaultdict(lambda:[[],[]]) # turn -> powers for a,b
    unspent={a:[],b:[]}
    played={a:Counter(), b:Counter()}
    final={a:[],b:[]}
    lane_wins={a:0,b:0}
    for r in games:
        d0,d1=r["decks"]
        # map indices to names
        for idx,name in ((0,d0),(1,d1)):
            other = d1 if idx==0 else d0
        # winner
        if r["venc"] is None: wins["tie"]+=1
        else: wins[r["decks"][r["venc"]]]+=1
        # turn of decisive lead? find first turn from end where leader matches final winner
        # simpler: record turn when winner first took lead that held to end
        winner_name = None if r["venc"] is None else r["decks"][r["venc"]]
        if winner_name:
            lead_turn=r["turns"]
            # find last turn where winner was NOT leading
            last_not_lead=0
            for t,p0,p1 in r["power_by_turn"]:
                lead = (p0-p1) if d0==winner_name else (p1-p0)
                if lead<=0: last_not_lead=t
            turn_wins.append((winner_name, last_not_lead+1 if last_not_lead < r["turns"] else r["turns"]))
        else:
            turn_wins.append((None, r["turns"]))
        for t,p0,p1 in r["power_by_turn"]:
            per_turn[t][0].append((d0,p0)); per_turn[t][1].append((d1,p1))
        unspent[d0].append(r["unspent"][0]); unspent[d1].append(r["unspent"][1])
        for name,cnt in r["played"][0].items(): played[d0][name]+=cnt
        for name,cnt in r["played"][1].items(): played[d1][name]+=cnt
        final[d0].append(r["final_power"][0]); final[d1].append(r["final_power"][1])
        # lane wins
        la,lb = r["lanes"] # for d0,d1
        lane_wins[d0]+=la; lane_wins[d1]+=lb
    # per-turn avg power for a and b
    turn_rows=[]
    for t in sorted(per_turn.keys()):
        vals_a=[p for name,p in per_turn[t][0] if name==a] + [p for name,p in per_turn[t][1] if name==a]
        vals_b=[p for name,p in per_turn[t][0] if name==b] + [p for name,p in per_turn[t][1] if name==b]
        turn_rows.append((t, avg(vals_a), avg(vals_b)))
    win_turns_a=[tw for wname,tw in turn_wins if wname==a]
    win_turns_b=[tw for wname,tw in turn_wins if wname==b]
    return {
        "pair":(a,b), "n":len(games), "wins":wins,
        "winrate_a": wins[a]/len(games), "winrate_b": wins[b]/len(games),
        "tie": wins["tie"]/len(games),
        "avg_final_power":{a:avg(final[a]), b:avg(final[b])},
        "avg_unspent":{a:avg(unspent[a]), b:avg(unspent[b])},
        "avg_turn_win":{a:avg(win_turns_a), b:avg(win_turns_b)},
        "turn_rows":turn_rows,
        "most_played":{a:played[a].most_common(8), b:played[b].most_common(8)},
        "lane_wins":lane_wins,
    }

def report(all_summaries):
    L=[]; w=L.append
    w("THREE FRONTS - RELATORIO DE BALANCEAMENTO (FOCADO)")
    w("Simulacao focada: 200 partidas por pareamento (lados alternados, bot nivel 2)")
    w("")
    for s in all_summaries:
        a,b=s["pair"]
        w("="*72)
        w(f"{a} vs {b}  (N={s['n']})")
        w(f"Winrate: {a} {s['winrate_a']:.1%} | {b} {s['winrate_b']:.1%} | empate {s['tie']:.1%}")
        w(f"Power total final medio: {a} {s['avg_final_power'][a]:.2f} | {b} {s['avg_final_power'][b]:.2f}")
        w(f"Lane-wins acumuladas: {a} {s['lane_wins'][a]} | {b} {s['lane_wins'][b]}")
        w(f"Turno medio de vitoria (1o turno de vantagem mantida): {a} {s['avg_turn_win'][a]:.2f} | {b} {s['avg_turn_win'][b]:.2f}")
        w(f"Energia nao gasta media (soma no jogo): {a} {s['avg_unspent'][a]:.2f} | {b} {s['avg_unspent'][b]:.2f}")
        w("")
        w("Power total medio por turno (fim do turno):")
        w(f"  Turno | {a:>10} | {b:>10} | delta({a[0]}-{b[0]})")
        for t,pa,pb in s["turn_rows"]:
            w(f"  {t:>5} | {pa:10.2f} | {pb:10.2f} | {pa-pb:+.2f}")
        w("")
        w(f"Cartas mais jogadas - {a}:")
        for name,cnt in s["most_played"][a]:
            c=CATALOGO[name]; w(f"  {name:20s} x{cnt:<4} (C={c['custo']} P={c['forca']} {c['efeito'] or '-'})")
        w(f"Cartas mais jogadas - {b}:")
        for name,cnt in s["most_played"][b]:
            c=CATALOGO[name]; w(f"  {name:20s} x{cnt:<4} (C={c['custo']} P={c['forca']} {c['efeito'] or '-'})")
        w("")
    # diagnosis / suggestions
    w("="*72)
    w("DIAGNOSTICO E SUGESTOES (NAO APLICADAS)")
    w("")
    w("[Discard vs Destroy]")
    w("- Discard tem motor de valor composto: Swarm (1/3) + Hellcow/Sword/Blade/MODOK geram descarte repetido;")
    w("  Morbius escala +2 por descarte (Ongoing global) e Swarm retorna 2 copias custo 0 -> avalanche de corpo + buff.")
    w("- Apocalypse (6/10, volta +4 ao descartar) e Hela (revive descartadas) criam teto alto no T6; Dracula rouba fim de jogo.")
    w("- Destroy tem stats base muito baixos (soma 36 vs 56) e depende de setup (Bucky->Winter Soldier, Deadpool/X-23 loop) que o bot/fluxo nao maximiza; ")
    w("  Carnage/Venom/Deathlok comem seus proprios recursos (anti-sinergia com cartas fracas) e Killmonger mata seus 1-drops (Nova/X-23/Deadpool) sem payoff imediato.")
    w("- Sugestoes (conservadoras): (a) +1~2 Power base em Carnage/Venom/Nova ou Bucky; (b) Killmonger nao destruir aliados (ou dar buff ao destruir);")
    w("  (c) reduzir teto de Swarm (1 copia em vez de 2) OU Morbius +1 por descarte; (d) Apocalypse volta com +2 (nao +4). Testar via sim.")
    w("")
    w("[Move vs Control]")
    w("- Move tem curva barata (avgC 2.50) e sinergia direta: Human Torch dobra ao mover, Vulture +6, Dagger escala, Multiple Man clona,")
    w("  Heimdall move massa no T6; baixo custo = menos energia nao gasta e mais corpo em board cedo.")
    w("- Control tem stats altos mas efeitos reativos/situacionais: Shang-Chi so pune 10+, Enchantress/Rogue dependem de Ongoing inimigo,")
    w("  Leech atinge mao (pouco impacto em board imediato), Cosmo bloqueia On Reveal (inofensivo vs Move). Custo medio 3.50 -> curva mais lenta.")
    w("- Sugestoes: (a) dar +1~2 Power a Rogue/Shadow King/Scarlet Witch; (b) Leech dar -1 Power ou afetar tambem board;")
    w("  (c) Cosmo ganhar +2 Power ou aura; (d) mover Human Torch/Vulture um degrau de custo/power para reduzir explosao (ex.: Vulture +5 em vez de +6) - avaliar com sim.")
    w("")
    w("OBS: numeros acima sao de bots nivel 2 (sem leitura de mao). Desbalanceamento reflete sinergia intrinseca + curva, nao so bug de regra.")
    return "\n".join(L)

def main():
    n = int(sys.argv[1]) if len(sys.argv)>1 else 200
    seed0 = int(sys.argv[2]) if len(sys.argv)>2 else 20261231
    summaries=[]
    for a,b in PAIRINGS:
        games = run_pair(a,b,n,seed0)
        summaries.append(summarize_pair(a,b,games))
    txt = report(summaries)
    out = os.path.join(os.path.dirname(__file__), "RELATORIO_BALANCEAMENTO.txt")
    with open(out,"w",encoding="utf-8") as f: f.write(txt)
    print(txt)
    print(f"\n[written] {out}")

if __name__=="__main__":
    main()
