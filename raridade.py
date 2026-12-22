"""Rarity of every card: 0 = common (gray), 1 = rare (blue), 2 = legendary (yellow).

It is NOT hand-picked card by card. Every card gets a SCORE from a written rubric:

    score = power + value of its ability - "par" power for its cost

  * par(cost) is the Power a plain card of that cost "should" have.
  * ABILIDADE says how many Power points each ability is worth.
  * score > 0 means the card is stronger than the curve, < 0 weaker.

Rarity then follows the score (cuts below). A few effects that bend the whole
match (destroying lanes) are pinned by OVERRIDE, whatever the stats say.
New cards from my_content.py are rated automatically with the same rubric.
"""

NOMES = ("Common", "Rare", "Legendary")

# Power a vanilla card of this cost is worth (cost 0 is a free card).
PAR = {0: 0.5, 1: 2.0, 2: 3.0, 3: 4.0, 4: 5.0, 5: 6.0, 6: 7.0}

# Worth of each ability, in Power points. Negative = it helps the enemy.
# First draft by reasoning, then corrected with 4000 bot-vs-bot games (see simular.py):
# abilities that scale with the board were worth far more than guessed, while
# late card draw, coming back from death and lane destruction were worth far less.
ABILIDADE = {
    "": 0.0,
    # --- little or no value ---
    "desc_volta": 0.0, "d_energia": 0.0, "movel": 0.0, "r_turn7": 0.0,
    "r_atrai": 0.0, "cresce_desc": 0.0, "r_devora1": 0.0, "r_rewrite": 0.5,
    "c_sozinha": 0.5, "c_cheia": 0.5, "c_cala": 0.5, "cresce_morte": 0.5,
    "r_revive": 0.5, "d_dobra": 0.5, "c_espia": 0.5, "c_espia_rival": 0.5,
    "c_espia_ambos": 1.0,
    # --- modest ---
    "r_enfraquece": 1.0, "r_frente": 1.0, "r_puxa": 1.0, "r_matilha": 1.0,
    "r_devora": 1.0, "r_empurra": 1.0, "r_energia": 1.0, "c_protege": 1.0,
    "f_frente": 1.0, "r_forja": 1.5, "f_energia": 1.5, "r_mata_fraca": 1.5,
    "r_compra2": 1.5, "r_mortos": 1.5, "r_area": 2.0, "r_clone": 2.5,
    "r_mao": 2.5, "r_negative": 3.0, "r_descarta": 2.5, "c_bonus": 2.0, "c_imune": 2.5,
    # --- strong ---
    "c_vizinha": 3.0, "r_compra": 3.0, "c_dobra_bonus": 3.0, "r_limpa": 3.0,
    "m_forte": 3.5, "r_praga": 4.0, "r_filhotes": 4.0, "r_mata_forte": 4.5,
    "c_dobra_frente": 5.0, "r_rouba": 5.0, "r_todas": 6.0,
    "r_copia": 8.0, "r_todas3": 9.0, "r_chamas": 9.0,
    # f_cresce depends on the cost (see valor)
    # --- lane destruction: swings a match both ways, measured as a net loss ---
    "r_kill_left": -1.0, "r_kill_right": -1.0, "r_kill_two": 0.0, "r_kill_sides": 0.5,
    "r_galactus": 9.0,
    # --- bad for the owner ---
    "r_dar": -2.0,
    # New disruption / positioning mechanics, conservative initial values.
    "r_silence": 2.5, "r_steal_text": 4.0,
    "r_discard_enemy": 2.0, "r_discard_even": 2.5, "r_discard_odd": 2.5,
    "r_discard_high": 3.5, "r_destroy_self": 1.0, "r_deck_lane": 3.0,
    "c_front": 1.5, "c_back": 1.5, "f_team": 2.5,
}

# Surplus needed for each rarity.
CORTE_RARA = 2.5
CORTE_LENDARIA = 6.0

# Pinned by design, not by the numbers.
OVERRIDE = {
    "Eclipse": 2,       # the Galactus effect: it can end a match on its own
}


def valor(carta):
    """Surplus over the curve. carta: dict with custo, forca, efeito."""
    e, custo = carta["efeito"], carta["custo"]
    # a card that grows +1 every turn is worth more the earlier it comes down
    if e == "f_cresce":
        ab = 0.8 * (7 - max(custo, 1))
    else:
        ab = ABILIDADE.get(e, 1.0)
    return carta["forca"] + ab - PAR[min(custo, 6)]


def classificar(nome, carta):
    if nome in OVERRIDE:
        return OVERRIDE[nome]
    v = valor(carta)
    return 2 if v >= CORTE_LENDARIA else 1 if v >= CORTE_RARA else 0


def tabela(catalogo):
    return {n: classificar(n, c) for n, c in catalogo.items()}
