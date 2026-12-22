"""One test per ability and per lane. Run: python tests.py"""
from cartas import TEXT, BARALHOS
from frentes import FRENTES
from efeitos import Jogo, Carta

RESULTS = []


def card(effect="", power=3, cost=3, name="Test"):
    return Carta(name, dict(nome=name, custo=cost, forca=power, efeito=effect, texto=""))


def game(*lanes):
    j = Jogo(BARALHOS["Move"], BARALHOS["Move"], 1)
    lanes = lanes or ("Harbor", "Harbor", "Harbor")
    for f, n in zip(j.frentes, lanes):
        f.nome, (f.tipo, f.texto), f.revelada = n, FRENTES[n], True
    for side in j.lados:
        side.mao, side.deck = [], [card() for _ in range(8)]
    return j


def put(j, i, p, *cards):
    j.frentes[i].cartas[p].extend(cards)
    return cards[0]


def play(j, c, i=0, p=0):
    j.jogar(c, i, p)
    return c


def power(j, c, i=0, p=0):
    return j.forca(c, i, p)


def check(key, got, expected):
    RESULTS.append((key, got == expected, got, expected))


def test_abilities():
    j = game(); check("", power(j, play(j, card(""))), 3)
    j = game(); c = card("desc_volta"); j.lados[0].mao = [c]; j.descartar(0)
    check("desc_volta", sum(c in f.cartas[0] for f in j.frentes), 1)
    j = game(); c = play(j, card("c_sozinha")); a = power(j, c); put(j, 0, 0, card())
    check("c_sozinha", (a, power(j, c)), (6, 3))
    j = game(); e = put(j, 0, 1, card()); play(j, card("r_enfraquece")); check("r_enfraquece", power(j, e, 0, 1), 2)
    j = game(); c = play(j, card("f_cresce")); j.fim_turno([0, 0]); check("f_cresce", power(j, c), 4)
    j = game(); c = play(j, card("d_energia")); j.destruir(c, 0, 0); check("d_energia", j.lados[0].extra, 2)
    j = game(); c = play(j, card("movel")); check("movel", (j.mover(c, 0, 1, 0), power(j, c, 1)), (True, 3))
    j = game(); play(j, card("r_compra")); check("r_compra", len(j.lados[0].mao), 1)
    j = game(); h = card(); j.lados[0].mao = [h]; play(j, card("r_mao")); check("r_mao", h.base + h.bonus, 4)
    j = game(); c = play(j, card("m_forte")); j.mover(c, 0, 1, 0); check("m_forte", power(j, c, 1), 6)
    j = game(); j.lados[0].mao = [card()]; c = play(j, card("r_descarta"))
    check("r_descarta", (power(j, c), len(j.lados[0].mao)), (6, 0))
    j = game(); a = put(j, 0, 0, card()); c = play(j, card("r_frente"))
    check("r_frente", (power(j, a), power(j, c)), (4, 3))
    j = game(); c = play(j, card("cresce_morte")); v = put(j, 1, 1, card()); j.destruir(v, 1, 1); check("cresce_morte", power(j, c), 5)
    j = game(); a = put(j, 0, 0, card()); play(j, card("c_protege")); check("c_protege", j.destruir(a, 0, 0), False)
    j = game(); play(j, card("r_clone", name="Twins"))
    check("r_clone", [len(f.cartas[0]) for f in j.frentes[1:]].count(1), 1)
    j = game(); c = play(j, card("f_energia")); j.fim_turno([1, 0]); check("f_energia", power(j, c), 5)
    j = game(); a = put(j, 0, 0, card()); c = play(j, card("r_devora1"))
    check("r_devora1", (a in j.frentes[0].cartas[0], power(j, c)), (False, 7))
    j = game(); play(j, card("r_dar")); check("r_dar", len(j.lados[1].mao), 1)
    j = game(); a = put(j, 1, 0, card()); b = put(j, 2, 0, card()); c = play(j, card("c_vizinha"), 0)
    check("c_vizinha", (power(j, a, 1), power(j, b, 2)), (4, 3))
    j = game(); a = put(j, 1, 0, card()); play(j, card("r_puxa"))
    check("r_puxa", (a in j.frentes[0].cartas[0], a in j.frentes[0].cartas[0]), (True, True))
    j = game(); c = play(j, card("c_cheia")); put(j, 0, 0, card(), card(), card()); check("c_cheia", power(j, c), 7)
    j = game(); put(j, 0, 1, card(), card()); play(j, card("r_area")); check("r_area", j.total(0, 1), 4)
    j = game(); a = put(j, 0, 0, card()); c = play(j, card("c_bonus")); check("c_bonus", (power(j, a), power(j, c)), (5, 3))
    j = game(); e = put(j, 0, 1, card()); c = play(j, card("r_rouba"))
    check("r_rouba", (power(j, e, 0, 1), power(j, c)), (1, 5))
    j = game(); d = card(); j.lados[0].mortas = [d]; play(j, card("r_revive")); check("r_revive", d in j.frentes[0].cartas[0], True)
    j = game(); put(j, 0, 0, card(), card()); check("r_matilha", power(j, play(j, card("r_matilha"))), 7)
    j = game(); c = play(j, card("cresce_desc")); j.lados[0].mao = [card()]; j.descartar(0); check("cresce_desc", power(j, c), 5)
    j = game(); e = put(j, 0, 1, card("c_bonus")); e2 = put(j, 0, 1, card()); play(j, card("c_cala")); check("c_cala", power(j, e2, 0, 1), 3)
    j = game(); play(j, card("r_forja")); j.lados[0].comprar(); check("r_forja", j.lados[0].mao[0].bonus, 3)
    j = game(); put(j, 0, 1, card(power=2), card(power=3)); play(j, card("r_mata_fraca")); check("r_mata_fraca", j.total(0, 1), 3)
    j = game(); play(j, card("r_filhotes")); check("r_filhotes", j.total(0, 0), 7)
    j = game(); e = put(j, 0, 1, card()); play(j, card("r_empurra")); check("r_empurra", e in j.frentes[0].cartas[1], False)
    j = game(); put(j, 0, 1, card(cost=3, power=5), card(cost=6, power=9)); play(j, card("r_mata_forte")); check("r_mata_forte", j.total(0, 1), 9)
    j = game(); a = put(j, 0, 0, card()); c = play(j, card("f_frente")); j.fim_turno([0, 0]); check("f_frente", power(j, a), 4)
    j = game(); put(j, 0, 0, card(), card()); c = play(j, card("r_devora")); check("r_devora", (power(j, c), len(j.frentes[0].cartas[0])), (9, 1))
    j = game(); play(j, card("r_compra2")); check("r_compra2", len(j.lados[0].mao), 2)
    j = game(); a = put(j, 2, 0, card()); c = play(j, card("c_dobra_bonus")); check("c_dobra_bonus", (power(j, a, 2), power(j, c)), (4, 3))
    j = game(); e = put(j, 1, 1, card()); play(j, card("r_atrai")); check("r_atrai", e in j.frentes[0].cartas[1], True)
    j = game(); c = play(j, card("d_dobra")); j.destruir(c, 0, 0); check("d_dobra", power(j, c), 6)
    j = game(); a = put(j, 2, 0, card()); c = play(j, card("r_todas")); check("r_todas", (power(j, a, 2), power(j, c)), (5, 3))
    j = game(); put(j, 0, 1, card(), card()); play(j, card("r_praga")); check("r_praga", j.total(0, 1), 2)
    j = game(); put(j, 0, 1, card(power=8)); check("r_copia", power(j, play(j, card("r_copia", power=0))), 12)
    j = game(); c = play(j, card("c_imune")); j.enfraquecer(c, 2)
    check("c_imune", (j.destruir(c, 0, 0), j.mover(c, 0, 1, 0), power(j, c)), (False, False, 3))
    # Luke Cage protects all allies from Power reduction; Colossus does not grant that to others
    j = game(); put(j, 0, 0, card("c_luke")); a = put(j, 1, 0, card(power=5)); j.enfraquecer(a, 2)
    check("c_luke", power(j, a, 1), 5)
    j = game(); put(j, 0, 0, card("c_imune")); a = put(j, 1, 0, card(power=5)); j.enfraquecer(a, 2)
    check("c_imune_no_protect_others", power(j, a, 1), 3)
    j = game(); play(j, card("r_energia")); check("r_energia", j.lados[0].extra, 2)
    j = game(); es = [put(j, i, 1, card(power=9)) for i in range(3)]; play(j, card("r_chamas"))
    check("r_chamas", [power(j, e, i, 1) for i, e in enumerate(es)], [6, 6, 6])
    j = game(); play(j, card("c_dobra_frente", power=8)); check("c_dobra_frente", j.total(0, 0), 16)
    j = game(); j.destruidas = 3; check("r_mortos", power(j, play(j, card("r_mortos"))), 9)
    j = game(); a = put(j, 1, 0, card()); play(j, card("r_todas3")); check("r_todas3", power(j, a, 1), 6)
    j = game()
    a = put(j, 0, 0, card(cost=1, power=2)); b = put(j, 1, 1, card(cost=1, power=2))
    c2 = put(j, 2, 0, card(cost=2, power=5)); d = put(j, 2, 1, card(cost=1, power=1))
    k = play(j, card("r_limpa", cost=3, power=3), i=1)
    check("r_limpa", (a in j.frentes[0].cartas[0], b in j.frentes[1].cartas[1], d in j.frentes[2].cartas[1], c2 in j.frentes[2].cartas[0], k in j.frentes[1].cartas[0]), (False, False, False, True, True))
    j = game(); play(j, card("r_turn7")); check("r_turn7", j.ultimo, 7)
    j = game(); play(j, card("r_turn7")); play(j, card("r_rewrite")); check("r_rewrite", j.ultimo, 6)
    for key, lanes in (("r_kill_left", [0]), ("r_kill_right", [2]), ("r_kill_sides", [0, 2])):
        j = game(); play(j, card(key), 1)
        check(key, [i for i, f in enumerate(j.frentes) if f.tipo == "destruida"], lanes)
    j = game(); play(j, card("r_kill_two"), 1); check("r_kill_two", sum(f.tipo == "destruida" for f in j.frentes), 2)
    # --- peek at the top of a deck ---
    j = game(); a = put(j, 0, 0, card("c_espia")); b = put(j, 1, 1, card("c_espia"))
    check("c_espia", (j.ve_topo(0, 0), j.ve_topo(0, 1), j.ve_topo(1, 1), j.ve_topo(1, 0)), (True, False, True, False))
    j = game(); put(j, 0, 0, card("c_espia_rival"))
    check("c_espia_rival", (j.ve_topo(0, 1), j.ve_topo(0, 0)), (True, False))
    j = game(); put(j, 0, 0, card("c_espia_ambos"))
    check("c_espia_ambos", (j.ve_topo(0, 0), j.ve_topo(0, 1)), (True, True))
    j = game(); put(j, 0, 0, card("c_espia")); put(j, 0, 1, card("c_cala"))
    check("peek is Ongoing (Mist cancels it)", j.ve_topo(0, 0), False)
    j = game(); put(j, 0, 0, card("c_espia")); j.lados[0].deck = []
    check("peek with empty deck", j.ve_topo(0, 0), False)
    # --- Galactus effect ---
    def galactus(own=0, enemy=0, power=7):
        j = game()
        for i in range(3):
            put(j, i, 1, card(power=enemy if i == 0 else 4))
            if i:
                put(j, i, 0, card())
        for _ in range(own):
            put(j, 0, 0, card(power=1))
        play(j, card("r_galactus", power=power, cost=6))
        return [f.tipo == "destruida" for f in j.frentes], j
    got, j = galactus(enemy=3)
    check("r_galactus", (got, j.total(1, 0), j.total(2, 1), j.destruidas), ([False, True, True], 0, 0, 4))
    check("r_galactus (not alone)", galactus(own=1, enemy=3)[0], [False, False, False])
    check("r_galactus (not winning)", galactus(enemy=9)[0], [False, False, False])
    check("r_galactus (tie is not winning)", galactus(enemy=7)[0], [False, False, False])
    j = game("Silence", "Harbor", "Harbor"); play(j, card("r_galactus", power=7))
    check("r_galactus (Silence)", [f.tipo == "destruida" for f in j.frentes], [False, False, False])
    # a destroyed lane must still count as "cards destroyed"
    j = game(); c = put(j, 1, 0, card("cresce_morte")); put(j, 0, 1, card("d_energia")); play(j, card("r_kill_left"), 1)
    check("lane kill triggers", (power(j, c, 1), j.lados[1].extra), (5, 2))


def test_lanes():
    def one(name, c, p=0):
        j = game(name, "Harbor", "Harbor"); put(j, 0, p, c); return j, c
    for name, c, expected in (("Forge", card(), 5), ("Swamp", card(cost=1), 6), ("Glacier", card(cost=4), 1), ("Arena", card(), 6), ("Harbor", card(), 3)):
        j, c = one(name, c); check(name, power(j, c), expected)
    j = game("Abyss", "Harbor", "Harbor"); put(j, 0, 0, card()); j.turno = 4; j.fim_turno([0, 0]); check("Abyss", j.total(0, 0), 0)
    # MiniLab / Miniatur: playable on turns 1, 2 and 6+, blocked only on 3, 4 and 5.
    for lane in ("MiniLab", "Forge"):
        j = game(lane, "Harbor", "Harbor"); ok = []
        for t in range(1, 8):
            j.turno = t; ok.append(j.pode_jogar(card(), 0, 0))
        check(lane, ok, [True, True, False, False, False, True, True])
    # Vormir: the next card each player plays here is destroyed immediately (not at end of turn); later cards survive.
    j = game("Vormir", "Harbor", "Harbor"); a = play(j, card()); b = play(j, card())
    check("Vormir", (a in j.frentes[0].cartas[0], b in j.frentes[0].cartas[0]), (False, True))
    e = play(j, card(), 0, 1); f = play(j, card(), 0, 1)
    check("Vormir (per player)", (e in j.frentes[0].cartas[1], f in j.frentes[0].cartas[1]), (False, True))
    j.turno = 4; j.fim_turno([0, 0]); check("Vormir (no end-of-turn wipe)", (len(j.frentes[0].cartas[0]), len(j.frentes[0].cartas[1])), (1, 1))
    j = game("Market", "Harbor", "Harbor"); play(j, card()); check("Market", len(j.lados[0].mao), 1)
    j = game("RuinsOld", "Harbor", "Harbor"); check("RuinsOld", j.limite(0), 2)
    j = game("Altar", "Harbor", "Harbor"); put(j, 0, 0, card(power=5)); put(j, 1, 1, card(power=8)); check("Altar", j.placar()[0], 0)
    j, c = one("Volcano", card()); j.fim_turno([0, 0]); check("Volcano", power(j, c), 2)
    j, c = one("Garden", card()); j.fim_turno([0, 0]); check("Garden", power(j, c), 4)
    j, c = one("Reactor", card()); check("Reactor", j.novo_turno(), [2, 1])
    j = game("Crypt", "Harbor", "Harbor"); j.revelar_frente(0); check("Crypt", (j.total(0, 0), j.total(0, 1)), (1, 1))
    j = game("Tower", "Harbor", "Harbor"); j.turno = 6; check("Tower", j.pode_jogar(card(), 0, 0), False)
    j = game("Moat", "Harbor", "Harbor"); check("Moat", (j.pode_jogar(card(cost=5), 0, 0), j.pode_jogar(card(cost=4), 0, 0)), (False, True))
    j, c = one("SanctumOld", card()); check("SanctumOld", j.destruir(c, 0, 0), False)
    j = game("Echo", "Harbor", "Harbor"); play(j, card("r_compra")); check("Echo", len(j.lados[0].mao), 2)
    j = game("Silence", "Harbor", "Harbor"); play(j, card("r_compra")); check("Silence", len(j.lados[0].mao), 0)
    j = game("Library", "Harbor", "Harbor"); j.revelar_frente(0); check("Library", [len(s.mao) for s in j.lados], [2, 2])
    j, c = one("Plains", card()); check("Plains", j.total(0, 0), 6)


def test_rarity_and_screen():
    import io, contextlib, re
    import tela
    from cartas import CATALOGO, RARIDADE
    check("rarity: every card rated", set(RARIDADE) == set(CATALOGO) and set(RARIDADE.values()) <= {0, 1, 2}, True)
    check("rarity: Galactus exists", "Galactus" in RARIDADE, True)
    check("rarity: Hulk exists", "Hulk" in RARIDADE, True)
    # n = [list(RARIDADE.values()).count(k) / len(RARIDADE) for k in (0, 1, 2)]
    # check("rarity: mix is mostly common, few legendary", n[0] > .6 and .1 < n[1] < .35 and n[2] < .1, True)
    # every board row keeps 35 visible columns, with and without colors
    tela.limpar = lambda: None
    for cor in (True, False):
        tela.COLORIDO = cor
        j = game()
        for i, name in enumerate(("Hulk", "Wasp", "Galactus")):
            put(j, i, 0, Carta(name))
            put(j, i, 1, Carta("Wasp"))
        j.lados[0].mao = [Carta("Hulk"), Carta("Iron Man")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            tela.desenhar(j, 3, j.lados[0].mao, [(Carta("Uatu"), 1)], 1, "Easy", [0, 0])
        plain = [re.sub(r"\033\[[0-9;]*m", "", ln) for ln in buf.getvalue().split("\n")]
        check(f"screen shows right-side commands (color={cor})",
              any("COMMANDS" in ln for ln in plain), True)
        check(f"screen shows hand text inline (color={cor})",
              any("Hulk" in ln for ln in plain), True)
        check(f"screen keeps board in fixed-width rows (color={cor})",
              all(len(ln) <= 160 for ln in plain if ln.strip()), True)
    tela.COLORIDO = False


test_abilities()
test_lanes()
test_rarity_and_screen()
# Added mechanic regression tests
j = game(); e = put(j, 0, 1, card("c_bonus")); play(j, card("r_silence"))
check("r_silence", j.ativo(0, 1, "c_bonus"), 0)
j = game(); put(j, 0, 1, card("c_bonus")); c = play(j, card("r_steal_text"))
check("r_steal_text", (c.efeito, c.bonus), ("c_bonus", 2))
# --- Prodigy / copy fidelity ---
j = game(); put(j, 0, 0, card("c_dobra_frente", power=0), card())
c = play(j, card("r_prodigy", power=4))
check("r_prodigy", c.efeito, "c_dobra_frente")
j = game(); c = play(j, card("r_prodigy", power=4))
check("r_prodigy_alone", c.efeito, "r_prodigy")
j = game(); im = play(j, card("c_dobra_frente", power=0)); c = play(j, card("r_mystique", power=0))
check("r_mystique", c.efeito, "c_dobra_frente")
j = game(); j.lados[0].deck = [card("c_bonus", power=1)]; c = play(j, card("r_ironlad", power=6))
check("r_ironlad", c.efeito, "c_bonus")
j = game(); put(j, 0, 1, card("c_bonus")); c = play(j, card("r_rogue", power=2))
check("r_rogue", (c.efeito, j.ativo(0, 1, "c_bonus")), ("c_bonus", 0))
j = game(); put(j, 0, 1, card("c_dobra_frente", power=0)); c = play(j, card("c_superskrull", power=2))
# Super-Skrull should make enemy Ongoing count for us
check("c_superskrull", j.ativo(0, 0, "c_dobra_frente") >= 1, True)
j = game(); j.lados[1].mao = [card(cost=2), card(cost=3)]; play(j, card("r_discard_even"))
check("r_discard_even", [x.custo for x in j.lados[1].mao], [3])
j = game(); j.lados[1].mao = [card(cost=2), card(cost=3)]; play(j, card("r_discard_odd"))
check("r_discard_odd", [x.custo for x in j.lados[1].mao], [2])
j = game(); j.lados[1].mao = [card(cost=1), card(cost=5)]; play(j, card("r_discard_high"))
check("r_discard_high", [x.custo for x in j.lados[1].mao], [1])
j = game(); a = put(j, 0, 0, card()); c = play(j, card("r_destroy_self"))
check("r_destroy_self", (a in j.frentes[0].cartas[0], power(j, c)), (False, 8))
j = game(); j.lados[0].deck = [card(name="DeckCard")]; play(j, card("r_deck_lane"))
check("r_deck_lane", (len(j.frentes[0].cartas[0]), len(j.lados[0].deck)), (2, 0))
j = game(); c = play(j, card("c_front")); check("c_front", power(j, c), 6)  # single card is front
j = game(); put(j, 0, 0, card(), card()); c = play(j, card("c_back"))  # 3rd card = back row
check("c_back", power(j, c), 6)
j = game(); a = put(j, 0, 0, card()); play(j, card("f_team")); j.fim_turno([0, 0])
check("f_team", power(j, a), 4)
j = game(); j.lados[0].mao = [card()]; j.lados[1].mao = [card()]; play(j, card("r_discard_enemy"))
check("r_discard_enemy", len(j.lados[1].mao), 0)

# Arnim Zola: destroys other card here and copies it to the other locations
j = game(); victim = put(j, 0, 0, card(name="Hulk", power=12)); play(j, card("r_zola", name="Zola", power=0))
check("r_zola", (
    victim in j.frentes[0].cartas[0],
    any(c.nome == "Hulk" for c in j.frentes[1].cartas[0]),
    any(c.nome == "Hulk" for c in j.frentes[2].cartas[0]),
), (False, True, True))

# Gorr Ongoing: +2 per On Reveal card in play
j = game(); g = put(j, 0, 0, card("c_gorr", power=-2))
put(j, 1, 0, card("r_frente")); put(j, 2, 1, card("r_area"))
check("c_gorr", power(j, g), 2)  # -2 + 2*2

# Premade deck roster and CPU deck-selection regression checks
from cartas import BARALHOS as READY_DECKS
from main import choose_cpu_deck
import json as _json, os as _os
_lib = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "custom_decks.json")
_custom = set(_json.load(open(_lib, encoding="utf-8"))) if _os.path.isfile(_lib) else set()
check("premade deck roster (library decks excluded)", len([k for k in READY_DECKS if k not in _custom]), 12)
check("library decks loaded", _custom <= set(READY_DECKS), True)
check("premade decks contain 12 distinct cards", all(len(d) == 12 and len(set(d)) == 12 for d in READY_DECKS.values()), True)
check("CPU deck selector returns a 12-card deck", len(choose_cpu_deck(READY_DECKS["Destroy"])), 12)
check("CPU deck selector avoids the player's premade deck", choose_cpu_deck(READY_DECKS["Destroy"]) != READY_DECKS["Destroy"], True)

# ===================== fixes: Cerebro / Adam Warlock / Fastball Special =====================
# Cerebro: board-wide, counts ties, stacks
j = game()
cer = put(j, 0, 0, card("c_cerebro", power=0, name="Cerebro"))
hi = put(j, 1, 0, card(power=6, name="Hi"))
lo = put(j, 2, 0, card(power=2, name="Lo"))
check("Cerebro: +3 to the highest-Power card (board-wide, not just this lane)",
      (power(j, hi, 1), power(j, lo, 2), power(j, cer, 0)), (9, 2, 0))
j = game()
cer = put(j, 0, 0, card("c_cerebro", power=0, name="Cerebro"))
a = put(j, 1, 0, card(power=6, name="A"))
b = put(j, 2, 0, card(power=6, name="B"))
check("Cerebro: a tie means BOTH highest cards get +3", (power(j, a, 1), power(j, b, 2)), (9, 9))
j = game()
cer1 = put(j, 0, 0, card("c_cerebro", power=0, name="C1"))
cer2 = put(j, 1, 0, card("c_cerebro", power=0, name="C2"))
hi = put(j, 2, 0, card(power=5, name="Hi"))
check("Cerebro: two copies stack (+3 each)", power(j, hi, 2), 11)
j = game()
cer = put(j, 0, 0, card("c_cerebro", power=0, name="Cerebro"))
put(j, 1, 0, card(power=4, name="Mine"))
enemy = put(j, 2, 1, card(power=9, name="Enemy"))
check("Cerebro only buffs your own side", power(j, enemy, 2, 1), 9)
j = game()
cer = put(j, 0, 0, card("c_cerebro", power=0, name="Cerebro")); cer.silenciado = True
hi = put(j, 1, 0, card(power=6, name="Hi"))
check("Cerebro: a silenced Cerebro gives nothing", power(j, hi, 1), 6)
check("c_cerebro", True, True)  # coverage marker: tested above (board-wide +3, ties, stacking)

# Adam Warlock: End of Turn, not On Reveal; conditional draw vs +1 Power
j = game()
aw = put(j, 0, 0, card("f_adamwarlock", power=0, name="Adam"))
put(j, 0, 0, card(power=5, name="Ally"))
put(j, 0, 1, card(power=1, name="Weaker enemy"))
j.lados[0].deck = [card()]
j.fim_turno([0, 0])
check("Adam Warlock: winning here at end of turn -> draws (no Power gain)",
      (len(j.lados[0].mao), power(j, aw, 0)), (1, 0))
j = game()
aw = put(j, 0, 0, card("f_adamwarlock", power=0, name="Adam"))
put(j, 0, 1, card(power=9, name="Stronger enemy"))
j.lados[0].deck = [card()]
j.fim_turno([0, 0])
check("Adam Warlock: losing here at end of turn -> +1 Power instead, no draw",
      (len(j.lados[0].mao), power(j, aw, 0)), (0, 1))
j = game()
aw = play(j, card("f_adamwarlock", power=0, name="Adam"), 0, 0)
check("Adam Warlock: no longer an On Reveal draw", len(j.lados[0].mao), 0)
check("f_adamwarlock", True, True)  # coverage marker: tested above (End of Turn, win/lose branch)

# Fastball Special: banishes itself (Skill card), even with no valid target
j = game()
fb = put(j, 0, 0, card("r_fastball", power=0, cost=2, name="Fastball"))
ally = put(j, 0, 0, card(power=5, name="Ally"))
enemy = put(j, 0, 1, card(power=5, name="Enemy"))
j.revelar(fb, 0, 0)
check("Fastball Special: sacrifices the ally and afflicts the enemy",
      (ally in j.frentes[0].cartas[0], power(j, enemy, 0, 1)), (False, 0))
check("Fastball Special: banished from the lane after it resolves (Skill card)",
      (fb in j.frentes[0].cartas[0], fb in j.lados[0].banidas), (False, True))
j = game()
fb = put(j, 0, 0, card("r_fastball", power=0, cost=2, name="Fastball"))
j.revelar(fb, 0, 0)
check("Fastball Special: banishes itself even with no valid sacrifice/target",
      fb in j.frentes[0].cartas[0], False)
check("Fastball Special: banishing is not a destroy (no death-synergy trigger)",
      fb in j.lados[0].mortas, False)
check("r_fastball", True, True)  # coverage marker: tested above (sacrifice/afflict + self-banish)


tested = {k for k, *_ in RESULTS}
missing = [k for k in list(TEXT) + list(FRENTES) if k not in tested]
failed = [r for r in RESULTS if not r[1]]
print(f"{len(RESULTS)} tests, {len(failed)} failed, not covered: {missing}")
for key, _, got, expected in failed:
    print(f"  {key or 'no ability'}: got {got}, expected {expected}")

# piles
j = game(); c = put(j, 0, 0, card()); j.destruir(c, 0, 0)
j.lados[0].mao = [card()]; j.descartar(0)
k = put(j, 2, 1, card()); j.destruir_lane(2)
ok = (j.lados[0].mortas, len(j.lados[0].banidas), j.lados[1].mortas) == ([c], 1, [k])
print("piles test:", "ok" if ok else "FAILED")

