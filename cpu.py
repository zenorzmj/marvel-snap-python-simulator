"""Opponent AI — Impossible / Grandmaster / Learning.
Level 5: advanced weighted heuristics (no hand peeking).
Level 6: minimax alpha-beta depth 2 using L5 eval.
Level 7: same as L6 but with online heuristic-weight tuner
         persisted in bot_memory.json.
"""
from __future__ import annotations

import copy
import json
import os
import random
from pathlib import Path
from typing import Any, Optional

NIVEIS = {5: "Impossible", 6: "Grandmaster", 7: "Learning"}
RATES = {5: 1500, 6: 2000, 7: 2500}

_MEMORY_PATH = Path(__file__).resolve().parent / "bot_memory.json"

# Default heuristic weights (tuned online by level 7)
_DEFAULT_WEIGHTS = {
    "win_lane": 130.0,
    "tie_lane": 14.0,
    "loss_lane": -45.0,
    "secure_margin": 0.7,
    "energy_eff": 1.5,
    "energy_waste": -2.5,
    "fill_empty": 1.8,
    "single_slot_good": 12.0,
    "single_slot_bad": -14.0,
    "overkill": -6.0,
    "location_synergy": 4.0,
    "high_impact": 6.0,
    "ongoing": 1.6,
    "hand_size": 1.1,
    "board_presence": 0.55,
    "endgame_win": 220.0,
    "priority_finisher": 5.0,
}

_weights = dict(_DEFAULT_WEIGHTS)
_memory_loaded = False


def _load_memory():
    global _weights, _memory_loaded
    if _memory_loaded:
        return
    _memory_loaded = True
    try:
        if _MEMORY_PATH.exists():
            data = json.loads(_MEMORY_PATH.read_text(encoding="utf-8"))
            w = data.get("weights")
            if isinstance(w, dict):
                for k, v in w.items():
                    if k in _weights and isinstance(v, (int, float)):
                        _weights[k] = float(v)
    except Exception:
        pass


def _save_memory():
    try:
        payload = {"weights": _weights}
        _MEMORY_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass


def registrar_resultado(vitoria: bool):
    """Call after a finished game (level 7). Slightly nudges weights."""
    _load_memory()
    delta = 0.04 if vitoria else -0.03
    # Emphasize the strategies that matter most for winning 2 lanes
    keys = ("win_lane", "secure_margin", "energy_eff", "single_slot_good",
            "location_synergy", "priority_finisher", "overkill")
    for k in keys:
        _weights[k] = max(0.1, _weights[k] * (1.0 + delta))
    # Keep loss penalty responsive
    _weights["loss_lane"] = min(-10.0, _weights["loss_lane"] * (1.0 - delta * 0.5))
    _save_memory()


def _card_power(c):
    return (c.base or 0) + (c.bonus or 0)


def _is_high_impact(c):
    e = c.efeito or ""
    if e in ("r_galactus", "r_odin", "r_devora", "r_destroy", "r_massacre",
             "c_tribunal", "r_silence", "r_enchantress", "r_mata_forte",
             "r_killmonger", "c_death", "c_shehulk", "r_alioth"):
        return True
    if _card_power(c) >= 10:
        return True
    return False


def _effective_limit(jogo, i):
    t = jogo.tipo(i)
    if t == "destruida":
        return 0
    if t == "so_um":
        return 1
    if t == "ruinas":
        return 2
    if t == "bridge":
        return 1
    return 4


def _is_single_slot(jogo, i):
    return _effective_limit(jogo, i) <= 1


def _location_power_modifier(jogo, i, c):
    t = jogo.tipo(i)
    base = _card_power(c)
    bonus = 0.0
    if t == "forja":
        bonus += 2.0
    if t == "pantano" and c.custo <= 1:
        bonus += 3.0
    if t == "sozinho":
        bonus += 5.0
    if t == "throneroom":
        bonus += max(0, base) * 0.4
    if t == "arena" and not (c.efeito or ""):
        bonus += 3.0
    if t == "elysium":
        bonus += 0.5
    if t == "utopia" and c.custo in (3, 4):
        bonus += 2.5
    if t == "roundtable" and c.custo >= 4:
        bonus += 1.5
    return bonus


def _location_synergy(jogo, i, c):
    """Extra score for playing a card that matches the location text."""
    t = jogo.tipo(i)
    e = c.efeito or ""
    s = 0.0
    if t == "onslaught_cit" and e.startswith("c_"):
        s += 5.0
    if t == "eco" and e.startswith("r_"):
        s += 3.5
    if t == "forja":
        s += 1.8
    if t == "throneroom" and _card_power(c) >= 6:
        s += 3.0
    if t == "utopia" and c.custo in (3, 4):
        s += 3.0
    if t == "roundtable" and c.custo >= 4:
        s += 2.0
    if t == "sozinho" and _card_power(c) >= 5:
        s += 4.0
    if t == "pantano" and c.custo <= 1:
        s += 2.5
    if t == "nidavell":
        s += 1.5
    return s


def avaliar(jogo, p, ver_mao_rival=False):
    """Level-5 weighted evaluation. Never peeks at opponent hand/deck."""
    _load_memory()
    W = _weights

    margens = [jogo.total(i, p) - jogo.total(i, 1 - p) for i in range(3)]
    wins = sum(1 for m in margens if m > 0)
    ties = sum(1 for m in margens if m == 0)
    losses = 3 - wins - ties

    nota = wins * W["win_lane"] + ties * W["tie_lane"] + losses * W["loss_lane"]

    sorted_m = sorted(margens, reverse=True)
    for rank, m in enumerate(sorted_m):
        if rank < 2:
            if m > 0:
                # Reward secure but not absurd overkill
                secure = min(m, 12)
                over = max(0, m - 8)
                nota += 24 + secure * W["secure_margin"] + over * W["overkill"]
            elif m == 0:
                nota += 5
            else:
                nota += max(-45, m) * 3.0
        else:
            if m > 0:
                nota += 3 + min(m, 6) * 0.15
            else:
                nota += max(-12, m) * 0.25

    nota += sum(margens) * 0.18
    nota += len(jogo.lados[p].mao) * W["hand_size"]
    nota -= len(jogo.lados[1 - p].mao) * 0.45
    nota += sum(len(f.cartas[p]) for f in jogo.frentes) * W["board_presence"]

    for i, f in enumerate(jogo.frentes):
        mine = list(f.cartas[p])
        opp = list(f.cartas[1 - p])
        lim = _effective_limit(jogo, i)
        single = lim <= 1

        ongoings = sum(1 for c in mine if (c.efeito or "").startswith("c_") and not c.silenciado)
        nota += ongoings * W["ongoing"]

        if any(c.efeito == "c_cosmo" and not c.silenciado for c in mine):
            if any((c.efeito or "").startswith("r_") for c in opp):
                nota += 9

        if any(c.efeito == "c_lock" and not c.silenciado for c in mine):
            if margens[i] > 0:
                nota += 15

        if single and mine:
            pw = _card_power(mine[0])
            loc_mod = _location_power_modifier(jogo, i, mine[0])
            effective = pw + loc_mod
            if effective >= 10:
                nota += W["single_slot_good"] + 6
            elif effective >= 7:
                nota += W["single_slot_good"]
            elif effective >= 5:
                nota += 6
            elif effective <= 3:
                nota += W["single_slot_bad"]
            elif effective <= 4:
                nota += W["single_slot_bad"] * 0.5
            if margens[i] > 0:
                nota += 4

        if not single:
            if len(mine) >= 1 and len(mine) < lim and _card_power(mine[0]) >= 5:
                nota += 2.5
            if len(mine) >= 2:
                nota += 1.1
                if mine[-1].efeito in ("r_prodigy", "r_mystique", "r_absorbing"):
                    nota += 3.8

        if margens[i] > 18 and len(mine) >= 3:
            nota += W["overkill"] * 0.8

        ones = sum(1 for c in mine if c.custo == 1)
        if ones >= 3:
            nota -= 2.5

        t = jogo.tipo(i)
        if t == "forja" and mine:
            nota += 1.5 * len(mine)
        if t == "throneroom" and mine:
            best = max(_card_power(c) for c in mine)
            nota += best * 0.25

    turns_left = max(0, jogo.ultimo - jogo.turno)
    if turns_left <= 1:
        nota = wins * W["endgame_win"] + ties * 18 + sum(max(0, m) for m in margens) * 0.35
        if wins >= 2:
            nota += 90
        elif wins == 1 and ties >= 1:
            nota += 30
    elif turns_left == 2:
        nota += wins * 25

    return nota


def _eval(jogo, p):
    return avaliar(jogo, p, ver_mao_rival=False)


def simular(jogo, plano, p):
    copia = copy.deepcopy(jogo)
    copia.rng.seed(hash((id(plano), random.random())) % (2 ** 32))
    cartas = []
    for idx, i in plano:
        if idx < len(copia.lados[p].mao):
            cartas.append((copia.lados[p].mao[idx], i))
    for c, _ in cartas:
        if c in copia.lados[p].mao:
            copia.lados[p].mao.remove(c)
    for c, i in cartas:
        copia.jogar(c, i, p)
    return _eval(copia, p)


def validos(jogo, p, plano, energia):
    usados = {idx for idx, _ in plano}
    gasto = sum(jogo.custo_efetivo(jogo.lados[p].mao[idx], p) for idx in usados)
    for idx, c in enumerate(jogo.lados[p].mao):
        if idx in usados or jogo.custo_efetivo(c, p) > energia - gasto:
            continue
        for i in range(3):
            ocupado = sum(j == i for _, j in plano)
            lim = _effective_limit(jogo, i)
            if (jogo.pode_jogar(c, i, p)
                    and len(jogo.frentes[i].cartas[p]) + ocupado < lim):
                yield (idx, i)


def _lane_fill_bonus(jogo, p, tentativa):
    W = _weights
    bonus = 0.0
    counts = [len(jogo.frentes[i].cartas[p]) for i in range(3)]
    for _, lane in tentativa:
        if counts[lane] == 0:
            if _is_single_slot(jogo, lane):
                bonus += W["fill_empty"] * 1.6
            else:
                bonus += W["fill_empty"]
        counts[lane] += 1
    return bonus


def _energy_efficiency(jogo, p, tentativa, energia):
    W = _weights
    if not tentativa:
        return -3.0 if jogo.turno >= 4 else -0.5
    gasto = sum(jogo.custo_efetivo(jogo.lados[p].mao[x], p) for x, _ in tentativa)
    waste = energia - gasto
    if jogo.turno >= 5:
        return gasto * W["energy_eff"] * 1.1 - waste * abs(W["energy_waste"]) * 1.1
    if jogo.turno >= 4:
        return gasto * W["energy_eff"] - waste * abs(W["energy_waste"])
    if jogo.turno >= 3:
        return gasto * W["energy_eff"] * 0.75 - waste * abs(W["energy_waste"]) * 0.4
    return gasto * 0.55 - waste * 0.25


def _priority_card_bonus(jogo, p, tentativa):
    W = _weights
    bonus = 0.0
    hand = jogo.lados[p].mao
    for x, lane in tentativa:
        if x >= len(hand):
            continue
        c = hand[x]
        e = c.efeito or ""
        cost = jogo.custo_efetivo(c, p)
        pw = _card_power(c)
        single = _is_single_slot(jogo, lane)

        if single:
            loc_mod = _location_power_modifier(jogo, lane, c)
            effective = pw + loc_mod
            if effective >= 9:
                bonus += W["single_slot_good"] + 2
            elif effective >= 6:
                bonus += W["single_slot_good"] * 0.65
            elif effective >= 4:
                bonus += 2.0
            else:
                bonus += W["single_slot_bad"]
            if _is_high_impact(c) or pw >= 8:
                bonus += W["high_impact"]
            if jogo.turno <= 3 and effective < 5:
                bonus -= 6.0
        else:
            bonus += _location_synergy(jogo, lane, c) * (W["location_synergy"] / 4.0)

        if jogo.turno >= 5 and pw >= 8:
            bonus += W["priority_finisher"]
        if jogo.turno >= 4 and e in ("r_galactus", "c_tribunal", "r_odin", "c_death", "r_alioth"):
            bonus += W["priority_finisher"] + 2

        if jogo.turno <= 2 and cost >= 5:
            bonus -= 3.5
        if jogo.turno <= 3 and cost >= 6:
            bonus -= 2.5

        if e == "r_mata_forte":
            opp = jogo.frentes[lane].cartas[1 - p]
            if any(_card_power(x) >= 9 for x in opp):
                bonus += 10.0
            else:
                bonus -= 4.0
        if e in ("r_enchantress", "r_silence"):
            opp = jogo.frentes[lane].cartas[1 - p]
            if any((x.efeito or "").startswith("c_") and not x.silenciado for x in opp):
                bonus += 8.0
            else:
                bonus -= 1.5
        if e == "c_cosmo":
            opp = jogo.frentes[lane].cartas[1 - p]
            if any((x.efeito or "").startswith("r_") for x in opp):
                bonus += 6.0
        if e == "r_killmonger":
            opp_ones = sum(1 for f in jogo.frentes for x in f.cartas[1 - p] if x.custo == 1)
            my_ones = sum(1 for f in jogo.frentes for x in f.cartas[p] if x.custo == 1)
            bonus += opp_ones * 3.5 - my_ones * 2.8

    return bonus


def _score_plano(jogo, p, plano, energia):
    """Full weighted score used by level 5 and as leaf eval for higher levels."""
    sc = simular(jogo, plano, p)
    sc += _energy_efficiency(jogo, p, plano, energia)
    sc += _lane_fill_bonus(jogo, p, plano)
    sc += _priority_card_bonus(jogo, p, plano)

    hand = jogo.lados[p].mao
    lane_margins = [jogo.total(j, p) - jogo.total(j, 1 - p) for j in range(3)]
    turns_rem = max(1, jogo.ultimo - jogo.turno + 1)
    mult_lanes = {"onslaught_cit", "eco", "nexus", "shurilab", "barsinister",
                  "mojoworld", "throneroom"}

    for pos, (idx, lane) in enumerate(plano):
        if idx >= len(hand):
            continue
        c = hand[idx]
        t_lane = jogo.tipo(lane)
        if lane_margins[lane] <= -(16 + 4 * turns_rem):
            sc -= 18.0
        if t_lane in mult_lanes:
            sc += 4.5
            if (c.efeito or "").startswith("c_") and t_lane == "onslaught_cit":
                sc += 2.5
            if (c.efeito or "").startswith("r_") and t_lane == "eco":
                sc += 2.5
        if _is_single_slot(jogo, lane):
            eff = _card_power(c) + _location_power_modifier(jogo, lane, c)
            sc += 6.0 if eff >= 8 else (-10.0 if eff <= 3 else 0.0)
    return sc


def _planejar_heuristico(jogo, p, energia):
    """Level 5: greedy sequential addition of the best single move."""
    _load_memory()
    plano = []
    best_score = _score_plano(jogo, p, [], energia)
    for _ in range(6):
        opcoes = list(validos(jogo, p, plano, energia))
        if not opcoes:
            break
        melhor_o, melhor_s = None, best_score
        for o in opcoes:
            s = _score_plano(jogo, p, plano + [o], energia)
            if s > melhor_s:
                melhor_s, melhor_o = s, o
        if melhor_o is None:
            break
        plano.append(melhor_o)
        best_score = melhor_s
    return plano


# ---------- Minimax (level 6 / 7) ----------
def _aplicar_plano(jogo, plano, p):
    """Apply a list of (hand_idx, lane) on a deep copy; returns the copy."""
    copia = copy.deepcopy(jogo)
    # Map original indices carefully because removals shift the list
    hand = list(copia.lados[p].mao)
    used = set()
    ordered = []
    for idx, lane in plano:
        if idx in used or idx >= len(jogo.lados[p].mao):
            continue
        # Find the corresponding card object in the copy by identity of name+cost+efeito
        orig = jogo.lados[p].mao[idx]
        match = None
        for c in hand:
            if c is not None and c.nome == orig.nome and c.custo == orig.custo and c.efeito == orig.efeito:
                match = c
                break
        if match is None:
            continue
        hand[hand.index(match)] = None
        ordered.append((match, lane))
        used.add(idx)
    for c, lane in ordered:
        if c in copia.lados[p].mao:
            copia.lados[p].mao.remove(c)
        copia.jogar(c, lane, p)
    return copia


def _gerar_planos(jogo, p, energia, max_planos=24):
    """Generate a bounded set of candidate plans via beam of width ~8."""
    feixe = [([], _score_plano(jogo, p, [], energia))]
    resultados = [([], feixe[0][1])]
    depth = 0
    while feixe and depth < 5:
        novos = []
        for plano, _ in feixe:
            for o in validos(jogo, p, plano, energia):
                tent = plano + [o]
                sc = _score_plano(jogo, p, tent, energia)
                novos.append((tent, sc))
                resultados.append((tent, sc))
        if not novos:
            break
        novos.sort(key=lambda t: t[1], reverse=True)
        feixe = novos[:8]
        depth += 1
    resultados.sort(key=lambda t: t[1], reverse=True)
    # unique by frozenset of moves
    seen = set()
    unique = []
    for pl, sc in resultados:
        key = frozenset(pl)
        if key not in seen:
            seen.add(key)
            unique.append(pl)
        if len(unique) >= max_planos:
            break
    return unique


def _minimax_ab(jogo, p, energia_bot, energia_player, depth, alpha, beta, maximizing):
    """
    depth counts plies. At leaf (depth==0) use L5 heuristic from bot's perspective.
    maximizing=True means it is bot's turn to choose a plan.
    """
    if depth == 0:
        return _eval(jogo, p), None

    if maximizing:
        best_val = -1e18
        best_plan = []
        candidatos = _gerar_planos(jogo, p, energia_bot, max_planos=16)
        if not candidatos:
            return _eval(jogo, p), []
        for plan in candidatos:
            filho = _aplicar_plano(jogo, plan, p)
            # After bot plays we would normally advance the turn; for depth-2
            # we only look one ply ahead for the opponent, so we evaluate the
            # resulting static position or let the opponent answer.
            val, _ = _minimax_ab(filho, p, energia_bot, energia_player,
                                 depth - 1, alpha, beta, False)
            if val > best_val:
                best_val = val
                best_plan = plan
            alpha = max(alpha, best_val)
            if beta <= alpha:
                break
        return best_val, best_plan
    else:
        # Opponent reply: we do NOT know opponent hand, so we approximate
        # by assuming the opponent will try to minimise our eval via the
        # best lane-contesting heuristic on visible board only.
        # Generate a few "threat" modifications: opponent adds power to the
        # lanes they are losing / contesting.
        best_val = 1e18
        # Simple null-move style: evaluate current, then a few synthetic
        # power swings on contested lanes.
        base = _eval(jogo, p)
        best_val = min(best_val, base)
        for i in range(3):
            if jogo.frentes[i].tipo == "destruida":
                continue
            # Simulate opponent dropping ~4-6 power (typical mid-cost body)
            copia = copy.deepcopy(jogo)
            # add a phantom token to opponent side
            from efeitos import Carta
            phantom = Carta("Phantom", dict(nome="Phantom", custo=3, forca=5,
                                            efeito="", texto="", criada=True))
            if copia.cabe(i, 1 - p):
                copia.frentes[i].cartas[1 - p].append(phantom)
                val = _eval(copia, p)
                if val < best_val:
                    best_val = val
        beta = min(beta, best_val)
        return best_val, None


def _planejar_minimax(jogo, p, energia):
    """Level 6/7 entry: depth-2 alpha-beta."""
    _load_memory()
    # Approximate player energy as current turn number (standard Snap curve)
    energia_player = max(1, min(6, jogo.turno))
    _, plano = _minimax_ab(jogo, p, energia, energia_player,
                           depth=2, alpha=-1e18, beta=1e18, maximizing=True)
    return plano or []


def planejar(jogo: Any, p: int, energia: int, nivel: int) -> list:
    """Return list of (hand_index, lane) for the bot to play this turn.

    Levels 1-4 removed. 5 = heuristics, 6 = minimax, 7 = minimax + learning.
    """
    nivel = int(nivel)
    if nivel < 5:
        nivel = 5
    if nivel > 7:
        nivel = 7

    if nivel == 5:
        return _planejar_heuristico(jogo, p, energia)
    # 6 and 7 share the search; 7 only differs by weight adaptation
    return _planejar_minimax(jogo, p, energia)


def mover_cartas(jogo: Any, p: int, nivel: int) -> None:
    """Move moveable cards for player p if the move improves evaluation."""
    nivel = max(5, min(7, int(nivel)))
    for i in range(3):
        for c in list(jogo.frentes[i].cartas[p]):
            if c.efeito in ("movel", "m_forte") and not c.moveu:
                base = _eval(jogo, p)
                destino = None
                for j in range(3):
                    if j == i:
                        continue
                    if _is_single_slot(jogo, i) and _card_power(c) >= 6:
                        continue
                    copia = copy.deepcopy(jogo)
                    try:
                        idx = jogo.frentes[i].cartas[p].index(c)
                        x = copia.frentes[i].cartas[p][idx]
                    except (ValueError, IndexError):
                        continue
                    threshold = 0.8
                    if copia.mover(x, i, j, p) and _eval(copia, p) > base + threshold:
                        base = _eval(copia, p)
                        destino = j
                if destino is not None and jogo.mover(c, i, destino, p):
                    c.moveu = True


def vai_recuar(jogo: Any, p: int, nivel: int) -> bool:
    """Decide whether the bot should retreat.

    Level 5: conservative — only on the final turn with a crushing deficit.
    Levels 6/7: more aggressive — also retreat on turn 5+ when already losing
    2 lanes by a meaningful margin (>= 10 power each).
    """
    nivel = max(5, min(7, int(nivel)))
    margens = [jogo.total(i, p) - jogo.total(i, 1 - p) for i in range(3)]
    lanes_perdidas = sum(1 for m in margens if m <= -10)
    sorted_m = sorted(margens, reverse=True)

    if nivel >= 6:
        # T5+: mathematically lost 2 lanes
        if jogo.turno >= max(5, jogo.ultimo - 1) and lanes_perdidas >= 2:
            return True
        # Final turn, clearly lost
        if jogo.turno >= jogo.ultimo and sorted_m[1] < -18:
            return True
        return False

    # Level 5 — original conservative rule
    if jogo.turno != jogo.ultimo:
        return False
    return sorted_m[1] < -28


def vai_snap(jogo: Any, p: int, nivel: int, aposta_atual: int = 1) -> bool:
    """Return True if the bot should double the stake (Snap).

    Conditions (all levels): turn >= 4 and current stake < 8.
    Level 5: margin >= 12 in at least 2 lanes.
    Levels 6/7: margin >= 8 in 2 lanes, or strong eval advantage.
    """
    nivel = max(5, min(7, int(nivel)))
    if jogo.turno < 4:
        return False
    if aposta_atual >= 8:
        return False

    margens = [jogo.total(i, p) - jogo.total(i, 1 - p) for i in range(3)]
    if nivel >= 6:
        fortes = sum(1 for m in margens if m >= 8)
        if fortes >= 2:
            return True
        # Secondary signal: evaluation clearly favours us
        try:
            minha = avaliar(jogo, p)
            rival = avaliar(jogo, 1 - p)
            if minha - rival >= 80 and sum(1 for m in margens if m > 0) >= 2:
                return True
        except Exception:
            pass
        return False

    # Level 5 heuristic
    fortes = sum(1 for m in margens if m >= 12)
    return fortes >= 2


def planejar_vendo(jogo, planos_jogador, energia, nivel=6):
    """
    Counter-play entry point. Does NOT look at the real player hand;
    only applies the already-committed plays that the engine supplies.
    """
    nivel = max(5, min(7, int(nivel)))
    copia = copy.deepcopy(jogo)
    copia.rng.seed(random.random())
    for c, i in planos_jogador:
        if c in copia.lados[0].mao:
            copia.lados[0].mao.remove(c)
        copia.jogar(c, i, 0)
    reais = len(jogo.lados[1].mao)
    plano = planejar(copia, 1, energia, nivel)
    return [(x, i) for x, i in plano if x < reais and jogo.cabe(i, 1)]