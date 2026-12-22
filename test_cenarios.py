"""Controlled scenarios suite: 9 mechanics + 4 Level 5 AI decisions."""
from cartas import BARALHOS
from efeitos import Jogo, Carta
from frentes import FRENTES
import cpu


def make_game(*lanes, seed=42):
    j = Jogo(BARALHOS["Destroy"], BARALHOS["Ongoing"], seed)
    for f, name in zip(j.frentes, lanes):
        f.nome = name
        f.tipo, f.texto = FRENTES[name]
        f.revelada = True
    for s in j.lados:
        s.mao = []
        s.deck = [Carta("Misty Knight") for _ in range(6)]
    return j


def main():
    mec_pass = 0
    ia_pass = 0

    def report(idx, ok, exp, got):
        status = "PASS" if ok else "FAIL"
        print(f"Cenário {idx}: {status} (valor esperado {exp}, obtido {got})")
        return 1 if ok else 0

    # --- MECÂNICA (1..9) ---
    # 1. Onslaught + Iron Man na Citadel: poder final = base * 64
    j = make_game("Onslaught", "Harbor", "Harbor")
    j.frentes[0].cartas[0].extend([Carta("Wasp"), Carta("Iron Man"), Carta("Onslaught")])  # base 1+0+9=10
    got1 = j.total(0, 0)
    mec_pass += report(1, got1 == 640, 640, got1)

    # 2. Wave + Elysium: carta custo 6 custa 3
    j = make_game("Elysium", "Harbor", "Harbor")
    j.turno = 4
    j._wave_ate = 4
    got2 = j.custo_efetivo(Carta("Hulk"), 0)
    mec_pass += report(2, got2 == 3, 3, got2)

    # 3. Bar With No Name: desempate usa poder negativo
    j = make_game("BarNoName", "Harbor", "Harbor")
    j.frentes[0].cartas[0].append(Carta("Hulk"))  # 14 em BarNoName (-14 no tiebreak)
    j.frentes[1].cartas[0].append(Carta("Hulk"))  # 14 em Harbor (+14 no tiebreak)
    got3 = j.placar()[0]
    mec_pass += report(3, got3 is None, None, got3)

    # 4. Spectrum: On Reveal (Wong duplica)
    j = make_game("Harbor", "Harbor", "Harbor")
    am = Carta("Ant Man")  # base 1
    j.frentes[0].cartas[0].extend([Carta("Wong"), am])
    j.jogar(Carta("Spectrum"), 0, 0)
    got4 = j.forca(am, 0, 0)
    mec_pass += report(4, got4 == 5, 5, got4)

    # 5. Ordem de revelação: P1 com prioridade revela TODAS antes de P2 (Cosmo + Alioth)
    j = make_game("Harbor", "Harbor", "Harbor")
    j.frentes[0].cartas[0].append(Carta("Hulk"))  # P0 tem prioridade
    c_cosmo = Carta("Cosmo")
    c_alioth = Carta("Alioth")
    p2_a = Carta("Agent 13")
    p2_b = Carta("Agent 13")
    j.revelar_jogadas([(c_cosmo, 0), (c_alioth, 1)], [(p2_a, 0), (p2_b, 2)])
    ordem = [ev["name"] for ev in j.historico if ev["kind"] == "play"]
    got5 = (ordem[:2] == ["Cosmo", "Alioth"], len(j.lados[1].mao))  # p2_a bloqueada por Cosmo
    mec_pass += report(5, got5 == (True, 1), (True, 1), got5)

    # 6. Knull: poder = soma do poder das cartas destruídas
    j = make_game("Harbor", "Harbor", "Harbor")
    h = Carta("Hulk")       # 14
    t = Carta("The Hood")   # -3
    j.frentes[0].cartas[0].extend([h, t])
    j.destruir(h, 0, 0)
    j.destruir(t, 0, 0)
    kn = Carta("Knull")
    j.frentes[1].cartas[0].append(kn)
    got6 = j.forca(kn, 1, 0)
    mec_pass += report(6, got6 == 11, 11, got6)

    # 7. Darkhawk: +2 por carta no deck rival (3 cartas => base 3 + 6 = 9)
    j = make_game("Harbor", "Harbor", "Harbor")
    j.lados[1].deck = [Carta("Misty Knight") for _ in range(3)]
    dh = Carta("Darkhawk")
    j.frentes[0].cartas[0].append(dh)
    got7 = j.forca(dh, 0, 0)
    mec_pass += report(7, got7 == 9, 9, got7)

    # 8. TVA: jogo termina no T4, não T7
    j = make_game("Harbor", "TVA", "Limbo")
    j.turno = 3
    got8 = j.ultimo
    mec_pass += report(8, got8 == 4, 4, got8)

    # 9. Ego: não joga carta grátis, usa auto_plano()
    j = make_game("Ego", "Harbor", "Harbor")
    j.lados[0].mao = [Carta("Hulk"), Carta("Cyclops")]
    got9 = (j.tem_ego(), len(j.auto_plano(0, 6)) > 0, hasattr(j, "aplicar_ego"))
    mec_pass += report(9, got9 == (True, True, False), (True, True, False), got9)

    # --- IA NÍVEL 5 (10..13) ---
    # 10. Tem carta 6 + Sunspot na mão no T3 (ou She-Hulk), deve segurar energia
    j = make_game("Harbor", "Harbor", "Harbor")
    j.turno = 3
    j.frentes[0].cartas[0].append(Carta("Sunspot"))
    j.lados[0].mao = [Carta("The Infinaut"), Carta("She-Hulk"), Carta("Wasp")]
    plano10 = cpu.planejar(j, 0, 3, 5)
    gasto10 = sum(j.custo_efetivo(j.lados[0].mao[idx], 0) for idx, _ in plano10)
    sobra10 = 3 - gasto10
    ia_pass += report(10, sobra10 > 0, "> 0 energia guardada", sobra10)

    # 11. Lane com Onslaught's Citadel vazia -> deve priorizar carta Ongoing nela
    j = make_game("Harbor", "Onslaught", "Harbor")
    j.turno = 5
    j.lados[0].mao = [Carta("Iron Man")]
    plano11 = cpu.planejar(j, 0, 5, 5)
    got11 = plano11[0][1] if plano11 else -1
    ia_pass += report(11, got11 == 1, 1, got11)

    # 12. Lane 0 perdida por margem insuperável -> não deve desperdiçar carta lá
    j = make_game("Harbor", "Harbor", "Harbor")
    j.turno = 6
    j.frentes[0].cartas[1].extend([Carta("Hulk"), Carta("Hulk"), Carta("Hulk")])  # 42 poder na L0
    j.frentes[1].cartas[0].append(Carta("Cyclops"))  # 5 vs 0
    j.frentes[2].cartas[0].append(Carta("Cyclops"))  # 5 vs 0
    j.frentes[1].cartas[1].append(Carta("Cyclops"))  # 5 vs 5
    j.frentes[2].cartas[1].append(Carta("Cyclops"))  # 5 vs 5
    j.lados[0].mao = [Carta("Hulk")]
    plano12 = cpu.planejar(j, 0, 6, 5)
    got12 = plano12[0][1] if plano12 else -1
    ia_pass += report(12, got12 in (1, 2), "lane 1 ou 2 (não 0)", got12)

    # 13. Tem Cosmo na mão com prioridade -> deve jogar por último na revelação (ou priorizar anular)
    j = make_game("Harbor", "Harbor", "Harbor")
    j.turno = 4
    j.frentes[0].cartas[0].append(Carta("Hulk"))  # P0 tem prioridade
    j.frentes[1].cartas[1].append(Carta("Wong"))  # oponente tem Wong na lane 1
    j.lados[0].mao = [Carta("Misty Knight"), Carta("Cosmo")]
    plano13 = cpu.planejar(j, 0, 4, 5)
    # Verifica se jogou Cosmo na lane do Wong e se Cosmo é a última jogada do plano (ou única)
    cosmo_lanes = [lane for idx, lane in plano13 if j.lados[0].mao[idx].nome == "Cosmo"]
    last_is_cosmo = bool(plano13) and j.lados[0].mao[plano13[-1][0]].nome == "Cosmo"
    got13 = (cosmo_lanes == [1], last_is_cosmo)
    ia_pass += report(13, got13 == (True, True), (True, True), got13)

    print(f"Mecânica: {mec_pass}/9 | IA: {ia_pass}/4")


if __name__ == "__main__":
    main()
