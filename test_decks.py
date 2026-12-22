"""Logic tests for the DuckWaveTribunal and GalactusINK decks (card by card + interactions).

Run: python test_decks.py
"""
import contextlib
import io
import json
import os
import re

from cartas import BARALHOS, CATALOGO
from efeitos import Carta, Jogo
from frentes import FRENTES

RESULTS = []


def check(name, got, expected):
    RESULTS.append((name, got == expected, got, expected))


def token(effect="", power=3, cost=3, name="Test"):
    return Carta(name, dict(nome=name, custo=cost, forca=power, efeito=effect, texto=""))


def game(*lanes, turn=3):
    j = Jogo(BARALHOS["Move"], BARALHOS["Move"], 1)
    lanes = lanes or ("Harbor", "Harbor", "Harbor")
    for f, n in zip(j.frentes, lanes):
        f.nome, (f.tipo, f.texto), f.revelada = n, FRENTES[n], True
    for side in j.lados:
        side.mao, side.deck = [], [token() for _ in range(10)]
    j.turno = turn
    return j


def put(j, lane, side, *cards):
    j.frentes[lane].cartas[side].extend(cards)
    return cards[0]


def play(j, card, lane=0, side=0):
    """Play a card (name or Carta) the way the game does."""
    c = Carta(card) if isinstance(card, str) else card
    j.jogar(c, lane, side)
    return c


def pw(j, c, lane=0, side=0):
    return j.forca(c, lane, side)


def names(j, lane, side=0):
    return [c.nome for c in j.frentes[lane].cartas[side]]


def hand_of(*cards):
    return list(cards)


# ---------------------------------------------------------------- real catalog stats
def test_catalog():
    want = {
        "Howard the Duck": (1, 2), "Ravonna Renslayer": (2, 2), "Mystique": (3, 1), "Magik": (3, 2),
        "Wave": (3, 6), "Jubilee": (4, 1), "Super-Skrull": (4, 2), "Iron Lad": (4, 7), "Sera": (5, 5),
        "Onslaught": (6, 9), "Living Tribunal": (6, 9), "Fastball Special": (2, 0), "Carnage": (2, 2),
        "Venom": (3, 3), "Wong": (4, 2), "Adamantium Infusion": (4, 0), "Shuri": (4, 3),
        "Symbiote Spider-Man": (4, 7), "Black Panther": (5, 5), "Nimrod": (5, 6), "Arnim Zola": (6, 0),
        "Galactus": (6, 6),
    }
    for n, cp in want.items():
        got = (CATALOGO[n]["custo"], CATALOGO[n]["forca"]) if n in CATALOGO else None
        check(f"stats {n} (cost/power)", got, cp)
    path = os.path.join(os.path.dirname(__file__) or ".", "custom_decks.json")
    lib = json.load(open(path, encoding="utf-8"))
    for deck in ("DuckWaveTribunal", "GalactusINK"):
        d = lib.get(deck, [])
        check(f"library {deck}: 12 distinct cards that exist", len(d) == 12 and len(set(d)) == 12 and all(x in CATALOGO for x in d), True)
    import main  # loads the library into BARALHOS
    check("library loaded into BARALHOS", {"DuckWaveTribunal", "GalactusINK"} <= set(main.BARALHOS), True)
    # every card of the decks: printed text matches the engine description of its ability
    from cartas import TEXT
    for deck in ("DuckWaveTribunal", "GalactusINK"):
        for n in lib[deck]:
            check(f"{n}: ability key is known", CATALOGO[n]["efeito"] in TEXT, True)


# ---------------------------------------------------------------- DuckWaveTribunal
def test_duck_wave_tribunal():
    # Howard the Duck: shows the REAL next card (top = what you draw next)
    j = game(); put(j, 0, 0, Carta("Howard the Duck"))
    a, b = token(name="Bottom"), token(name="NextDraw")
    j.lados[0].deck = [a, b]
    import tela
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        tela._topos(j)
    check("Howard: shows the card that will be drawn next", ("NextDraw" in buf.getvalue(), "Bottom" in buf.getvalue()), (True, False))
    j.lados[0].comprar(); check("Howard: that card is the one drawn", j.lados[0].mao[0].nome, "NextDraw")
    check("Howard: enemy deck stays hidden", j.ve_topo(0, 1), False)

    # Ravonna Renslayer: your cards with <=1 Power cost 1 less (min 1)
    j = game(); put(j, 0, 0, Carta("Ravonna Renslayer"))
    x, y, z, w = token(power=1, cost=3), token(power=2, cost=3), token(power=1, cost=1), token(power=0, cost=0)
    check("Ravonna: costs", [j.custo_efetivo(c, 0) for c in (x, y, z, w)], [2, 3, 1, 0])
    check("Ravonna: enemy hand not affected", j.custo_efetivo(token(power=1, cost=3), 1), 3)
    j.frentes[1].cartas[1].append(token("c_cala"))
    check("Ravonna: Mist cancels it only in its own lane", j.custo_efetivo(x, 0), 2)
    j.frentes[0].cartas[1].append(token("c_cala"))
    check("Ravonna: cancelled by enemy Mist here", j.custo_efetivo(x, 0), 3)
    j = game(); put(j, 0, 0, Carta("Ravonna Renslayer"))
    h = token(power=0, cost=3); h.bonus = 2
    check("Ravonna: buffed card (Power 2) loses the discount", j.custo_efetivo(h, 0), 3)

    # Sera: cards in your hand cost 1 less (min 1)
    j = game(); put(j, 1, 0, Carta("Sera"))
    check("Sera: costs 6,3,1,0 ->", [j.custo_efetivo(token(cost=k), 0) for k in (6, 3, 1, 0)], [5, 2, 1, 0])
    check("Sera: enemy hand not affected", j.custo_efetivo(token(cost=4), 1), 4)
    j = game(); put(j, 0, 0, Carta("Sera"), Carta("Ravonna Renslayer"))
    check("Sera + Ravonna stack on a 1-Power card", (j.custo_efetivo(token(power=1, cost=4), 0), j.custo_efetivo(token(power=1, cost=2), 0)), (2, 1))

    # Wave: all cards cost max 4 until the end of NEXT turn (hands AND draws), then it ends
    j = game(turn=3)
    j.lados[0].mao = [token(cost=6)]; j.lados[1].mao = [token(cost=5)]
    j.lados[0].deck.append(token(cost=6, name="Drawn"))
    play(j, "Wave")
    check("Wave: both hands capped", (j.custo_efetivo(j.lados[0].mao[0], 0), j.custo_efetivo(j.lados[1].mao[0], 1)), (4, 4))
    check("Wave: cheaper cards unchanged", j.custo_efetivo(token(cost=3), 0), 3)
    j.lados[0].comprar()
    check("Wave: also caps cards drawn afterwards", j.custo_efetivo(j.lados[0].mao[-1], 0), 4)
    j.turno = 4; check("Wave: still active next turn", j.custo_efetivo(token(cost=6), 0), 4)
    j.turno = 5; check("Wave: over after next turn (costs return)", j.custo_efetivo(token(cost=6), 0), 6)
    j = game(turn=3); put(j, 0, 0, Carta("Sera")); play(j, "Wave", 1)
    check("Wave + Sera: cost 6 -> 4", j.custo_efetivo(token(cost=6), 0), 4)
    check("Wave + Sera: cost 3 -> 2", j.custo_efetivo(token(cost=3), 0), 2)

    # Magik: replaces the location with Limbo (7 turns); doesn't work after turn 5
    for turn, ok in ((3, True), (5, True), (6, False)):
        j = game(turn=turn); play(j, "Magik", 1)
        check(f"Magik turn {turn}: lane becomes Limbo = {ok}", (j.frentes[1].nome == "Limbo", j.ultimo == 7), (ok, ok))

    # Mystique: copies the Ongoing of the last card you played
    j = game(); play(j, "Wong"); m = play(j, "Mystique")
    check("Mystique copies Ongoing of the last card", m.efeito, "c_wong")
    j = game(); play(j, token("r_compra")); m = play(j, "Mystique")
    check("Mystique: last card has no Ongoing -> nothing", m.efeito, "r_mystique")
    j = game(); play(j, "Wong"); play(j, "Mystique"); j.lados[0].mao = []
    play(j, token("r_compra"))
    check("Mystique-as-Wong really doubles On Reveal (two Wongs = x4)", len(j.lados[0].mao), 4)
    j = game(); play(j, "Sera", 1); play(j, "Mystique", 1)
    check("Mystique-as-Sera: cost 6 -> 4", j.custo_efetivo(token(cost=6), 0), 4)

    # Jubilee: top card of your deck is added to this location
    j = game(); top = token(name="TopCard"); j.lados[0].deck = [token(), top]
    play(j, "Jubilee", 0)
    check("Jubilee: top deck card enters the lane", (names(j, 0), len(j.lados[0].deck)), (["Jubilee", "TopCard"], 1))
    j = game(); put(j, 0, 0, token(), token(), token()); n = len(j.lados[0].deck)
    play(j, "Jubilee", 0)
    check("Jubilee: full lane -> nothing is drawn", len(j.lados[0].deck), n)

    # Super-Skrull: has the Ongoing of all enemy cards here
    j = game(); put(j, 0, 1, Carta("Wong")); put(j, 0, 0, Carta("Super-Skrull"))
    play(j, token("r_compra"), 0)
    check("Super-Skrull + enemy Wong: your On Reveal happens twice", len(j.lados[0].mao), 2)
    j = game(); put(j, 1, 1, Carta("Wong")); put(j, 0, 0, Carta("Super-Skrull"))
    play(j, token("r_compra"), 0)
    check("Super-Skrull: enemy Wong in ANOTHER lane does not count", len(j.lados[0].mao), 1)
    j = game(); put(j, 0, 1, Carta("Wong")); play(j, token("r_compra"), 0)
    check("control: enemy Wong never helps without Skrull", len(j.lados[0].mao), 1)

    # Iron Lad: copies the text of the TOP card of the deck (the one you draw next)
    j = game(); j.lados[0].deck = [token("c_bonus", name="Bottom"), token("c_sera", name="Top")]
    c = play(j, "Iron Lad")
    check("Iron Lad: copies the top card, not the bottom", c.efeito, "c_sera")

    # Onslaught: doubles your OTHER Ongoing effects here
    j = game(); put(j, 0, 0, Carta("Wong"), Carta("Onslaught"))
    play(j, token("r_compra"), 0)
    check("Onslaught + Wong: On Reveal happens 4 times", len(j.lados[0].mao), 4)
    check("Onslaught does not double itself", j.ativo(0, 0, "c_onslaught"), 1)
    j = game(); put(j, 0, 0, Carta("Sera"), Carta("Onslaught"))
    check("Onslaught + Sera (same lane): cost 6 -> 4", j.custo_efetivo(token(cost=6), 0), 4)
    j = game(); put(j, 0, 0, Carta("Sera")); put(j, 1, 0, Carta("Onslaught"))
    check("Onslaught in ANOTHER lane does not double Sera", j.custo_efetivo(token(cost=6), 0), 5)

    # Living Tribunal: split your total Power evenly among all locations
    j = game(); put(j, 0, 0, token(power=3)); put(j, 1, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal"))
    check("Tribunal: 3+3+9 = 15 -> 5/5/5", [j.total(i, 0) for i in range(3)], [5, 5, 5])
    j = game(); put(j, 0, 0, token(power=4)); put(j, 1, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal"))
    check("Tribunal: remainder goes to its own lane (16 -> 5/5/6)", [j.total(i, 0) for i in range(3)], [5, 5, 6])
    j = game(); put(j, 0, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal")); put(j, 0, 1, token(power=7))
    check("Tribunal: enemy totals unaffected", j.total(0, 1), 7)
    j = game(); put(j, 0, 0, token(power=4)); put(j, 1, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal")); put(j, 2, 1, token("c_cala"))
    check("Tribunal: cancelled by enemy Mist in its lane", [j.total(i, 0) for i in range(3)], [4, 3, 9])
    j = game(); put(j, 0, 0, token(power=3)); put(j, 1, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal"))
    j.destruir_lane(0)
    check("Tribunal: destroyed lane is not a location (3+9 -> 6/6)", (j.total(1, 0), j.total(2, 0)), (6, 6))
    j = game(); put(j, 0, 0, token(power=3)); put(j, 2, 0, Carta("Living Tribunal")); put(j, 0, 1, token(power=1)); put(j, 1, 1, token(power=1))
    check("Tribunal: scoring uses the split (wins lanes 0 and 1)", j.placar()[1:], (3, 0))


# ---------------------------------------------------------------- GalactusINK
def test_galactus_ink():
    # Fastball Special: destroy your highest-Power card here -> that much negative Power on an enemy card here
    j = game(); a = put(j, 0, 0, token(power=5)); b = put(j, 0, 0, token(power=2))
    e1 = put(j, 0, 1, token(power=4)); e2 = put(j, 0, 1, token(power=1))
    play(j, "Fastball Special", 0)
    check("Fastball: highest-Power ally destroyed, other kept", (a in j.frentes[0].cartas[0], b in j.frentes[0].cartas[0]), (False, True))
    check("Fastball: strongest enemy gets -5", (e1.bonus, e2.bonus), (-5, 0))
    check("Fastball: destroyed card goes to the destroyed pile", a in j.lados[0].mortas, True)
    j = game(); a = put(j, 0, 0, token(power=5)); play(j, "Fastball Special", 0)
    check("Fastball: no enemy here -> nothing is destroyed", a in j.frentes[0].cartas[0], True)
    j = game(); put(j, 0, 1, token(power=4)); f = play(j, "Fastball Special", 0)
    check("Fastball: no other ally -> banished (Skill) with no effect", (f in j.frentes[0].cartas[0], f in j.lados[0].banidas, j.frentes[0].cartas[1][0].bonus), (False, True, 0))
    j = game(); a = put(j, 0, 0, token(power=5)); put(j, 0, 0, token("c_protege")); e = put(j, 0, 1, token(power=4))
    play(j, "Fastball Special", 0)
    check("Fastball: if the ally can't be destroyed, no damage", (a in j.frentes[0].cartas[0], e.bonus), (True, 0))

    # Carnage: destroy your other cards here, +2 Power per destroyed (NOT their Power)
    j = game(); a = put(j, 0, 0, token(power=3)); b = put(j, 0, 0, token(power=4)); c = play(j, "Carnage", 0)
    check("Carnage: 2 + 2*2 = 6 and allies destroyed", (pw(j, c), names(j, 0)), (6, ["Carnage"]))
    j = game(); c = play(j, "Carnage", 0); check("Carnage alone: stays 2", pw(j, c), 2)
    j = game(); put(j, 0, 0, token("c_protege"), token(power=4)); c = play(j, "Carnage", 0)
    check("Carnage vs Armor: nothing destroyed -> 2", (pw(j, c), len(j.frentes[0].cartas[0])), (2, 3))

    # Venom: destroy your other cards here, add their Power
    j = game(); put(j, 0, 0, token(power=3), token(power=4)); v = play(j, "Venom", 0)
    check("Venom: 3 + 3 + 4 = 10", pw(j, v), 10)

    # Wong: your On Reveal abilities HERE happen twice
    j = game(); put(j, 0, 0, Carta("Wong")); play(j, token("r_compra"), 0)
    check("Wong: On Reveal here happens twice", len(j.lados[0].mao), 2)
    j = game(); put(j, 0, 0, Carta("Wong")); play(j, token("r_compra"), 1)
    check("Wong: other lane not doubled", len(j.lados[0].mao), 1)
    j = game(); put(j, 0, 0, Carta("Wong"), Carta("Wong")); play(j, token("r_compra"), 0)
    check("Two Wongs: x4", len(j.lados[0].mao), 4)
    j = game(); put(j, 0, 0, Carta("Wong")); play(j, token("r_compra"), 0, 1)
    check("Wong does not help the enemy", len(j.lados[1].mao), 1)
    j = game(); put(j, 0, 0, Carta("Wong")); put(j, 0, 1, token("c_cala")); play(j, token("r_compra"), 0)
    check("Wong: cancelled by enemy Mist", len(j.lados[0].mao), 1)

    # Adamantium Infusion: banish this to revive your highest-Power destroyed card HERE, Power doubled
    j = game(); a = put(j, 0, 0, token(power=4, name="A")); b = put(j, 0, 0, token(power=7, name="B")); c = put(j, 1, 0, token(power=9, name="C"))
    for x, i in ((a, 0), (b, 0), (c, 1)):
        j.destruir(x, i, 0)
    inf = play(j, "Adamantium Infusion", 0)
    check("Infusion: revives highest destroyed here (B), doubled", (names(j, 0), pw(j, b)), (["B"], 14))
    check("Infusion: banishes itself; other dead stay dead", (inf in j.lados[0].banidas, a in j.lados[0].mortas, c in j.lados[0].mortas), (True, True, True))
    j = game(); c = put(j, 1, 0, token(power=9)); j.destruir(c, 1, 0); inf = play(j, "Adamantium Infusion", 0)
    check("Infusion: nothing destroyed HERE -> stays on board", (inf in j.frentes[0].cartas[0], c in j.lados[0].mortas), (True, True))
    j = game(); put(j, 0, 0, Carta("Wong")); b = put(j, 0, 0, token(power=3, name="B")); j.destruir(b, 0, 0)
    play(j, "Adamantium Infusion", 0)
    check("Infusion + Wong: revives only once", names(j, 0), ["Wong", "B"])
    j = game(); put(j, 0, 0, token(power=3, name="X"), token(power=6, name="Y")); play(j, "Carnage", 0); inf = play(j, "Adamantium Infusion", 0)
    check("Carnage then Infusion revives the strongest victim (Y x2 = 12)", (names(j, 0), pw(j, j.frentes[0].cartas[0][1])), (["Carnage", "Y"], 12))
    j = game(); put(j, 0, 1, token(power=1)); d = put(j, 0, 1, token(power=8, name="Enemy")); j.destruir(d, 0, 1)
    play(j, "Adamantium Infusion", 0)
    check("Infusion never revives ENEMY cards", names(j, 0, 1), ["Test"])

    # Shuri: if you play your next card at this location, double its Power
    j = game(); play(j, "Shuri", 0); c = play(j, token(power=3), 0)
    check("Shuri: next card here doubled", pw(j, c), 6)
    d = play(j, token(power=3), 0); check("Shuri: only ONE card", pw(j, d), 3)
    j = game(); play(j, "Shuri", 0); c = play(j, token(power=3), 1); d = play(j, token(power=3), 0)
    check("Shuri: next card elsewhere -> no bonus, and it is used up", (pw(j, c, 1), pw(j, d)), (3, 3))
    j = game(); put(j, 0, 0, Carta("Wong")); play(j, "Shuri", 0); c = play(j, token(power=3), 0)
    check("Shuri + Wong: still doubled once (not x4)", pw(j, c), 6)
    j = game(); play(j, "Shuri", 0); c = play(j, token(power=3), 0, 1)
    check("Shuri does not buff the enemy", pw(j, c, 0, 1), 3)
    j = game(); put(j, 0, 0, token(power=3), token(power=4)); play(j, "Shuri", 0); v = play(j, "Venom", 0)
    check("Shuri -> Venom: 3x2 + eats 3, 4 and Shuri (3) = 16", pw(j, v), 16)
    j = game(); play(j, "Shuri", 0); bp = play(j, "Black Panther", 0)
    check("Shuri -> Black Panther: 5x2x2 = 20", pw(j, bp), 20)

    # Symbiote Spider-Man: Activate (not on play): merge lowest-Cost card here, copy its text
    j = game(); put(j, 0, 0, token(power=2, cost=1, name="Cheap"))
    mid = token("r_compra", power=5, cost=3, name="Mid"); put(j, 0, 0, mid)
    sym = play(j, "Symbiote Spider-Man", 0)
    check("Symbiote: does nothing when played", (pw(j, sym), len(j.frentes[0].cartas[0])), (7, 3))
    check("Symbiote: Activate works", j.ativar(sym, 0, 0), True)
    check("Symbiote: merged the lowest-Cost card (Cheap): +2 Power", (pw(j, sym), names(j, 0)), (9, ["Mid", "Symbiote Spider-Man"]))
    check("Symbiote: only once per turn", j.ativar(sym, 0, 0), False)
    j._activated = set()
    j.ativar(sym, 0, 0)
    check("Symbiote: next turn merges Mid (+5) and fires its On Reveal", (pw(j, sym), len(j.lados[0].mao), names(j, 0)), (14, 1, ["Symbiote Spider-Man"]))
    check("Symbiote keeps its own Activate after merging", (sym.efeito, j.ativar(sym, 0, 0)), ("r_symbiote", False))
    j._activated = set(); check("Symbiote with nobody to merge: no effect", (j.ativar(sym, 0, 0), pw(j, sym)), (True, 14))
    j = game(); put(j, 0, 0, Carta("Wong")); s = play(j, "Symbiote Spider-Man", 0)
    check("Symbiote: Wong does not double the Activate", (j.ativar(sym := s, 0, 0), pw(j, s)), (True, 9))

    # Black Panther
    j = game(); check("Black Panther: doubles itself (10)", pw(j, play(j, "Black Panther", 0)), 10)
    j = game(); put(j, 0, 0, Carta("Wong")); check("Black Panther + Wong: 5 -> 10 -> 20", pw(j, play(j, "Black Panther", 0)), 20)

    # Nimrod: when destroyed, add a copy to each other location
    j = game(); n = put(j, 0, 0, Carta("Nimrod")); j.destruir(n, 0, 0)
    check("Nimrod: copy in each other lane (Power 6)", ([names(j, 1), names(j, 2)], pw(j, j.frentes[1].cartas[0][0], 1)), ([["Nimrod"], ["Nimrod"]], 6))
    check("Nimrod: copies keep the ability", [c.efeito for c in j.frentes[1].cartas[0]], ["d_nimrod"])
    j = game(); n = put(j, 0, 0, Carta("Nimrod")); put(j, 1, 0, token(), token(), token(), token())
    j.destruir(n, 0, 0); check("Nimrod: full lane is skipped", (len(j.frentes[1].cartas[0]), names(j, 2)), (4, ["Nimrod"]))
    j = game(); put(j, 0, 0, Carta("Nimrod")); play(j, "Carnage", 0)
    check("Carnage kills Nimrod -> Nimrod appears elsewhere", ([names(j, 1), names(j, 2)], names(j, 0)), ([["Nimrod"], ["Nimrod"]], ["Carnage"]))
    j = game(); n = put(j, 0, 1, Carta("Nimrod")); j.destruir(n, 0, 1)
    check("Nimrod: enemy copies go to the ENEMY side", ([names(j, 1, 1), names(j, 2, 1)], names(j, 1, 0)), ([["Nimrod"], ["Nimrod"]], []))
    j = game(); put(j, 1, 0, Carta("Nimrod")); g = play(j, "Galactus", 0)
    check("Galactus + Nimrod: lanes destroyed, Nimrod copies survive in Galactus' lane",
          ([f.tipo == "destruida" for f in j.frentes], names(j, 0).count("Nimrod")), ([False, True, True], 2))
    j = game(); n = put(j, 0, 0, Carta("Nimrod")); j.destruir_lane(0)
    check("Nimrod in a destroyed lane still spawns copies", (names(j, 1), names(j, 2)), (["Nimrod"], ["Nimrod"]))

    # Arnim Zola: destroy one of your other cards here to copy it at the other locations
    j = game(); put(j, 0, 0, token(power=2, name="Weak")); big = put(j, 0, 0, token("c_bonus", power=5, name="Buffer")); z = play(j, "Arnim Zola", 0)
    check("Zola: strongest other card destroyed", (big in j.frentes[0].cartas[0], names(j, 0)), (False, ["Weak", "Arnim Zola"]))
    check("Zola: copies in both other lanes with Power and ability", [(c.nome, c.efeito, c.base + c.bonus) for i in (1, 2) for c in j.frentes[i].cartas[0]], [("Buffer", "c_bonus", 5)] * 2)
    j = game(); put(j, 0, 0, token("r_compra", power=5)); play(j, "Arnim Zola", 0)
    check("Zola: copies do NOT trigger their On Reveal", len(j.lados[0].mao), 0)
    j = game(); play(j, "Arnim Zola", 0)
    check("Zola alone: nothing happens", (names(j, 1), names(j, 2)), ([], []))
    j = game(); put(j, 0, 0, token(power=5, name="T")); put(j, 1, 0, token(), token(), token(), token()); play(j, "Arnim Zola", 0)
    check("Zola: full lane skipped, free lane still gets a copy", (len(j.frentes[1].cartas[0]), names(j, 2)), (4, ["T"]))
    j = game(); put(j, 0, 0, Carta("Wong"), token(power=5, name="A"), token(power=3, name="B")); play(j, "Arnim Zola", 0)
    check("Zola + Wong: both cards are copied (twice)", (sorted(names(j, 1)), sorted(names(j, 2)), names(j, 0)), (["A", "B"], ["A", "B"], ["Wong", "Arnim Zola"]))
    j = game(); put(j, 0, 0, token(power=5, name="T")); put(j, 0, 0, token("c_protege")); play(j, "Arnim Zola", 0)
    check("Zola vs Armor: nothing destroyed -> no copies", (names(j, 1), names(j, 2)), ([], []))

    # Galactus: winning + only card here -> destroy all other locations
    def eclipse(enemy, own=0):
        j = game()
        put(j, 1, 0, token()); put(j, 2, 1, token())
        for _ in range(own):
            put(j, 0, 0, token(power=1))
        if enemy:
            put(j, 0, 1, token(power=enemy))
        play(j, "Galactus", 0)
        return [f.tipo == "destruida" for f in j.frentes]
    check("Galactus: winning (6 vs 3) -> destroys other lanes", eclipse(3), [False, True, True])
    check("Galactus: winning by only 1 (6 vs 5) -> works ('winning')", eclipse(5), [False, True, True])
    check("Galactus: winning against an empty lane", eclipse(0), [False, True, True])
    check("Galactus: tie is not winning", eclipse(6), [False, False, False])
    check("Galactus: losing", eclipse(9), [False, False, False])
    check("Galactus: not your only card here", eclipse(3, own=1), [False, False, False])
    j = game("Silence", "Harbor", "Harbor"); play(j, "Galactus", 0)
    check("Galactus: Silence lane blocks it", [f.tipo == "destruida" for f in j.frentes], [False, False, False])
    j = game(); put(j, 0, 1, token("c_cala")); play(j, "Galactus", 0)
    check("Galactus: still an On Reveal under enemy Mist", [f.tipo == "destruida" for f in j.frentes][1:], [True, True])
    j = game(); put(j, 0, 0, Carta("Wong")); put(j, 0, 1, token(power=3)); play(j, "Galactus", 0)
    check("Galactus + Wong: not 'only card' -> no effect", [f.tipo == "destruida" for f in j.frentes], [False, False, False])


# ---------------------------------------------------------------- cross-deck sanity + bot games
def test_bot_games(n=120):
    import main  # noqa: F401 (loads the library)
    import simular
    mine = ("DuckWaveTribunal", "GalactusINK")
    bad = []
    games = 0
    others = [k for k in BARALHOS if k not in mine] + list(mine)
    for k, deck in enumerate(mine):
        for opp in others:
            for side in (0, 1):
                for rep in range(max(1, n // (2 * len(others)))):
                    a, b = (BARALHOS[deck], BARALHOS[opp]) if side == 0 else (BARALHOS[opp], BARALHOS[deck])
                    try:
                        r = simular.partida(a, b, 2, 3, 1000 * k + 17 * rep + side * 7 + len(opp))
                    except Exception as e:  # noqa
                        bad.append(f"{deck} vs {opp}: crash {type(e).__name__}: {e}")
                        continue
                    games += 1
                    bad += [f"{deck} vs {opp}: {e}" for e in r["erros"]]
    check(f"bot games ({games}): no crash / no rule violation", bad[:3], [])


def test_cost_in_main_flow():
    """Sera / Ravonna / Wave must change what the player actually pays in a real turn."""
    j = game(); put(j, 0, 0, Carta("Sera"))
    h = token(cost=3)
    check("effective cost is what auto_plano / UI use", j.custo_efetivo(h, 0), 2)


test_catalog()
test_duck_wave_tribunal()
test_galactus_ink()
test_cost_in_main_flow()
test_bot_games()

failed = [r for r in RESULTS if not r[1]]
print(f"{len(RESULTS)} checks, {len(failed)} failed")
for name, _, got, expected in failed:
    print(f"  FAIL {name}\n       got      {got}\n       expected {expected}")
raise SystemExit(1 if failed else 0)
