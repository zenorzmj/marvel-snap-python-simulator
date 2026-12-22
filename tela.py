"""Window drawing: board on the left, command help on the right. (CMD/minimalista)"""
from __future__ import annotations
from typing import Any, Optional
import os, re, shutil, sys, textwrap

LADOS = ("LEFT", "MIDDLE", "RIGHT")
LANE_KEYS = {"L":0,"M":1,"R":2,"1":0,"2":1,"3":2}

RESET = "\033[0m"
RED = "\033[91m"
BLUE = "\033[94m"
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
GRAY = "\033[90m"
WHITE = "\033[97m"
BOLD = "\033[1m"
DIM = "\033[2m"

_ANSI = re.compile(r"\033\[[0-9;]*m")

def _color_on():
    if os.environ.get("NO_COLOR"):
        return False
    if os.name == "nt":
        os.system("")  # enable VT on Windows
    return True

COLOR = _color_on()

def S(txt: object, color: str = "") -> str:
    """Wrap text in an ANSI color when colors are on."""
    if not COLOR or not color:
        return str(txt)
    return f"{color}{txt}{RESET}"

def limpar() -> None:
    """Clear the terminal."""
    os.system("cls" if os.name == "nt" else "clear")

def vislen(s: object) -> int:
    """Length of a string without ANSI codes."""
    return len(_ANSI.sub("", str(s)))

def pad_visible(s: object, w: int) -> str:
    """Pad or cut a string to a visible width."""
    s = str(s)
    v = vislen(s)
    if v > w:
        return _ANSI.sub("", s)[:w]
    return s + " " * (w - v)

def trunc(s: object, n: int) -> str:
    """Shorten a string to `n` characters."""
    s = str(s)
    return s if len(s) <= n else s[: max(0, n-2)] + ".." if n > 2 else s[:n]

def slot_cell(name: Optional[str], power: Optional[int], w: int = 14) -> str:
    """Format one board slot."""
    if name is None or name == "--":
        return pad_visible(S(f"{'--':<10} --", GRAY), w)
    nm = trunc(name, 10)
    if power is None:
        pcol = S("--", GRAY)
        pplain = "--"
    else:
        pplain = f"{power:>2}"
        if isinstance(power, int) and power > 0:
            pcol = S(pplain, RED)
        elif isinstance(power, int) and power < 0:
            pcol = S(pplain, GRAY)
        else:
            pcol = S(pplain, GRAY)
    plain = f"{nm:<10} {pplain:>2}"
    colored = f"{nm:<10} {pcol}"
    # adjust padding by visible length
    extra = len(colored) - len(plain)  # ansi chars
    return colored + " " * max(0, w - len(plain))

def _board_lines(jogo, energia, mao, planos, aposta, nivel, pontos, log=""):
    lines = []
    lines.append(f"THREE FRONTS   TURN {jogo.turno}/{jogo.ultimo}   STAKE {aposta}")
    lines.append(f"YOU [{pontos[0]}]   vs   CPU [{pontos[1]}]   ({nivel})")
    lines.append("=" * 44)
    lines.append(f"{'LEFT (L)':<14}{'MID (M)':<16}{'RIGHT (R)':<14}")
    loc_names = [(f.nome if f.revelada else "???") for f in jogo.frentes]
    lines.append(f" {trunc(loc_names[0],12):<13}{trunc(loc_names[1],14):<16}{trunc(loc_names[2],12):<14}")
    lines.append(" " + "-"*13 + "+ " + "-"*14 + "+ " + "-"*13)

    # CPU totals
    cpu_totals = []
    for i in range(3):
        t = jogo.total(i, 1)
        cpu_totals.append(f"CPU [{t:02d}]")
    lines.append(f" {cpu_totals[0]:<14}{cpu_totals[1]:<16}{cpu_totals[2]:<14}")

    # CPU cards (up to 4)
    cpu_rows = []
    for i, f in enumerate(jogo.frentes):
        slots = []
        for card in f.cartas[1][:4]:
            slots.append((card.nome, jogo.forca(card, i, 1)))
        while len(slots) < 4:
            slots.append(("--", None))
        cpu_rows.append(slots)
    for r in range(4):
        row = [slot_cell(*cpu_rows[i][r], 14) for i in range(3)]
        lines.append(" " + " ".join(row))

    lines.append(" " + "-"*12 + "+ " + "-"*13 + "+ " + "-"*13)

    # Player cards (include planned as *)
    you_rows = []
    for i, f in enumerate(jogo.frentes):
        slots = []
        for card in f.cartas[0][:4]:
            slots.append((card.nome, jogo.forca(card, i, 0)))
        for card, lane in planos:
            if lane == i and len(slots) < 4:
                slots.append((card.nome + "*", jogo.custo_efetivo(card, 0) and (card.base + card.bonus)))  # show base+bonus
        # fix planned power display
        # rebuild planned with correct shown power
        # (above line had a small bug) 
        while len(slots) < 4:
            slots.append(("--", None))
        you_rows.append(slots)
    # rebuild you_rows cleanly
    you_rows = []
    for i, f in enumerate(jogo.frentes):
        slots = []
        for card in f.cartas[0][:4]:
            slots.append((card.nome, jogo.forca(card, i, 0)))
        for card, lane in planos:
            if lane == i and len(slots) < 4:
                slots.append((card.nome + "*", card.base + card.bonus))
        while len(slots) < 4:
            slots.append(("--", None))
        you_rows.append(slots)
    for r in range(4):
        row = [slot_cell(*you_rows[i][r], 14) for i in range(3)]
        lines.append(" " + " ".join(row))

    # YOU totals
    you_totals = []
    for i in range(3):
        t = jogo.total(i, 0)
        if t < 0:
            you_totals.append(f"YOU [{t:03d}]")
        else:
            you_totals.append(f"YOU [{t:02d}]")
    lines.append(f" {you_totals[0]:<14}{you_totals[1]:<16}{you_totals[2]:<14}")
    lines.append("=" * 44)

    lines.append(f"Hand you/CPU: {len(jogo.lados[0].mao)}/{len(jogo.lados[1].mao)}    Deck you/CPU: {len(jogo.lados[0].deck)}/{len(jogo.lados[1].deck)}")

    for i, f in enumerate(jogo.frentes):
        label = ["LEFT", "MIDDLE", "RIGHT"][i]
        name = f.nome if f.revelada else "???"
        text = f.texto if f.revelada else "(reveals later)"
        prefix = f"{label:<6} {name}: "
        avail = 72 - len(prefix)
        wrapped = textwrap.wrap(text, width=max(20, avail)) or [""]
        lines.append(prefix + wrapped[0])
        for cont in wrapped[1:]:
            lines.append(" " * len(prefix) + cont)

    lines.append("")
    lines.append("ENERGY: " + S(str(energia), BLUE + BOLD) + f"   HAND ({S('cost', BLUE)}/{S('power', RED)})   * = planned")
    for n, card in enumerate(mao, 1):
        cost = jogo.custo_efetivo(card, 0)
        power = card.base + card.bonus
        nm = trunc(card.nome, 12)
        cstr = S(str(cost), BLUE)
        pstr = S(str(power), RED)
        prefix_plain = f" [{n}] {nm:<12} {cost}/{power}   "
        prefix_col = f" [{n}] {nm:<12} {cstr}/{pstr}   "
        eff = (card.texto or "").replace("\n", " ")
        avail = max(20, 72 - len(prefix_plain))
        wrapped = textwrap.wrap(eff, width=avail) or [""]
        lines.append(prefix_col + wrapped[0])
        for cont in wrapped[1:]:
            lines.append(" " * len(prefix_plain) + cont)

    if log:
        lines.append("")
        lines.append(S(f">> {log}", YELLOW))
    return lines

def _commands_lines():
    return [
        "COMMANDS",
        "====================",
        "Play  <n> L/M/R",
        "       e.g. 1 R",
        "",
        "E  end turn",
        "U  undo last play",
        "X  undo ALL plays",
        "M  move a card",
        "A  activate",
        "    a M 1",
        "",
        "G  discard / destroyed",
        "V  full card texts",
        "D  Snap (double)",
        "R  retreat",
        "",
        "Lanes: L M R",
        "Slots: 1-4",
        "  1-2 front",
        "  3-4 back",
    ]

def _render(jogo, energia, mao, planos, aposta, nivel, pontos, log=""):
    board = _board_lines(jogo, energia, mao, planos, aposta, nivel, pontos, log)
    side = _commands_lines()
    term = shutil.get_terminal_size((120, 40))
    side_w = 24
    board_w = max(50, term.columns - side_w - 3)
    rows = max(len(board), len(side))
    out = []
    for i in range(rows):
        left = board[i] if i < len(board) else ""
        right = side[i] if i < len(side) else ""
        out.append(pad_visible(left, board_w) + " | " + right)
    return "\n".join(out)

def desenhar(jogo: Any, energia: int, mao: list, planos: list, aposta: int, nivel: str, pontos: list[int], log: str = "") -> None:
    """Redraw the game screen."""
    limpar()
    print(_render(jogo, energia, mao, planos, aposta, nivel, pontos, log))

# ---- helpers used by main.py (keep compatible) ----
def detalhes(jogo: Any, mao: list) -> None:
    """Show the full text of locations, hand and board."""
    limpar()
    print("=== LOCATIONS ===")
    for i, f in enumerate(jogo.frentes, 1):
        nome = f.nome if f.revelada else "???"
        txt = f.texto if f.revelada else "???"
        print(f"{['LEFT','MIDDLE','RIGHT'][i-1]}: {nome}: {txt}")
    print("\n=== YOUR HAND ===")
    for c in mao:
        print(f"{c.nome} ({c.custo}/{c.base+c.bonus}): {c.texto}")
    print("\n=== IN PLAY ===")
    for i, f in enumerate(jogo.frentes):
        for p, dono in ((0, "you"), (1, "CPU")):
            for c in f.cartas[p]:
                print(f"{['LEFT','MIDDLE','RIGHT'][i]} {dono}: {c.nome} ({jogo.forca(c,i,p)}) {c.texto}")
    input("\nPress ENTER to go back")

def catalogo(cartas: dict) -> None:
    """Page through the card catalog."""
    nomes = list(cartas)
    for ini in range(0, len(nomes), 10):
        limpar()
        print(f"CARDS {ini + 1}-{min(ini + 10, len(nomes))} of {len(nomes)}\n")
        for n, nome in enumerate(nomes[ini:ini + 10], ini + 1):
            c = cartas[nome]
            print(f"{n:>3}. {nome} ({c['custo']}/{c['forca']})\n     {c['texto']}")
        if ini + 10 < len(nomes):
            if input("ENTER = more, Q = quit: ").strip().lower() == "q":
                break
        else:
            input("ENTER")

def locais(frentes: dict) -> None:
    """Page through the location list."""
    nomes = list(frentes)
    for ini in range(0, len(nomes), 12):
        limpar()
        print(f"LOCATIONS {ini + 1}-{min(ini + 12, len(nomes))} of {len(nomes)}\n")
        for nome in nomes[ini:ini + 12]:
            tipo, texto = frentes[nome]
            print(f"{nome}: {texto}")
        if ini + 12 < len(nomes):
            if input("ENTER = more, Q = quit: ").strip().lower() == "q":
                break
        else:
            input("ENTER")

def pilhas(jogo: Any) -> None:
    """Show the destroyed and banished piles."""
    limpar()
    for p, label in ((0, "YOU"), (1, "CPU")):
        lado = jogo.lados[p]
        print(f"=== {label} DESTROYED ({len(lado.mortas)}) ===")
        print(", ".join(c.nome for c in lado.mortas) or "(empty)")
        print(f"=== {label} BANISHED ({len(lado.banidas)}) ===")
        print(", ".join(c.nome for c in lado.banidas) or "(empty)")
        print()
    input("Press ENTER to go back")


def _topos(jogo):
    """Compat shim for tests: show lane totals and Howard next-draw reveal."""
    for i,f in enumerate(jogo.frentes):
        print(f"LANE {i} YOU={jogo.total(i,0)} CPU={jogo.total(i,1)}")
    # Howard the Duck: reveal top of your deck (next draw)
    for p in (0,1):
        has_howard = any(c.nome == "Howard the Duck" for ff in jogo.frentes for c in ff.cartas[p])
        if has_howard and jogo.lados[p].deck:
            topo = jogo.lados[p].deck[-1]
            print(f"NextDraw: {topo.nome}")
