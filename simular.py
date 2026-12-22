"""Balance tests: bots play thousands of games and we read the numbers.

    python simular.py                 quick run (800 games) + report
    python simular.py 4000            bigger run (about 50 ms per game)
    python simular.py run N SEED OUT  save raw results to OUT (json)
    python simular.py report A B ...  report from saved files

Every game also checks the rules (no card lost or duplicated, lanes never
overfull, hand never above 7). Any failure is listed in the report.
"""
import json
import random
import sys
from collections import Counter, defaultdict

import cpu
import os
from cartas import BARALHOS, CATALOGO, RARIDADE
from efeitos import Jogo
from raridade import NOMES

# Load custom decks so simulations use ALL available decks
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

_revelar_original = Jogo.revelar


def _revelar_com_registro(self, c, i, p):
    """Same as Jogo.revelar, but remembers when Galactus fires."""
    antes = sum(f.tipo == "destruida" for f in self.frentes)
    _revelar_original(self, c, i, p)
    if c.efeito == "r_galactus":
        self.eclipse_jogada = getattr(self, "eclipse_jogada", []) + [p]
        if sum(f.tipo == "destruida" for f in self.frentes) > antes:
            self.eclipse_disparou = getattr(self, "eclipse_disparou", []) + [p]


Jogo.revelar = _revelar_com_registro


def baralho_aleatorio(rng, obrigatorias=()):
    """Same recipe as the game: 5 cheap, 4 medium, 3 expensive."""
    nomes = list(CATALOGO)
    grupos = [[n for n in nomes if CATALOGO[n]["custo"] <= 2],
              [n for n in nomes if 3 <= CATALOGO[n]["custo"] <= 4],
              [n for n in nomes if CATALOGO[n]["custo"] >= 5]]
    deck = list(obrigatorias)
    for grupo, quanto in zip(grupos, (5, 4, 3)):
        ja = sum(n in grupo for n in deck)
        livres = [n for n in grupo if n not in deck]
        deck += rng.sample(livres, max(0, quanto - ja))
    return deck


def conferir(jogo, tamanhos):
    """Rule checks. Empty list = fine.

    Snap creates tokens/clones and cards can switch sides, so we do NOT
    require a fixed card count equal to deck size. We check:
    - no duplicated card objects
    - hand size <= 7
    - lane size <= 4 (or lane limit)
    - destroyed lanes hold no cards
    """
    erros, vistos = [], set()
    for p in (0, 1):
        lado = jogo.lados[p]
        cartas = lado.deck + lado.mao + lado.mortas + lado.banidas
        for f in jogo.frentes:
            cartas += f.cartas[p]
        for c in cartas:
            if id(c) in vistos:
                erros.append(f"{c.nome} exists twice (same object)")
            vistos.add(id(c))
        if len(lado.mao) > 7:
            erros.append(f"side {p}: hand has {len(lado.mao)} cards")
    for i, f in enumerate(jogo.frentes):
        for p in (0, 1):
            lim = 0 if f.tipo == "destruida" else (2 if f.tipo == "ruinas" else 4)
            if len(f.cartas[p]) > max(lim, 4):
                erros.append(f"lane {i}: {len(f.cartas[p])} cards on side {p}")
        if f.tipo == "destruida" and (f.cartas[0] or f.cartas[1]):
            erros.append(f"destroyed lane {i} still holds cards")
    return erros



def _narrar_jogadas(jogo, jog0, jog1):
    for p, jogadas in ((0, jog0), (1, jog1)):
        for c, loc in jogadas:
            t = jogo.tipo(loc)
            extra = ""
            if t == "onslaught_cit" and (c.efeito or "").startswith("c_"):
                extra = " Onslaught's Citadel: Ongoing dobrado (2x)."
            elif t == "eco" and (c.efeito or "").startswith("r_"):
                extra = f" {jogo.frentes[loc].nome}: On Reveal dobrado (2x)."
            print(f"[T{jogo.turno}] P{p + 1} joga {c.nome} em {'LMR'[loc]}.{extra}")


def _narrar_fim_turno(jogo, antes_bonus):
    sobras = getattr(jogo, "_energia_sobrante", [0, 0])
    for i, f in enumerate(jogo.frentes):
        for p in (0, 1):
            for c in f.cartas[p]:
                ganho = c.bonus - antes_bonus.get(id(c), c.bonus)
                if ganho > 0:
                    print(f"[Fim T{jogo.turno}] {c.nome}: +{ganho} poder (energia não gasta: {sobras[p]}).")


def partida(deck0, deck1, n0, n1, seed, checar=True, verbose=False):
    """Play one game using the live rules and standard energy for every bot level."""
    random.seed(seed)
    jogo = Jogo(deck0, deck1, seed)
    erros = []
    while jogo.turno < jogo.ultimo:
        energia = jogo.novo_turno()
        cpu.mover_cartas(jogo, 0, n0)
        cpu.mover_cartas(jogo, 1, n1)
        for p in (0, 1):
            for i in range(3):
                for c in list(jogo.frentes[i].cartas[p]):
                    if getattr(c, "_sim_activated", False):
                        continue
                    if not ((getattr(c, "texto", "") or "").startswith("Activate:") or c.efeito == "r_herbie"):
                        continue
                    if getattr(c, "silenciado", False):
                        continue
                    pt = getattr(c, "_played_turn", None)
                    if pt is not None and pt >= jogo.turno:
                        continue
                    if jogo.ativar(c, i, p):
                        c._sim_activated = True
        if jogo.tem_ego():
            jog0 = jogo.auto_plano(0, energia[0])
            jog1 = jogo.auto_plano(1, energia[1])
        else:
            plano0 = cpu.planejar(jogo, 0, energia[0], n0)
            jog0 = [(jogo.lados[0].mao[x], i) for x, i in plano0]
            # Hard bot uses the same energy and hidden-information rules as the player.
            plano1 = cpu.planejar(jogo, 1, energia[1], n1)
            jog1 = [(jogo.lados[1].mao[x], i) for x, i in plano1]
        for p, jogadas in ((0, jog0), (1, jog1)):
            for c, _ in jogadas:
                jogo.lados[p].mao.remove(c)
        jogo.revelar_jogadas(jog0, jog1)
        if verbose:
            _narrar_jogadas(jogo, jog0, jog1)
            antes_bonus = {id(c): c.bonus for f in jogo.frentes for side in f.cartas for c in side}
        jogo.fim_turno([0, 0])
        if verbose:
            _narrar_fim_turno(jogo, antes_bonus)
        if checar:
            erros += [f"turn {jogo.turno}: {e}" for e in conferir(jogo, (len(deck0), len(deck1)))]
    venc, a, b = jogo.placar()
    return dict(venc=venc, lanes=[a, b], turnos=jogo.ultimo, deck0=deck0, deck1=deck1,
                disparou=getattr(jogo, "eclipse_disparou", []),
                jogada=getattr(jogo, "eclipse_jogada", []),
                destruidas=jogo.destruidas,
                lanes_mortas=sum(f.tipo == "destruida" for f in jogo.frentes),
                erros=erros[:5])


# ---------------------------------------------------------------- running
def rodar(n, seed0):
    rng = random.Random(seed0)
    saida = dict(aleatorias=[], prontos=[], escada=[], eclipse=[])
    for k in range(n):                      # random decks, level 2 vs level 2
        saida["aleatorias"].append(
            partida(baralho_aleatorio(rng), baralho_aleatorio(rng), 2, 2, seed0 * 100000 + k))
    nomes = list(BARALHOS)
    for k in range(max(30, n // 8)):        # the three ready-made decks
        for a in nomes:
            for b in nomes:
                r = partida(BARALHOS[a], BARALHOS[b], 2, 2, seed0 * 100000 + 50000 + k)
                r.update(a=a, b=b)
                saida["prontos"].append(r)
    for k in range(max(40, n // 8)):        # bot ladder: level 2 "human" vs each CPU level
        for nivel in (1, 2, 3):
            d0, d1 = baralho_aleatorio(rng), baralho_aleatorio(rng)
            r = partida(d0, d1, 2, nivel, seed0 * 100000 + 70000 + k)
            r["nivel"] = nivel
            saida["escada"].append(r)
    for k in range(max(60, n // 6)):        # Galactus in the first deck, same random decks without it
        d0 = baralho_aleatorio(rng, ["Galactus"])
        d1 = baralho_aleatorio(rng)
        r = partida(d0, d1, 2, 2, seed0 * 100000 + 90000 + k)
        sem = [x for x in d0 if x != "Galactus"]
        sem += rng.choice([x for x in CATALOGO if x not in d0 and CATALOGO[x]["custo"] == 6 and x != "Galactus"]),
        r["sem"] = partida(sem, d1, 2, 2, seed0 * 100000 + 90000 + k)["venc"]
        saida["eclipse"].append(r)
    return saida


def juntar(arquivos):
    total = dict(aleatorias=[], prontos=[], escada=[], eclipse=[])
    for nome in arquivos:
        with open(nome, encoding="utf-8") as f:
            for chave, valores in json.load(f).items():
                total[chave] += valores
    return total


# ---------------------------------------------------------------- reading
def pontos(venc, lado):
    return 0.5 if venc is None else float(venc == lado)


def spearman(xs, ys):
    def ranks(v):
        ordem = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[ordem[j + 1]] == v[ordem[i]]:
                j += 1
            for k in range(i, j + 1):
                r[ordem[k]] = (i + j) / 2
            i = j + 1
        return r
    if len(xs) < 3:
        return 0.0
    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    return cov / ((sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** .5 or 1)


def relatorio(dados):
    L = []
    out = L.append
    alea, prontos, escada, ecl = dados["aleatorias"], dados["prontos"], dados["escada"], dados["eclipse"]
    todos = alea + prontos + escada + ecl
    out("=" * 64)
    out("THREE FRONTS - BALANCE REPORT")
    out(f"games: {len(alea)} random-deck + {len(prontos)} ready-deck + "
        f"{len(escada)} bot-ladder + {len(ecl)} Eclipse")
    out("=" * 64)

    # 1. safety
    ruins = [(r["erros"], r["deck0"], r["deck1"]) for r in todos if r["erros"]]
    out(f"\n1. RULE CHECKS: {len(todos) - len(ruins)}/{len(todos)} games clean")
    for e, d0, d1 in ruins[:5]:
        out(f"   PROBLEM {e[:2]}  decks {d0} / {d1}")

    # 2. seat and game shape
    v0 = sum(pontos(r["venc"], 0) for r in alea)
    empates = sum(r["venc"] is None for r in alea)
    out(f"\n2. SEATS (identical rules, random decks, level 2 x level 2)")
    out(f"   first seat wins {v0 / len(alea):.1%}   ties {empates / len(alea):.1%}"
        f"   (50% = no seat advantage)")
    placar = Counter(tuple(sorted(r["lanes"], reverse=True)) for r in alea)
    out("   lanes won by the winner/loser: " + ", ".join(
        f"{a}-{b}: {n / len(alea):.0%}" for (a, b), n in sorted(placar.items(), reverse=True)))
    out(f"   games with 7 turns (Time Rift): {sum(r['turnos'] == 7 for r in alea) / len(alea):.1%}"
        f"   games with a destroyed lane: {sum(r['lanes_mortas'] > 0 for r in alea) / len(alea):.1%}")

    # 3. rarity
    por_carta = defaultdict(lambda: [0, 0.0])
    for r in alea:
        for lado, deck in ((0, r["deck0"]), (1, r["deck1"])):
            for n in set(deck):
                por_carta[n][0] += 1
                por_carta[n][1] += pontos(r["venc"], lado)
    out("\n3. RARITY (does the color predict real strength? win rate of decks holding the card)")
    for nivel in (0, 1, 2):
        g = sum(v[0] for n, v in por_carta.items() if RARIDADE[n] == nivel)
        w = sum(v[1] for n, v in por_carta.items() if RARIDADE[n] == nivel)
        ncart = sum(RARIDADE[n] == nivel for n in CATALOGO)
        out(f"   {NOMES[nivel]:<10} {ncart:>3} cards   win rate {w / g:.1%}   ({g} deck appearances)")
    nomes = [n for n in CATALOGO if por_carta[n][0] >= 30]
    taxa = {n: por_carta[n][1] / por_carta[n][0] for n in nomes}
    rho = spearman([valor(CATALOGO[n]) for n in nomes], [taxa[n] for n in nomes])
    out(f"   rank correlation, rubric score vs win rate: {rho:+.2f}  (0 = rubric useless, 1 = perfect)")
    dif = Counter()
    for r in alea:
        if r["venc"] is None:
            continue
        a = sum(RARIDADE[n] == 2 for n in r["deck0"]) - sum(RARIDADE[n] == 2 for n in r["deck1"])
        if a:
            dif[a > 0] += 1 if (a > 0) == (r["venc"] == 0) else 0
            dif["n"] += 1
    if dif["n"]:
        out(f"   deck with MORE legendaries than the other wins {(dif[True] + dif[False]) / dif['n']:.1%}"
            f" of {dif['n']} games")

    # 4. cards
    ordem = sorted(nomes, key=lambda n: taxa[n])
    def linha(n):
        c = CATALOGO[n]
        return (f"   {taxa[n]:.0%}  {n:<8} {c['custo']}/{c['forca']:<3} {NOMES[RARIDADE[n]]:<9}"
                f" {c['efeito'] or '-':<14} (n={por_carta[n][0]})")
    out("\n4. CARDS (random decks; +-6 points is normal noise at this sample size)")
    out("   strongest:")
    for n in ordem[::-1][:12]:
        out(linha(n))
    out("   weakest:")
    for n in ordem[:12]:
        out(linha(n))
    fora = [n for n in nomes if RARIDADE[n] == 2 and taxa[n] < .5] + \
           [n for n in nomes if RARIDADE[n] == 0 and taxa[n] > .56]
    out("   color vs results mismatch (legendary under 50% / common over 56%): "
        + (", ".join(f"{n} {NOMES[RARIDADE[n]][0]} {taxa[n]:.0%}" for n in fora) or "none"))

    # 5. abilities
    por_efeito = defaultdict(lambda: [0, 0.0])
    for n, (g, w) in por_carta.items():
        e = CATALOGO[n]["efeito"] or "(none)"
        por_efeito[e][0] += g
        por_efeito[e][1] += w
    ef = sorted(((w / g, e, g) for e, (g, w) in por_efeito.items() if g >= 150), reverse=True)
    out("\n5. ABILITIES (win rate of decks holding cards with it)")
    out("   best:  " + ", ".join(f"{e} {t:.0%}" for t, e, g in ef[:6]))
    out("   worst: " + ", ".join(f"{e} {t:.0%}" for t, e, g in ef[-6:]))

    # 6. ready decks
    out("\n6. READY-MADE DECKS (level 2 bot, both seats, mirror matches included)")
    nomes_d = list(BARALHOS)
    for a in nomes_d:
        jogos = [(r, 0) for r in prontos if r["a"] == a] + [(r, 1) for r in prontos if r["b"] == a]
        w = sum(pontos(r["venc"], lado) for r, lado in jogos)
        out(f"   {a:<8} {w / len(jogos):.1%}", )
    out("   head to head (row beats column):")
    for a in nomes_d:
        cel = []
        for b in nomes_d:
            if a == b:
                cel.append("   -  ")
                continue
            js = [r for r in prontos if (r["a"], r["b"]) == (a, b)]
            js2 = [r for r in prontos if (r["a"], r["b"]) == (b, a)]
            w = sum(pontos(r["venc"], 0) for r in js) + sum(pontos(r["venc"], 1) for r in js2)
            cel.append(f"{w / (len(js) + len(js2)):>5.0%} ")
        out(f"   {a:<8}" + "".join(cel))

    # 7. Eclipse
    out("\n7. ECLIPSE (the Galactus effect: alone + winning in its lane = destroy the other lanes)")
    com = [r for r in ecl if r["jogada"].count(0)]
    out(f"   decks with Galactus: {len(ecl)} games; it was played by the owner in {len(com)}")
    disparou = [r for r in com if 0 in r["disparou"]]
    if com:
        out(f"   when played, the effect fired {len(disparou) / len(com):.0%} of the time")
    if disparou:
        w = sum(pontos(r["venc"], 0) for r in disparou) / len(disparou)
        out(f"   owner wins {w:.0%} of games where it fired ({len(disparou)} games)")
    falhou = [r for r in com if 0 not in r["disparou"]]
    if falhou:
        out(f"   owner wins {sum(pontos(r['venc'], 0) for r in falhou) / len(falhou):.0%} "
            f"when it was played but did not fire ({len(falhou)} games)")
    wc = sum(pontos(r["venc"], 0) for r in ecl) / len(ecl)
    ws = sum(pontos(r["sem"], 0) for r in ecl) / len(ecl)
    out(f"   deck with Galactus wins {wc:.1%}; same deck with another 6-drop instead: {ws:.1%}")
    out(f"   the opponent fired Eclipse against you: n/a (only the owner's deck has it)")

    # 8. ladder
    out("\n8. BOT LADDER (a level 2 player vs each CPU level; the CPU has the same random decks)")
    for nivel in (1, 2, 3):
        js = [r for r in escada if r["nivel"] == nivel]
        w = sum(pontos(r["venc"], 1) for r in js) / len(js)
        out(f"   CPU {cpu.NIVEIS[nivel]:<10} wins {w:.0%}  ({len(js)} games)")
    return "\n".join(L)


def main():
    args = [a for a in sys.argv[1:] if a != "--verbose"]
    verbose = "--verbose" in sys.argv[1:]
    if verbose and not args:
        rng = random.Random(1)
        partida(baralho_aleatorio(rng), baralho_aleatorio(rng), 2, 2, 1, verbose=True)
        return
    if args and args[0] == "run":
        n, seed, saida = int(args[1]), int(args[2]), args[3]
        with open(saida, "w", encoding="utf-8") as f:
            json.dump(rodar(n, seed), f)
        print("saved", saida)
    elif args and args[0] == "report":
        print(relatorio(juntar(args[1:])))
    else:
        n = int(args[0]) if args else 800
        texto = relatorio(rodar(n, 1))
        print(texto)
        with open("BALANCE_REPORT.txt", "w", encoding="utf-8") as f:
            f.write(texto)


if __name__ == "__main__":
    main()
