# -*- coding: utf-8 -*-
"""Renderizacao em texto (terminal/CMD) - ThreeFronts."""
import os, shutil, textwrap, re
from cartas import RARIDADE, CATALOGO

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
GRAY = "\033[90m"
WHITE = "\033[97m"

RAR_COLORS = {0: GRAY, 1: BLUE, 2: YELLOW}
RAR_NAMES = {0: "Comum", 1: "Rara", 2: "Lendaria"}

def _color_on():
    if os.environ.get("NO_COLOR"):
        return False
    return True

COLOR = _color_on()

def c(text, color):
    if not COLOR or not color:
        return str(text)
    return f"{color}{text}{RESET}"

def limpar():
    os.system("cls" if os.name == "nt" else "clear")

def largura():
    return max(72, min(110, shutil.get_terminal_size((100, 30)).columns))

def line(ch="="):
    print(ch * largura())

def trunc(s, n):
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "~"

def wrap(s, w):
    return textwrap.wrap(str(s), width=max(10, w)) or [""]

def nome_cor(nome, w=0):
    rar = RARIDADE.get(nome, 0)
    t = trunc(nome, w) if w else nome
    if w:
        t = f"{t:<{w}}"
    return c(t, RAR_COLORS.get(rar))

def custo_str(n):
    return c(str(n), CYAN + BOLD)

def poder_str(n):
    return c(str(n), RED + BOLD)

def rar_tag(nome):
    rar = RARIDADE.get(nome, 0)
    return c(RAR_NAMES.get(rar, "?"), RAR_COLORS.get(rar))

def card_short(card, jogo=None, p=0):
    cost = jogo.custo_efetivo(card, p) if jogo else card.custo
    base = card.base + card.bonus
    txt = card.texto or "Sem habilidade."
    # resumir
    txt = txt.replace("On Reveal:", "OR:").replace("Ongoing:", "OG:").replace("End of Turn:", "EOT:")
    return cost, base, txt

def mostrar_mao(jogo, mao, planos):
    planejadas = {}
    for card_p, i in planos:
        planejadas[id(card_p)] = i
    print(c(f"\nSUA MAO ({len(mao)} cartas):", BOLD))
    if not mao:
        print("  (vazia)")
        return
    print(f"  {'#':>2}  {'Nome':<18} {'C/P':>5}  {'Efeito (resumo)'}")
    print("  " + "-" * (largura() - 4))
    for n, card in enumerate(mao, 1):
        cost, base, txt = card_short(card, jogo, 0)
        cp = f"{cost}/{base}"
        lane_mark = ""
        # not in hand if planned; but planned removed from mao
        resumo = trunc(txt, largura() - 36)
        rar = c("*", RAR_COLORS.get(RARIDADE.get(card.nome, 0)))
        print(f"  {n:>2}  {nome_cor(card.nome, 18)} {custo_str(cost):>2}/{poder_str(base):<2}  {resumo}")
    if planos:
        print(c("  Planejadas:", YELLOW))
        for idx, (card, lane) in enumerate(planos, 1):
            cost, base, _ = card_short(card, jogo, 0)
            lname = ["E","M","D"][lane]
            print(f"    - {card.nome} ({cost}/{base}) -> Lane {lane+1} ({lname})")

def lane_vencedor(jogo, i):
    a, b = jogo.total(i,0), jogo.total(i,1)
    if a > b: return 0
    if b > a: return 1
    return None

def mostrar_board(jogo):
    print(c("\nBOARD (3 LANES):", BOLD))
    # header
    colw = max(22, (largura() - 8) // 3)
    headers = []
    for i,f in enumerate(jogo.frentes):
        nome = f.nome if f.revelada else "???"
        headers.append(f"Lane {i+1}: {trunc(nome, colw-8)}")
    print("  " + " | ".join(f"{h:^{colw}}" for h in headers))
    print("  " + "-+-".join("-"*colw for _ in range(3)))

    # CPU side
    rows_cpu = []
    for i,f in enumerate(jogo.frentes):
        cells = []
        for card in f.cartas[1]:
            pwr = jogo.forca(card, i, 1)
            cells.append(f"{trunc(card.nome, colw-8)}({pwr})")
        if not cells: cells = ["-"]
        rows_cpu.append(cells)
    maxr = max(len(r) for r in rows_cpu)
    for r in range(maxr):
        parts = []
        for i in range(3):
            val = rows_cpu[i][r] if r < len(rows_cpu[i]) else ""
            parts.append(f"{val:^{colw}}")
        print("  " + " | ".join(parts))

    # totals / score line
    tot_parts = []
    for i in range(3):
        a,b = jogo.total(i,0), jogo.total(i,1)
        winner = lane_vencedor(jogo,i)
        left = c(f"CPU {b}", GREEN if winner==1 else (RED if winner==0 else YELLOW))
        right = c(f"VOC {a}", GREEN if winner==0 else (RED if winner==1 else YELLOW))
        # plain length for padding is tricky; use simple
        plain = f"CPU {b}  x  VOC {a}"
        mid = "CPU " + str(b) + "  x  VOC " + str(a)
        # colorized manual
        s = left + "  x  " + right
        pad = colw - len(mid)
        lp = pad//2; rp = pad - lp
        tot_parts.append(" "*lp + s + " "*rp)
    print("  " + "-+-".join("-"*colw for _ in range(3)))
    print("  " + " | ".join(tot_parts))

    # YOU side
    rows_you = []
    for i,f in enumerate(jogo.frentes):
        cells = []
        for card in f.cartas[0]:
            pwr = jogo.forca(card, i, 0)
            cells.append(f"{trunc(card.nome, colw-8)}({pwr})")
        if not cells: cells = ["-"]
        rows_you.append(cells)
    maxr = max(len(r) for r in rows_you)
    for r in range(maxr):
        parts = []
        for i in range(3):
            val = rows_you[i][r] if r < len(rows_you[i]) else ""
            parts.append(f"{val:^{colw}}")
        print("  " + " | ".join(parts))

    print("  " + "-+-".join("-"*colw for _ in range(3)))
    # lane status
    status = []
    for i in range(3):
        wnr = lane_vencedor(jogo,i)
        if wnr == 0: status.append(c("VOCE VENCE", GREEN+BOLD))
        elif wnr == 1: status.append(c("CPU VENCE", RED+BOLD))
        else: status.append(c("EMPATE", YELLOW))
    # pad manually
    parts=[]
    for s, i in zip(status, range(3)):
        plain = "VOCE VENCE" if lane_vencedor(jogo,i)==0 else ("CPU VENCE" if lane_vencedor(jogo,i)==1 else "EMPATE")
        pad = colw - len(plain)
        lp=pad//2; rp=pad-lp
        parts.append(" "*lp + s + " "*rp)
    print("  " + " | ".join(parts))

    # location effects
    print()
    for i,f in enumerate(jogo.frentes):
        txt = f.texto if f.revelada else "(revelada no turno " + str(i+1) + ")"
        nome = f.nome if f.revelada else "???"
        print(f"  L{i+1} {nome}: {trunc(txt, largura()-len(nome)-8)}")

def mostrar_historico(jogo, turno_anterior):
    print(c(f"\nHISTORICO (turno anterior {turno_anterior}):", BOLD))
    if turno_anterior < 1:
        print("  (nenhum)")
        return
    eventos = []
    for msg in jogo.log_turnos:
        if msg.startswith(f"T{turno_anterior}:"):
            eventos.append(msg.split(":",1)[1].strip())
        elif msg.startswith(f"--- TURN {turno_anterior}"):
            pass
    # also include start of this turn? no, previous turn
    if not eventos:
        # fallback: show any T{turno_anterior}
        for msg in jogo.log_turnos:
            if f"T{turno_anterior}" in msg and not msg.startswith("---"):
                eventos.append(msg)
    if not eventos:
        print("  (sem jogadas registradas)")
    else:
        for e in eventos[-10:]:
            print(f"  - {trunc(e, largura()-6)}")

def mostrar_turno(jogo, energia, mao, planos, nivel, pontos, aposta=1):
    limpar()
    line("=")
    titulo = f" THREE FRONTS  |  Turno {jogo.turno}/{jogo.ultimo}  |  Energia: {energia}  |  Aposta: {aposta}  |  CPU: {nivel} "
    print(c(titulo, BOLD + CYAN))
    line("=")
    # score
    a_lanes = sum(1 for i in range(3) if jogo.total(i,0) > jogo.total(i,1))
    b_lanes = sum(1 for i in range(3) if jogo.total(i,1) > jogo.total(i,0))
    p0 = sum(jogo.total(i,0) for i in range(3))
    p1 = sum(jogo.total(i,1) for i in range(3))
    print(f"  Placar lanes: " + c(f"VOCE {a_lanes}", GREEN) + f" x " + c(f"CPU {b_lanes}", RED) +
          f"   |   Power total: " + c(f"VOCE {p0}", GREEN) + f" x " + c(f"CPU {p1}", RED) +
          f"   |   Pontos partida: {pontos[0]} x {pontos[1]}")
    mostrar_board(jogo)
    mostrar_historico(jogo, jogo.turno - 1)
    mostrar_mao(jogo, mao, planos)

def mostrar_detalhes_carta(card, jogo=None, p=0):
    cost = jogo.custo_efetivo(card,p) if jogo else card.custo
    base = card.base + card.bonus
    print()
    line("-")
    print(c(f"  {card.nome}", BOLD))
    print(f"  Custo: {custo_str(cost)}   Power: {poder_str(base)}   Raridade: {rar_tag(card.nome)}")
    print(f"  Efeito: {card.texto}")
    if card.efeito:
        print(f"  (chave: {card.efeito})")
    line("-")

def mostrar_fim(jogo, nivel, pontos, aposta):
    limpar()
    line("=")
    print(c("  FIM DE PARTIDA", BOLD + CYAN))
    line("=")
    venc, a, b = jogo.placar()
    mostrar_board(jogo)
    p0 = sum(jogo.total(i,0) for i in range(3))
    p1 = sum(jogo.total(i,1) for i in range(3))
    print()
    print(f"  Placar por lanes: VOCE {a} x {b} CPU")
    print(f"  Power total:      VOCE {p0} x {p1} CPU")
    print()
    if venc is None:
        print(c("  RESULTADO: EMPATE!", YELLOW + BOLD))
    elif venc == 0:
        print(c("  RESULTADO: VITORIA!", GREEN + BOLD))
    else:
        print(c("  RESULTADO: DERROTA!", RED + BOLD))
    print(f"\n  Pontos acumulados: VOCE {pontos[0]} x {pontos[1]} CPU")
    line("=")

def menu_principal():
    limpar()
    line("=")
    print(c("  THREE FRONTS - MODO TEXTO (CMD)", BOLD + CYAN))
    print(c("  Simulador minimalista de card game no terminal", DIM))
    line("=")
    print("  1. Novo jogo (escolher deck)")
    print("  2. Partida rapida (deck aleatorio)")
    print("  3. Simulacao automatica (X partidas)")
    print("  4. Ver colecao de cartas")
    print("  5. Ver locais")
    print("  0. Sair")
    line("-")

def mostrar_colecao():
    from cartas import CATALOGO
    nomes = sorted(CATALOGO.keys())
    por_pagina = 15
    for ini in range(0, len(nomes), por_pagina):
        limpar()
        line("=")
        print(c(f"  COLECAO DE CARTAS ({ini+1}-{min(ini+por_pagina,len(nomes))} de {len(nomes)})", BOLD))
        line("=")
        for n in nomes[ini:ini+por_pagina]:
            card = CATALOGO[n]
            print(f"  {nome_cor(card['nome'],20)} C:{custo_str(card['custo']):>2} P:{poder_str(card['forca']):>2}  {trunc(card['texto'], largura()-40)}")
        print()
        r = input("  ENTER = proxima pagina, Q = voltar: ").strip().lower()
        if r == 'q':
            return

def mostrar_locais():
    from frentes import FRENTES
    nomes = list(FRENTES.keys())
    por_pagina = 15
    for ini in range(0, len(nomes), por_pagina):
        limpar()
        line("=")
        print(c(f"  LOCAIS ({ini+1}-{min(ini+por_pagina,len(nomes))} de {len(nomes)})", BOLD))
        line("=")
        for n in nomes[ini:ini+por_pagina]:
            tipo, texto = FRENTES[n]
            print(f"  {n:<14} {trunc(texto, largura()-18)}")
        print()
        r = input("  ENTER = proxima pagina, Q = voltar: ").strip().lower()
        if r == 'q':
            return
