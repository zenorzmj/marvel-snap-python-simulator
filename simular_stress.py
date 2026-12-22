"""Stress sim: 500 games + invariant checks. Writes RELATORIO_INCONSISTENCIAS.txt"""
import random, sys, traceback, os, json
from collections import Counter, defaultdict

import cpu
from cartas import BARALHOS, CATALOGO, RARIDADE
from efeitos import Jogo, Carta
from raridade import NOMES
import simular, json, os

# Load custom decks so simulations use ALL available decks (including custom_decks.json)
_CUSTOM = os.path.join(os.path.dirname(__file__) or ".", "custom_decks.json")
if os.path.isfile(_CUSTOM):
    try:
        _data = json.load(open(_CUSTOM, encoding="utf-8"))
        for _name, _cards in _data.items():
            if isinstance(_cards, list) and len(_cards) == 12:
                _valid = [c for c in _cards if c in CATALOGO]
                if len(_valid) == 12:
                    BARALHOS[_name] = _valid
    except Exception:
        pass

BUGS = []  # (desc, file, line, detail)

def log_bug(desc, file, line, detail=""):
    BUGS.append({"desc": desc, "file": file, "line": line, "detail": str(detail)[:300]})

def deep_invariants(jogo, ctx=""):
    errs = []
    # 1) no object duplicated across all containers
    seen = {}
    def mark(c, where):
        k = id(c)
        if k in seen:
            errs.append(f"DUP_OBJ {c.nome} in {where} and {seen[k]}")
        else:
            seen[k] = where
    for p in (0,1):
        lado = jogo.lados[p]
        for idx,c in enumerate(lado.deck): mark(c, f"p{p}.deck[{idx}]")
        for idx,c in enumerate(lado.mao): mark(c, f"p{p}.mao[{idx}]")
        for idx,c in enumerate(lado.mortas): mark(c, f"p{p}.mortas[{idx}]")
        for idx,c in enumerate(lado.banidas): mark(c, f"p{p}.banidas[{idx}]")
        if len(lado.mao) > 7:
            errs.append(f"HAND_OVERFLOW p{p} has {len(lado.mao)} cards")
        if lado.extra < -50 or lado.extra > 50:
            errs.append(f"EXTRA_WEIRD p{p} extra={lado.extra}")
        if lado.forja < 0 or lado.forja > 100:
            errs.append(f"FORJA_WEIRD p{p} forja={lado.forja}")
    for i,f in enumerate(jogo.frentes):
        for p in (0,1):
            for j,c in enumerate(f.cartas[p]):
                mark(c, f"lane{i}.p{p}[{j}]")
                # card stat sanity
                if not isinstance(c.custo, int):
                    errs.append(f"COST_TYPE {c.nome} custo={c.custo!r}")
                if c.custo < 0 or c.custo > 20:
                    errs.append(f"COST_RANGE {c.nome} custo={c.custo}")
                if c.base < -50 or c.base > 200:
                    errs.append(f"BASE_RANGE {c.nome} base={c.base}")
                if c.bonus < -500 or c.bonus > 500:
                    errs.append(f"BONUS_RANGE {c.nome} bonus={c.bonus}")
        if f.tipo == "destruida":
            if f.cartas[0] or f.cartas[1]:
                errs.append(f"DESTROYED_NOT_EMPTY lane{i} has {len(f.cartas[0])}/{len(f.cartas[1])}")
        else:
            for p in (0,1):
                lim = 2 if f.tipo == "ruinas" else 4
                # some locations have custom limits but engine uses limite(); check via jogo
                lim2 = jogo.limite(i)
                if len(f.cartas[p]) > max(4, lim2):
                    errs.append(f"LANE_OVERFLOW lane{i}({f.nome}/{f.tipo}) p{p} has {len(f.cartas[p])} lim={lim2}")
    # 3) turn sanity
    if jogo.turno < 0 or jogo.turno > 20:
        errs.append(f"TURN_WEIRD {jogo.turno}")
    # 4) destroyed count non-negative
    if jogo.destruidas < 0:
        errs.append(f"DESTRUIDAS_NEG {jogo.destruidas}")
    # 5) no card appears in both hand and board etc (covered by seen), but also check name? no, copies exist
    # 6) forca method should not crash
    for i,f in enumerate(jogo.frentes):
        for p in (0,1):
            for c in f.cartas[p]:
                try:
                    v = jogo.forca(c,i,p)
                    if v != v or abs(v) > 100000:  # NaN or insane
                        errs.append(f"POWER_WEIRD {c.nome} power={v} at lane{i}")
                except Exception as ex:
                    errs.append(f"POWER_CRASH {c.nome}: {ex}")
    # 7) total should not crash
    for i in range(3):
        for p in (0,1):
            try:
                t = jogo.total(i,p)
                if t != t or abs(t) > 100000:
                    errs.append(f"TOTAL_WEIRD lane{i} p{p} total={t}")
            except Exception as ex:
                errs.append(f"TOTAL_CRASH lane{i} p{p}: {ex}")
    # 8) placar should not crash
    try:
        jogo.placar()
    except Exception as ex:
        errs.append(f"PLACAR_CRASH: {ex}")
    return [f"{ctx}{e}" for e in errs]

def partida_instrumentada(deck0, deck1, n0, n1, seed):
    random.seed(seed)
    jogo = Jogo(deck0, deck1, seed)
    errs = []
    seen_ids = set()
    try:
        errs += deep_invariants(jogo, f"init:")
        while jogo.turno < jogo.ultimo:
            energia = jogo.novo_turno()
            # energy sanity
            for p in (0,1):
                if energia[p] < 0 or energia[p] > 30:
                    errs.append(f"turn{jogo.turno}:ENERGY_WEIRD p{p} e={energia[p]}")
            cpu.mover_cartas(jogo, 0, n0)
            cpu.mover_cartas(jogo, 1, n1)
            plano0 = cpu.planejar(jogo, 0, energia[0], n0)
            jog0 = [(jogo.lados[0].mao[x], i) for x, i in plano0]
            plano1 = cpu.planejar(jogo, 1, energia[1], n1)
            jog1 = [(jogo.lados[1].mao[x], i) for x, i in plano1]
            # validate plans (indices in range, no dupes, affordable, playable)
            for p, plano, energia_p in ((0,plano0,energia[0]),(1,plano1,energia[1])):
                idxs = [x for x,_ in plano]
                if len(idxs) != len(set(idxs)):
                    errs.append(f"turn{jogo.turno}:PLAN_DUP_IDX p{p} {plano}")
                mao = jogo.lados[p].mao
                for x,i in plano:
                    if x < 0 or x >= len(mao):
                        errs.append(f"turn{jogo.turno}:PLAN_BAD_IDX p{p} idx={x} len={len(mao)}")
                # cost check (using effective cost at planning time)
                total_cost = 0
                for x,i in plano:
                    if 0 <= x < len(mao):
                        total_cost += jogo.custo_efetivo(mao[x], p)
                if total_cost > energia_p:
                    errs.append(f"turn{jogo.turno}:PLAN_OVER_ENERGY p{p} cost={total_cost} energy={energia_p} plan={[(mao[x].nome,mao[x].custo,i) for x,i in plano if 0<=x<len(mao)]}")
            for p, jogadas in ((0, jog0), (1, jog1)):
                for c, _ in jogadas:
                    if c in jogo.lados[p].mao:
                        jogo.lados[p].mao.remove(c)
                    else:
                        errs.append(f"turn{jogo.turno}:PLAY_NOT_IN_HAND p{p} {c.nome}")
            jogo.revelar_jogadas(jog0, jog1)
            jogo.fim_turno([0, 0])
            errs += deep_invariants(jogo, f"turn{jogo.turno}:")
            if len(errs) > 20:
                break
        venc, a, b = jogo.placar()
        return dict(venc=venc, lanes=[a,b], turnos=jogo.ultimo, turn_reached=jogo.turno,
                    deck0=deck0, deck1=deck1, erros=errs[:30],
                    total_cards=sum(len(jogo.lados[p].deck)+len(jogo.lados[p].mao)+len(jogo.lados[p].mortas)+len(jogo.lados[p].banidas)+sum(len(f.cartas[p]) for f in jogo.frentes) for p in (0,1)))
    except Exception as ex:
        tb = traceback.format_exc(limit=3)
        errs.append(f"CRASH: {ex} :: {tb}")
        return dict(venc=None, lanes=[0,0], turnos=getattr(jogo,'ultimo',6), turn_reached=getattr(jogo,'turno',-1),
                    deck0=deck0, deck1=deck1, erros=errs[:30], total_cards=-1)

def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 20261231
    rng = random.Random(seed0)
    results = []
    errors_total = 0
    error_kinds = Counter()
    crashes = 0
    win_by_deck = Counter()
    games_by_deck = Counter()
    turns_list = []

    names = list(BARALHOS)
    # mix: random decks + premade matchups
    for k in range(N):
        mode = k % 3
        if mode == 0:
            d0 = simular.baralho_aleatorio(rng); d1 = simular.baralho_aleatorio(rng)
            n0,n1 = 2,2
            tag = 'random'
        elif mode == 1:
            a,b = rng.sample(names,2)
            d0,d1 = BARALHOS[a], BARALHOS[b]
            n0,n1 = 2,2
            tag = f'premade:{a}vs{b}'
        else:
            d0 = simular.baralho_aleatorio(rng); d1 = simular.baralho_aleatorio(rng)
            n0,n1 = rng.choice([1,2,3]), rng.choice([1,2,3])
            tag = f'levels:{n0}v{n1}'
        r = partida_instrumentada(d0,d1,n0,n1, seed0*100000+k)
        r['tag']=tag
        results.append(r)
        if r['erros']:
            errors_total += 1
            for e in r['erros']:
                kind = e.split()[0].split(':')[-1]
                # normalize
                for prefix in ['DUP_OBJ','HAND_OVERFLOW','LANE_OVERFLOW','DESTROYED_NOT_EMPTY','COST_','BASE_','BONUS_','POWER_','TOTAL_','PLACAR_','TURN_','DESTRUIDAS_','ENERGY_WEIRD','PLAN_','PLAY_NOT_IN_HAND','EXTRA_WEIRD','FORJA_WEIRD','CRASH']:
                    if prefix in kind or prefix in e:
                        error_kinds[prefix.rstrip('_')] += 1
                        break
                else:
                    error_kinds['OTHER'] += 1
        if any('CRASH' in e for e in r['erros']):
            crashes += 1
        turns_list.append(r['turn_reached'])
        # premade stats
        if tag.startswith('premade:'):
            m = tag.split(':',1)[1]
            a,b = m.split('vs')
            games_by_deck[a]+=1; games_by_deck[b]+=1
            if r['venc']==0: win_by_deck[a]+=1
            elif r['venc']==1: win_by_deck[b]+=1
            else: win_by_deck[a]+=0.5; win_by_deck[b]+=0.5

    # collect unique error examples
    examples = {}
    for r in results:
        for e in r['erros']:
            key = e.split(':')[-1].split()[0] if ':' in e else e.split()[0]
            if key not in examples:
                examples[key] = {'msg':e,'tag':r['tag'],'turn':r['turn_reached']}

    lines = []
    w = lines.append
    w(f"THREE FRONTS - RELATORIO INCONSISTENCIAS")
    w(f"Partidas: {N} (seed {seed0})")
    w(f"Partidas com violacoes: {errors_total}/{N}")
    w(f"Crashes: {crashes}")
    w("")
    w("== VIOLACOES POR TIPO ==")
    for k,v in error_kinds.most_common():
        w(f"  {k}: {v}")
    if not error_kinds:
        w("  (nenhuma)")
    w("")
    w("== EXEMPLOS ==")
    for k,v in list(examples.items())[:25]:
        w(f"  [{k}] {v['msg']}")
        w(f"       contexto: {v['tag']} turno={v['turn']}")
    w("")
    w("== BALANCEAMENTO (premade, amostra do stress) ==")
    for d in names:
        g = games_by_deck.get(d,0)
        if g:
            w(f"  {d:12s} winrate {win_by_deck[d]/g:.1%} ({g} jogos)")
    w("")
    w("== DURACAO ==")
    if turns_list:
        w(f"  turnos medios (alcancados): {sum(turns_list)/len(turns_list):.2f}")
        w(f"  min/max: {min(turns_list)}/{max(turns_list)}")
        dist = Counter(turns_list)
        w(f"  distribuicao: {dict(sorted(dist.items()))}")
    w("")
    w("== BUGS DE LOGICA ENCONTRADOS ==")
    # manual analysis slots filled below
    if BUGS:
        for b in BUGS:
            w(f"- {b['desc']} | {b['file']}:{b['line']} | {b['detail']}")
    else:
        w("  (ver secao VIOLACOES/EXEMPLOS; bugs confirmados listados apos correcao)")
    w("")
    w("== NOTAS ==")
    w("  Invariantes checadas por turno: sem duplicata de objeto, mao<=7, lane<=limite,")
    w("  lane destruida vazia, turno/energia em faixa, stats numericos, forca/total/placar sem crash.")

    report = "\n".join(lines)
    out = os.path.join(os.path.dirname(__file__), "RELATORIO_INCONSISTENCIAS.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    # also save raw summary
    with open(os.path.join(os.path.dirname(__file__), "_stress_summary.json"), "w", encoding="utf-8") as f:
        json.dump({"N":N,"errors":errors_total,"crashes":crashes,"kinds":dict(error_kinds)}, f)

if __name__ == "__main__":
    main()
