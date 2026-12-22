#!/usr/bin/env python3
"""QA Orchestrator - Cycle 2: Archetype balancing + new mechanics validation."""
from __future__ import annotations

import argparse
import json
import os
import random
import traceback
from typing import Any

import cpu
from cartas import CATALOGO
from efeitos import Jogo

RESULTADOS_PATH = os.path.join(os.path.dirname(__file__) or ".", "resultados_qa_final.json")

ARCHETYPES = ["Aggro", "Midrange", "Control", "Combo"]

COMPLEX_NAMES = [
    "Kang", "Agatha Harkness", "Cosmo", "Galactus", "Mister Negative",
    "Wong", "Onslaught", "Mystique", "Arishem", "Hela",
    "Captain Marvel", "Dagger", "Human Torch", "Jeff", "Multiple Man",
    "Nightcrawler", "Iron Fist", "Hercules", "Magneto", "Juggernaut",
]
COMPLEX_NAMES = [n for n in COMPLEX_NAMES if n in CATALOGO]

KEY_CARD_SET = set(COMPLEX_NAMES) | {
    n for n, c in CATALOGO.items()
    if c.get("custo", 0) >= 5 or (c.get("efeito") or "") in (
        "r_kang", "r_agatha", "c_cosmo", "r_galactus", "r_negative",
        "c_wong", "c_onslaught", "r_mystique", "g_arishem", "r_hela",
        "movel", "m_forte",
    )
}

COMBO_SYNERGY = [
    "Wong", "Odin", "Cosmo", "Agatha Harkness", "Mystique", "Onslaught",
    "Ironheart", "White Tiger", "Hela", "Galactus", "Mister Negative",
    "Shuri", "Taskmaster", "Arnim Zola", "Sera", "Silver Surfer",
]
COMBO_SYNERGY = [n for n in COMBO_SYNERGY if n in CATALOGO]


def _pools():
    cheap = [n for n, c in CATALOGO.items() if c["custo"] <= 2]
    mid = [n for n, c in CATALOGO.items() if 3 <= c["custo"] <= 4]
    expensive = [n for n, c in CATALOGO.items() if c["custo"] >= 5]
    cost3 = [n for n, c in CATALOGO.items() if c["custo"] == 3]
    cost4 = [n for n, c in CATALOGO.items() if c["custo"] == 4]
    return cheap, mid, expensive, cost3, cost4


def make_archetype_deck(rng: random.Random, archetype: str) -> list[str]:
    cheap, mid, expensive, cost3, cost4 = _pools()
    deck: list[str] = []

    if archetype == "Aggro":
        deck += rng.sample(cheap, min(8, len(cheap)))
        libres3 = [n for n in cost3 if n not in deck]
        deck += rng.sample(libres3, min(3, len(libres3)))
        libres4 = [n for n in cost4 if n not in deck]
        if libres4:
            deck.append(rng.choice(libres4))
    elif archetype == "Midrange":
        deck += rng.sample(cheap, min(4, len(cheap)))
        libres_mid = [n for n in mid if n not in deck]
        deck += rng.sample(libres_mid, min(5, len(libres_mid)))
        libres_exp = [n for n in expensive if n not in deck]
        deck += rng.sample(libres_exp, min(3, len(libres_exp)))
    elif archetype == "Control":
        deck += rng.sample(cheap, min(3, len(cheap)))
        libres_mid = [n for n in mid if n not in deck]
        deck += rng.sample(libres_mid, min(4, len(libres_mid)))
        libres_exp = [n for n in expensive if n not in deck]
        deck += rng.sample(libres_exp, min(5, len(libres_exp)))
    else:
        syn = [n for n in COMBO_SYNERGY if n not in deck]
        rng.shuffle(syn)
        forced = syn[: min(4, len(syn))]
        deck += forced
        need_cheap = max(0, 4 - sum(1 for n in deck if CATALOGO[n]["custo"] <= 2))
        need_mid = max(0, 2 - sum(1 for n in deck if 3 <= CATALOGO[n]["custo"] <= 4))
        need_exp = max(0, 6 - sum(1 for n in deck if CATALOGO[n]["custo"] >= 5))
        for grupo, quanto in (
            ([n for n in cheap if n not in deck], need_cheap),
            ([n for n in mid if n not in deck], need_mid),
            ([n for n in expensive if n not in deck], need_exp),
        ):
            if quanto and grupo:
                deck += rng.sample(grupo, min(quanto, len(grupo)))

    while len(deck) < 12:
        extra = [n for n in CATALOGO if n not in deck]
        if not extra:
            break
        deck.append(rng.choice(extra))
    return deck[:12]


def decks_for_partida(num: int, rng: random.Random):
    idx = (num - 1) % 16
    arq_p1 = ARCHETYPES[idx // 4]
    arq_cpu = ARCHETYPES[idx % 4]
    n0 = 5 + (num % 3)
    n1 = 6 if (num % 5) else 7
    deck0 = make_archetype_deck(rng, arq_p1)
    deck1 = make_archetype_deck(rng, arq_cpu)
    return deck0, deck1, n0, n1, arq_p1, arq_cpu


def run_partida(deck0, deck1, n0, n1, seed, arq_p1: str, arq_cpu: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "partida": 0,
        "arq_p1": arq_p1,
        "arq_cpu": arq_cpu,
        "vencedor": None,
        "turnos": 0,
        "snaps_cpu": 0,
        "retreats_cpu": 0,
        "kang_rewinds": 0,
        "objectives_completos": 0,
        "erros": None,
        "aposta_final": 1,
        "observacao": "",
        "seed": seed,
        "n0": n0,
        "n1": n1,
    }
    observacoes: list[str] = []
    aposta = 1
    kang_events = 0
    snaps_cpu = 0
    retreats_cpu = 0
    objectives_completos = 0

    try:
        random.seed(seed)
        jogo = Jogo(deck0, deck1, seed)
        # Re-evaluate ultimo each iteration (locations can change match length)
        while jogo.turno < getattr(jogo, "ultimo", 6):
            energia = jogo.novo_turno()
            jogo.salvar_snapshot()
            snapshot_energia = list(energia)

            try:
                if n1 >= 5 and cpu.vai_recuar(jogo, 1, n1):
                    retreats_cpu += 1
                    observacoes.append(f"CPU recuou no turno {jogo.turno}")
                    result["vencedor"] = "P1"
                    result["turnos"] = jogo.turno
                    result["aposta_final"] = aposta
                    result["snaps_cpu"] = snaps_cpu
                    result["retreats_cpu"] = retreats_cpu
                    result["kang_rewinds"] = kang_events
                    result["objectives_completos"] = 0
                    result["observacao"] = "; ".join(observacoes)
                    return result
            except Exception:
                pass

            try:
                cpu.mover_cartas(jogo, 0, n0)
                cpu.mover_cartas(jogo, 1, n1)
            except Exception as e:
                result["erros"] = f"mover_cartas T{jogo.turno}: {e}"
                observacoes.append(result["erros"])
                break

            try:
                for p in (0, 1):
                    for i in range(3):
                        for c in list(jogo.frentes[i].cartas[p]):
                            if getattr(c, "_sim_activated", False):
                                continue
                            txt = getattr(c, "texto", "") or ""
                            if not (txt.startswith("Activate:") or c.efeito == "r_herbie"):
                                continue
                            if getattr(c, "silenciado", False):
                                continue
                            pt = getattr(c, "_played_turn", None)
                            if pt is not None and pt >= jogo.turno:
                                continue
                            if jogo.ativar(c, i, p):
                                c._sim_activated = True
            except Exception as e:
                result["erros"] = f"ativar T{jogo.turno}: {e}"
                observacoes.append(result["erros"])
                break

            try:
                if jogo.tem_agatha(0) or jogo.tem_ego():
                    jog0 = jogo.auto_plano(0, energia[0])
                else:
                    plano0 = cpu.planejar(jogo, 0, energia[0], n0)
                    jog0 = [(jogo.lados[0].mao[x], i) for x, i in plano0 if x < len(jogo.lados[0].mao)]
                if jogo.tem_agatha(1) or jogo.tem_ego():
                    jog1 = jogo.auto_plano(1, energia[1])
                else:
                    plano1 = cpu.planejar(jogo, 1, energia[1], n1)
                    jog1 = [(jogo.lados[1].mao[x], i) for x, i in plano1 if x < len(jogo.lados[1].mao)]

                for p, jogadas in ((0, jog0), (1, jog1)):
                    for c, _ in jogadas:
                        if c in jogo.lados[p].mao:
                            jogo.lados[p].mao.remove(c)
            except Exception as e:
                result["erros"] = f"planejar T{jogo.turno}: {e}"
                observacoes.append(result["erros"])
                break

            try:
                kang_hit = jogo.revelar_jogadas(jog0, jog1, skip_kang=False)
                if kang_hit or getattr(jogo, "_kang_triggered", None) is not None:
                    kang_player = jogo._kang_triggered
                    kang_events += 1
                    who = "P1" if kang_player == 0 else "CPU"
                    observacoes.append(f"Kang REWIND por {who} T{jogo.turno}")
                    jogo.restaurar_snapshot_kang(kang_player)
                    energia = list(snapshot_energia)

                    if jogo.tem_agatha(0) or jogo.tem_ego():
                        jog0 = jogo.auto_plano(0, energia[0])
                    else:
                        plano0 = cpu.planejar(jogo, 0, energia[0], n0)
                        jog0 = [(jogo.lados[0].mao[x], i) for x, i in plano0 if x < len(jogo.lados[0].mao)]
                    if jogo.tem_agatha(1) or jogo.tem_ego():
                        jog1 = jogo.auto_plano(1, energia[1])
                    else:
                        plano1 = cpu.planejar(jogo, 1, energia[1], n1)
                        jog1 = [(jogo.lados[1].mao[x], i) for x, i in plano1 if x < len(jogo.lados[1].mao)]

                    for p, jogadas in ((0, jog0), (1, jog1)):
                        for c, _ in jogadas:
                            if c in jogo.lados[p].mao:
                                jogo.lados[p].mao.remove(c)
                    jogo.revelar_jogadas(jog0, jog1, skip_kang=True)
            except Exception as e:
                result["erros"] = f"revelar T{jogo.turno}: {e}"
                observacoes.append(result["erros"])
                break

            try:
                jogo.fim_turno([0, 0])
            except Exception as e:
                result["erros"] = f"fim_turno T{jogo.turno}: {e}"
                observacoes.append(result["erros"])
                break

            try:
                for i in range(3):
                    for p in (0, 1):
                        if len(jogo.frentes[i].cartas[p]) > 4:
                            msg = f"lane overflow L{i} P{p} T{jogo.turno}"
                            result["erros"] = msg
                            observacoes.append(msg)
                for p in (0, 1):
                    if len(jogo.lados[p].mao) > 7:
                        msg = f"hand>7 P{p} T{jogo.turno}"
                        result["erros"] = msg
                        observacoes.append(msg)
            except Exception:
                pass

            if result["erros"]:
                break

            if jogo.turno >= 4 and n1 >= 5 and aposta < 8:
                try:
                    if cpu.vai_snap(jogo, 1, n1, aposta):
                        aposta *= 2
                        snaps_cpu += 1
                        observacoes.append(f"CPU Snap T{jogo.turno} aposta={aposta}")
                except Exception:
                    try:
                        t0 = sum(jogo.total(i, 0) for i in range(3))
                        t1 = sum(jogo.total(i, 1) for i in range(3))
                        if abs(t0 - t1) >= 8:
                            aposta *= 2
                            snaps_cpu += 1
                            observacoes.append(f"Snap heuristico CPU T{jogo.turno} aposta={aposta}")
                    except Exception:
                        pass

        result["turnos"] = jogo.turno
        result["aposta_final"] = aposta
        result["snaps_cpu"] = snaps_cpu
        result["retreats_cpu"] = retreats_cpu
        result["kang_rewinds"] = kang_events

        # Contar Objectives completados
        try:
            for i in range(3):
                for p in (0, 1):
                    for c in jogo.frentes[i].cartas[p]:
                        if getattr(c, "objetivo_completo", False):
                            objectives_completos += 1
            for p in (0, 1):
                for c in getattr(jogo.lados[p], "mao", []) + getattr(jogo.lados[p], "descarte", []) + getattr(jogo.lados[p], "baralho", []):
                    if getattr(c, "objetivo_completo", False):
                        objectives_completos += 1
        except Exception:
            pass
        result["objectives_completos"] = objectives_completos

        if kang_events:
            observacoes.append(f"Kang ativou {kang_events}x")

        if result["erros"] is None:
            try:
                venc, a, b = jogo.placar()
                if venc is None:
                    result["vencedor"] = "Empate"
                elif venc == 0:
                    result["vencedor"] = "P1"
                else:
                    result["vencedor"] = "CPU"
            except Exception as e:
                result["erros"] = f"placar: {e}"
                result["vencedor"] = "Erro"
                observacoes.append(result["erros"])
        else:
            result["vencedor"] = result["vencedor"] or "Erro"

        result["observacao"] = "; ".join(observacoes) if observacoes else ""

    except Exception as e:
        result["erros"] = f"{type(e).__name__}: {e}"
        result["vencedor"] = "Crash"
        result["observacao"] = traceback.format_exc(limit=3)[-250:]
        result["snaps_cpu"] = snaps_cpu
        result["retreats_cpu"] = retreats_cpu
        result["kang_rewinds"] = kang_events
        result["objectives_completos"] = objectives_completos
        result["turnos"] = result.get("turnos", 0)

    return result


def load_resultados() -> list[dict]:
    if os.path.isfile(RESULTADOS_PATH):
        try:
            with open(RESULTADOS_PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_resultados(rows: list[dict]) -> None:
    with open(RESULTADOS_PATH, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lote", type=int, default=50)
    parser.add_argument("--inicio", type=int, default=0)
    parser.add_argument("--fim", type=int, default=0)
    parser.add_argument("--seed0", type=int, default=20261220)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    if args.reset:
        save_resultados([])

    rows = load_resultados()
    existing_nums = {r.get("partida", 0) for r in rows}
    max_done = max(existing_nums) if existing_nums else 0

    if args.inicio > 0 and args.fim > 0:
        start, end = args.inicio, args.fim
    else:
        start = max_done + 1
        end = start + args.lote - 1

    rows = [r for r in rows if not (start <= r.get("partida", 0) <= end)]

    for num in range(start, end + 1):
        seed = args.seed0 * 10000 + num
        rng = random.Random(seed)
        deck0, deck1, n0, n1, arq_p1, arq_cpu = decks_for_partida(num, rng)
        res = run_partida(deck0, deck1, n0, n1, seed, arq_p1, arq_cpu)
        res["partida"] = num
        rows.append(res)

    rows.sort(key=lambda r: r.get("partida", 0))
    save_resultados(rows)

    batch = [r for r in rows if start <= r.get("partida", 0) <= end]
    v_p1 = sum(1 for r in batch if r.get("vencedor") == "P1")
    v_cpu = sum(1 for r in batch if r.get("vencedor") == "CPU")
    emp = sum(1 for r in batch if r.get("vencedor") == "Empate")
    bugs = sum(1 for r in batch if r.get("erros"))
    total_snaps = sum(r.get("snaps_cpu", 0) for r in batch)
    total_retreats = sum(r.get("retreats_cpu", 0) for r in batch)
    total_kang = sum(r.get("kang_rewinds", 0) for r in batch)
    total_obj = sum(r.get("objectives_completos", 0) for r in batch)

    arq_stats: dict[str, dict] = {}
    for a in ARCHETYPES:
        arq_stats[a] = {"games": 0, "wins_as_p1": 0, "wins_as_cpu": 0}

    for r in batch:
        a1 = r.get("arq_p1")
        a2 = r.get("arq_cpu")
        if a1 in arq_stats:
            arq_stats[a1]["games"] += 1
            if r.get("vencedor") == "P1":
                arq_stats[a1]["wins_as_p1"] += 1
        if a2 in arq_stats:
            arq_stats[a2]["games"] += 1
            if r.get("vencedor") == "CPU":
                arq_stats[a2]["wins_as_cpu"] += 1

    anomalia = "Nenhuma"
    for r in batch:
        if r.get("erros"):
            anomalia = f"P{r['partida']}: {r['erros'][:80]}"
            break
        obs = r.get("observacao") or ""
        if "Kang" in obs or "recuou" in obs or "overflow" in obs:
            anomalia = f"P{r['partida']}: {obs[:80]}"
            break

    print(f"START={start}")
    print(f"END={end}")
    print(f"P1={v_p1}")
    print(f"CPU={v_cpu}")
    print(f"EMP={emp}")
    print(f"SNAPS_CPU={total_snaps}")
    print(f"RETREATS_CPU={total_retreats}")
    print(f"KANG={total_kang}")
    print(f"OBJ={total_obj}")
    print(f"BUGS={bugs}")
    print(f"ANOM={anomalia}")
    for a in ARCHETYPES:
        s = arq_stats[a]
        print(f"ARQ_{a.upper()}=g{s['games']}_p1w{s['wins_as_p1']}_cpuw{s['wins_as_cpu']}")


if __name__ == "__main__":
    main()
