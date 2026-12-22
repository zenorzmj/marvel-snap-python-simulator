"""THREE FRONTS - terminal (CMD). Run: python main.py"""
from __future__ import annotations
from typing import Optional
import copy, json, os, random, time
import cpu, tela
from cartas import BARALHOS, CATALOGO
from efeitos import Jogo

CUSTOM_DECKS_FILE = os.path.join(os.path.dirname(__file__) or ".", "custom_decks.json")

def load_custom_decks() -> None:
    """Merge valid decks from custom_decks.json into BARALHOS."""
    if not os.path.isfile(CUSTOM_DECKS_FILE):
        return
    try:
        with open(CUSTOM_DECKS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        for name, cards in data.items():
            if isinstance(cards, list) and len(cards) == 12:
                valid = [c for c in cards if c in CATALOGO]
                if len(valid) == 12:
                    BARALHOS[name] = valid
    except Exception:
        pass

def save_custom_deck(name: str, deck: list[str]) -> None:
    """Write a deck to custom_decks.json and register it."""
    data = {}
    if os.path.isfile(CUSTOM_DECKS_FILE):
        try:
            with open(CUSTOM_DECKS_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    data[name] = deck
    with open(CUSTOM_DECKS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    BARALHOS[name] = deck[:]

def list_custom_deck_names() -> list[str]:
    """Return names stored only in custom_decks.json (not built-in BARALHOS)."""
    if not os.path.isfile(CUSTOM_DECKS_FILE):
        return []
    try:
        with open(CUSTOM_DECKS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return [n for n, cards in data.items() if isinstance(cards, list)]
    except Exception:
        return []

def delete_custom_deck(name: str) -> bool:
    """Remove a custom deck from JSON and from BARALHOS if present."""
    data = {}
    if os.path.isfile(CUSTOM_DECKS_FILE):
        try:
            with open(CUSTOM_DECKS_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    if name not in data:
        return False
    del data[name]
    with open(CUSTOM_DECKS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if name in BARALHOS:
        del BARALHOS[name]
    return True

load_custom_decks()

def make_random_deck() -> list[str]:
    """Build a random 12-card deck."""
    cheap = [n for n, c in CATALOGO.items() if c["custo"] <= 2]
    mid = [n for n, c in CATALOGO.items() if 3 <= c["custo"] <= 4]
    expensive = [n for n, c in CATALOGO.items() if c["custo"] >= 5]
    return (random.sample(cheap, 5) + random.sample(mid, 4) + random.sample(expensive, 3))

def choose_cpu_deck(player_deck: list[str]) -> list[str]:
    """Pick a deck for the CPU, different from the player's if possible."""
    load_custom_decks()  # pick up changes to custom_decks.json
    options = [deck[:] for deck in BARALHOS.values() if deck != player_deck]
    if not options:
        options = [deck[:] for deck in BARALHOS.values()]
    return random.choice(options)

def escolher_nivel(default: int = 5) -> int:
    """Ask for the bot difficulty."""
    labels = {
        5: "Impossible  (1500) Advanced heuristics",
        6: "Grandmaster (2000) Minimax depth 2",
        7: "Learning    (2500) Adapts to your playstyle",
    }
    while True:
        tela.limpar()
        print("=== CHOOSE BOT DIFFICULTY ===\n")
        for k in (5, 6, 7):
            mark = " *" if k == default else ""
            print(f"{k}. {labels[k]}{mark}")
        print("\nENTER = default (Impossible). You can also run: python main.py --bot 5")
        r = input("> ").strip().lower()
        if r == "":
            return default
        if r in ("5", "6", "7"):
            return int(r)
        name_map = {"impossible": 5, "grandmaster": 6, "learning": 7}
        if r in name_map:
            return name_map[r]

def escolher_deck() -> Optional[list[str]]:
    """Ask for a deck. Return None to go back."""
    names = list(BARALHOS.keys())
    while True:
        tela.limpar()
        print("CHOOSE YOUR DECK\n")
        for i, name in enumerate(names, 1):
            print(f"{i:>2}. {name:<22}  [V = preview]")
        print("R. Random 12-card deck")
        print("Enter a deck number, V# to preview, R, or 0 to go back.")
        choice = input("> ").strip().lower()
        if choice == "0":
            return None
        if choice == "r":
            return make_random_deck()
        if choice.isdigit() and 1 <= int(choice) <= len(names):
            return BARALHOS[names[int(choice)-1]][:]
        if choice.startswith("v") and choice[1:].strip().isdigit():
            idx = int(choice[1:].strip()) - 1
            if 0 <= idx < len(names):
                ver_deck(names[idx])

def ver_deck(name: str) -> None:
    """Show the cards of a deck."""
    deck = BARALHOS[name]
    tela.limpar()
    print(f"DECK PREVIEW: {name.upper()}\n")
    print(f"{'CARD':<20} {'COST':>4} {'POWER':>5}  ABILITY")
    print("-" * 72)
    for n in deck:
        c = CATALOGO[n]
        print(f"{n:<20} {c['custo']:>4} {c['forca']:>5}  {c['texto']}")
    input("\nPress ENTER to go back")

def _print_deck_status(deck):
    print(f"\nCurrent deck: {len(deck)}/12 cards")
    if deck:
        for i, n in enumerate(deck, 1):
            c = CATALOGO[n]
            print(f"  {i:>2}. {n} ({c['custo']}/{c['forca']})")
    print()

def _listar_cartas_filtradas(nomes, deck):
    """List cards, marking with * those already in the deck."""
    print(f"{'#':>4} {'':1} {'CARD':<28} {'C':>3} {'P':>3}  TEXT")
    print("-" * 78)
    for i, n in enumerate(nomes, 1):
        c = CATALOGO[n]
        mark = "*" if n in deck else " "
        texto = (c.get("texto") or "")[:40]
        print(f"{i:>4} {mark} {n:<28} {c['custo']:>3} {c['forca']:>3}  {texto}")

def criar_deck() -> None:
    """Interactive custom deck builder."""
    deck = []
    log = ""
    while True:
        tela.limpar()
        print("=== CREATE CUSTOM DECK ===\n")
        print("S  Search by name (partial, case-insensitive)")
        print("A  Add by cost (0-9 or 5+)")
        print("V  View current deck")
        print("R  Remove the last card")
        print("X  Save (needs exactly 12 cards)")
        print("0  Back to menu")
        _print_deck_status(deck)
        if log:
            print(f"→ {log}\n")
            log = ""
        cmd = input("> ").strip().lower()

        if cmd == "0":
            if deck and input("Discard unfinished deck? (y/n) ").strip().lower() != "y":
                continue
            return

        if cmd == "v":
            tela.limpar()
            print("=== CURRENT DECK ===\n")
            if not deck:
                print("(empty)")
            else:
                print(f"{'#':>3} {'CARD':<28} {'C':>3} {'P':>3}  TEXT")
                print("-" * 72)
                for i, n in enumerate(deck, 1):
                    c = CATALOGO[n]
                    print(f"{i:>3} {n:<28} {c['custo']:>3} {c['forca']:>3}  {c.get('texto') or ''}")
            input("\nPress ENTER")
            continue

        if cmd == "r":
            if not deck:
                log = "Deck is empty. Nothing to remove."
            else:
                removida = deck.pop()
                log = f"Removed: {removida}"
            continue

        if cmd == "x":
            if len(deck) != 12:
                log = f"Needs 12 cards (has {len(deck)})."
                continue
            nome = input("Deck name: ").strip()
            if not nome:
                log = "Invalid name."
                continue
            if nome in BARALHOS and nome not in list_custom_deck_names():
                log = f"'{nome}' is a built-in deck. Choose another name."
                continue
            if nome in list_custom_deck_names():
                if input(f"Overwrite '{nome}'? (y/n) ").strip().lower() != "y":
                    log = "Save cancelled."
                    continue
            save_custom_deck(nome, deck[:])
            print(f"\nDeck '{nome}' saved with 12 cards.")
            input("Press ENTER")
            return

        if cmd == "s":
            termo = input("Search (partial name): ").strip().lower()
            if not termo:
                log = "Enter a search term."
                continue
            achados = [n for n in sorted(CATALOGO) if termo in n.lower()]
            if not achados:
                log = f"No card matches '{termo}'."
                continue
            tela.limpar()
            print(f"=== SEARCH: '{termo}' ({len(achados)} result(s)) ===")
            print("Cards already in the deck are marked with *\n")
            _listar_cartas_filtradas(achados, deck)
            print("\nNumber to add, or ENTER to go back.")
            escolha = input("> ").strip()
            if not escolha:
                continue
            if not escolha.isdigit() or not (1 <= int(escolha) <= len(achados)):
                log = "Invalid number."
                continue
            carta = achados[int(escolha) - 1]
            if carta in deck:
                log = f"'{carta}' is already in the deck."
            elif len(deck) >= 12:
                log = "Deck already has 12 cards. Remove one first (R)."
            else:
                deck.append(carta)
                log = f"Added: {carta} ({len(deck)}/12)"
            continue

        if cmd == "a":
            faixa = input("Cost (0-9, or 5+ / 6+ etc.): ").strip().lower()
            if not faixa:
                log = "Enter a cost."
                continue
            if faixa.endswith("+") and faixa[:-1].isdigit():
                min_c = int(faixa[:-1])
                achados = [n for n in sorted(CATALOGO) if CATALOGO[n]["custo"] >= min_c]
            elif faixa.isdigit():
                custo = int(faixa)
                achados = [n for n in sorted(CATALOGO) if CATALOGO[n]["custo"] == custo]
            else:
                log = "Use a number (e.g. 3) or a range (e.g. 5+)."
                continue
            if not achados:
                log = "No card at that cost."
                continue
            tela.limpar()
            print(f"=== COST {faixa} ({len(achados)} card(s)) ===")
            print("Cards already in the deck are marked with *\n")
            _listar_cartas_filtradas(achados, deck)
            print("\nNumber to add, or ENTER to go back.")
            escolha = input("> ").strip()
            if not escolha:
                continue
            if not escolha.isdigit() or not (1 <= int(escolha) <= len(achados)):
                log = "Invalid number."
                continue
            carta = achados[int(escolha) - 1]
            if carta in deck:
                log = f"'{carta}' is already in the deck."
            elif len(deck) >= 12:
                log = "Deck already has 12 cards. Remove one first (R)."
            else:
                deck.append(carta)
                log = f"Added: {carta} ({len(deck)}/12)"
            continue

        log = "Unknown command. Use S, A, V, R, X or 0."

def deletar_deck() -> None:
    """List and delete the decks saved in custom_decks.json."""
    while True:
        nomes = list_custom_deck_names()
        tela.limpar()
        print("=== DELETE CUSTOM DECK ===\n")
        if not nomes:
            print("No custom decks saved.")
            input("\nPress ENTER")
            return
        for i, nome in enumerate(nomes, 1):
            n_cartas = len(BARALHOS.get(nome, []))
            print(f"  {i}. {nome}  ({n_cartas} cards)")
        print("\nNumber to delete, or 0 to go back.")
        escolha = input("> ").strip()
        if escolha == "0" or escolha == "":
            return
        if not escolha.isdigit() or not (1 <= int(escolha) <= len(nomes)):
            continue
        nome = nomes[int(escolha) - 1]
        conf = input(f"Delete '{nome}'? (y/n) ").strip().lower()
        if conf == "y":
            if delete_custom_deck(nome):
                print(f"Deck '{nome}' deleted.")
            else:
                print("Delete failed.")
            input("Press ENTER")
        else:
            print("Cancelled.")
            input("Press ENTER")

def player_turn(jogo: Jogo, energia: int, aposta: int, nivel: int, pontos: list[int]) -> Optional[tuple[list, int, int]]:
    """Return (moves, remaining energy, stake), or None if the player retreats."""
    eu = jogo.lados[0]
    planos, log, dobrou = [], "", False
    while True:
        tela.limpar() # force a screen clear
        tela.desenhar(jogo, energia, eu.mao, planos, aposta, cpu.NIVEIS[nivel], pontos, log)
        print(mostrar_iniciativa(jogo))
        r = input("> ").strip()
        rl = r.lower()
        log = ""
        partes = rl.split()
        if rl == "e":
            return planos, energia, aposta
        if rl == "r":
            if input("Really retreat? (y/n) ").strip().lower() == "y":
                return None
        elif rl == "d":
            if dobrou or aposta >= 8:
                log = "You can't double right now."
            else:
                aposta, dobrou, log = aposta * 2, True, "Stake doubled!"
        elif rl == "g":
            tela.pilhas(jogo)
        elif rl == "v":
            tela.detalhes(jogo, eu.mao)
        elif rl == "u" and planos:
            c, _ = planos.pop()
            eu.mao.append(c)
            energia += jogo.custo_efetivo(c, 0)
        elif rl == "x" and planos:
            while planos:
                c, _ = planos.pop()
                eu.mao.append(c)
                energia += jogo.custo_efetivo(c, 0)
            log = "All plays undone."
        elif rl == "m":
            try:
                de, n, para = map(int, input("Lanes: 1=LEFT 2=MIDDLE 3=RIGHT\nfrom lane, slot, to lane: ").split())
                if not (1 <= de <= 3 and 1 <= para <= 3 and n >= 1):
                    raise ValueError
                c = jogo.frentes[de - 1].cartas[0][n - 1]
                if c.efeito not in ("movel", "m_forte") or c.moveu:
                    log = "That card can't move."
                elif sum(j == para - 1 for _, j in planos) + len(jogo.frentes[para - 1].cartas[0]) >= jogo.limite(para - 1):
                    log = "Lane is full."
                elif jogo.mover(c, de - 1, para - 1, 0):
                    c.moveu = True
            except (ValueError, IndexError):
                log = "Example: 1 1 2 (from lane 1 slot 1 to lane 2)"
        elif rl.startswith("a ") or (len(partes) == 3 and partes[0] == "a"):
            try:
                lane_s, slot_s = partes[1], partes[2]
                i = {"l":0,"m":1,"r":2}.get(lane_s, int(lane_s)-1 if lane_s.isdigit() else -1)
                n = int(slot_s) - 1
                c = jogo.frentes[i].cartas[0][n]
                if jogo.ativar(c, i, 0):
                    log = f"Activated {c.nome}."
                    tela.limpar() # clear after activation
                    tela.desenhar(jogo, energia, eu.mao, planos, aposta, cpu.NIVEIS[nivel], pontos, log)
                else:
                    log = "Can't activate that card (already used, Cosmo, or not Activate)."
            except (ValueError, IndexError):
                log = "Activate: a L/M/R slot   (e.g. a M 1)"
        elif len(partes) == 2 and partes[0].isdigit():
            n = int(partes[0]) - 1
            lane = partes[1].upper()
            i = {"L":0,"M":1,"R":2}.get(lane, int(lane)-1 if lane.isdigit() else -1)
            if not (0 <= n < len(eu.mao) and 0 <= i < 3):
                log = "Invalid number."
                continue
            c = eu.mao[n]
            ocupado = sum(j == i for _, j in planos)
            cost = jogo.custo_efetivo(c, 0)
            if cost > energia:
                log = "Not enough energy."
            elif (not jogo.pode_jogar(c, i, 0) or len(jogo.frentes[i].cartas[0]) + ocupado >= jogo.limite(i)):
                log = "Can't play in that lane."
            else:
                planos.append((eu.mao.pop(n), i))
                energia -= cost
        else:
            log = "Unknown command."

def energia_cpu_turno(energia_base: int, nivel: int) -> int:
    """Energy available to the CPU this turn."""
    return energia_base

def definir_iniciativa(jogo: Jogo) -> str:
    """Decides initiative per turn using coin flip on T1 and strict alternation afterwards."""
    if getattr(jogo, "iniciativa_inicial", None) is None:
        jogo.iniciativa_inicial = jogo.rng.randrange(2)
    if (jogo.turno - 1) % 2 == 0:
        primeiro = jogo.iniciativa_inicial
    else:
        primeiro = 1 - jogo.iniciativa_inicial
    jogo.iniciativa = primeiro
    jogo._ini_empate = False
    nome = "Player 1 (YOU)" if primeiro == 0 else "Player 2 (CPU)"
    return f"** {nome} has initiative **"

def mostrar_iniciativa(jogo: Jogo) -> str:
    """Colored initiative banner."""
    return tela.S(getattr(jogo, "_ini_texto", ""), tela.YELLOW + tela.BOLD)

def revelar_com_iniciativa(jogo: Jogo, planos: list, jogadas_cpu: list, skip_kang: bool = False) -> bool:
    """Reveal both sides' plays in initiative order."""
    return jogo.revelar_jogadas(planos, jogadas_cpu, skip_kang=skip_kang)

def play_match(deck: list[str], nivel: int, pontos: list[int]) -> None:
    """Play one full match against the CPU."""
    rival = choose_cpu_deck(deck)
    jogo = Jogo(deck, rival)
    aposta = 1
    while jogo.turno < jogo.ultimo:
        energia = jogo.novo_turno()
        energia[1] = energia_cpu_turno(energia[1], nivel)
        jogo.salvar_snapshot()
        snapshot_energia = list(energia)

        if cpu.vai_recuar(jogo, 1, nivel):
            tela.limpar()
            print("The CPU retreated!")
            pontos[0] += aposta
            pontos[1] -= aposta
            input("Press ENTER")
            return

        if nivel >= 5 and cpu.vai_snap(jogo, 1, nivel, aposta):
            aposta = min(8, aposta * 2)
            print(f"CPU SNAPPED! Stake is now {aposta}.")

        cpu.mover_cartas(jogo, 1, nivel)
        jogo._ini_texto = definir_iniciativa(jogo)

        if jogo.tem_agatha(0) or jogo.tem_ego():
            print(mostrar_iniciativa(jogo))
            time.sleep(1.2)
            auto = jogo.auto_plano(0, energia[0])
            for c, _ in auto:
                if c in jogo.lados[0].mao:
                    jogo.lados[0].mao.remove(c)
            planos = auto
            sobra = energia[0] - sum(jogo.custo_efetivo(c, 0) for c, _ in planos)
        else:
            escolha = player_turn(jogo, energia[0], aposta, nivel, pontos)
            if escolha is None:
                pontos[0] -= aposta
                pontos[1] += aposta
                return
            planos, sobra, aposta = escolha

        mao_cpu = list(jogo.lados[1].mao)
        if jogo.tem_agatha(1) or jogo.tem_ego():
            jogadas_cpu = jogo.auto_plano(1, energia[1])
            for c, _ in jogadas_cpu:
                if c in jogo.lados[1].mao:
                    jogo.lados[1].mao.remove(c)
        else:
            if nivel >= 4:
                plano = cpu.planejar_vendo(jogo, planos, energia[1], nivel=nivel)
            else:
                plano = cpu.planejar(jogo, 1, energia[1], nivel)
            jogadas_cpu = []
            used = set()
            for x, i in plano:
                if x < len(mao_cpu) and x not in used:
                    jogadas_cpu.append((mao_cpu[x], i)); used.add(x)
            for c, _ in jogadas_cpu:
                if c in jogo.lados[1].mao:
                    jogo.lados[1].mao.remove(c)

        sobra_cpu = energia[1] - sum(jogo.custo_efetivo(c, 1) for c, _ in jogadas_cpu)

        kang_hit = revelar_com_iniciativa(jogo, planos, jogadas_cpu, skip_kang=False)
        if kang_hit or jogo._kang_triggered is not None:
            kang_player = jogo._kang_triggered
            jogo._kang_triggered = None
            energia = list(snapshot_energia)
            energia[1] = energia_cpu_turno(energia[1], nivel)
            jogo._ini_texto = definir_iniciativa(jogo)
            if jogo.tem_agatha(0) or jogo.tem_ego():
                print(mostrar_iniciativa(jogo))
                time.sleep(1.2)
                planos = jogo.auto_plano(0, energia[0])
                for c, _ in planos:
                    if c in jogo.lados[0].mao:
                        jogo.lados[0].mao.remove(c)
                sobra = energia[0] - sum(jogo.custo_efetivo(c, 0) for c, _ in planos)
            else:
                escolha = player_turn(jogo, energia[0], aposta, nivel, pontos)
                if escolha is None:
                    pontos[0] -= aposta
                    pontos[1] += aposta
                    return
                planos, sobra, aposta = escolha
            mao_cpu = list(jogo.lados[1].mao)
            if jogo.tem_agatha(1) or jogo.tem_ego():
                jogadas_cpu = jogo.auto_plano(1, energia[1])
                for c, _ in jogadas_cpu:
                    if c in jogo.lados[1].mao:
                        jogo.lados[1].mao.remove(c)
            else:
                if nivel >= 4:
                    plano = cpu.planejar_vendo(jogo, planos, energia[1], nivel=nivel)
                else:
                    plano = cpu.planejar(jogo, 1, energia[1], nivel)
                jogadas_cpu = []
                used = set()
                for x, i in plano:
                    if x < len(mao_cpu) and x not in used:
                        jogadas_cpu.append((mao_cpu[x], i)); used.add(x)
                for c, _ in jogadas_cpu:
                    if c in jogo.lados[1].mao:
                        jogo.lados[1].mao.remove(c)
            sobra_cpu = energia[1] - sum(jogo.custo_efetivo(c, 1) for c, _ in jogadas_cpu)
            revelar_com_iniciativa(jogo, planos, jogadas_cpu, skip_kang=True)

        # Show the board right after the reveal (fixes the Fastball display bug)
        tela.limpar()
        tela.desenhar(jogo, 0, jogo.lados[0].mao, [], aposta, cpu.NIVEIS[nivel], pontos, "Reveal phase complete.")
        input("Press ENTER to end turn")

        jogo.fim_turno([sobra, sobra_cpu])

        if jogo.turno < jogo.ultimo:
            tela.limpar() # force a screen clear
            tela.desenhar(jogo, 0, jogo.lados[0].mao, [], aposta, cpu.NIVEIS[nivel], pontos, "Turn resolved.")
            input("Press ENTER for the next turn")

    venc, a, b = jogo.placar()
    tela.limpar()
    tela.desenhar(jogo, 0, jogo.lados[0].mao, [], aposta, cpu.NIVEIS[nivel], pontos)
    if venc is None:
        print(f"\nTIE ({a} x {b})")
    else:
        sinal = 1 if venc == 0 else -1
        pontos[0] += sinal * aposta
        pontos[1] -= sinal * aposta
        print(f"\n{'YOU WIN' if venc == 0 else 'THE CPU WINS'}! Lanes {a} x {b}")
    print("Score: YOU", pontos[0], "CPU", pontos[1])
    input("Press ENTER")

def simulacao_automatica() -> None:
    """Run CPU vs CPU matches and print win rates."""
    tela.limpar()
    print("=== AUTOMATIC SIMULATION ===")
    n = input("How many matches? (default 100): ").strip()
    n = int(n) if n.isdigit() and int(n) > 0 else 100
    names = list(BARALHOS.keys())
    for i, name in enumerate(names, 1):
        print(f"{i:>2}. {name}")
    a = input("Deck A (number/R): ").strip().lower()
    b = input("Deck B (number/R): ").strip().lower()
    def pick(x):
        if x.isdigit() and 1 <= int(x) <= len(names):
            name = names[int(x)-1]; return BARALHOS[name][:], name
        return make_random_deck(), "Random"
    deck_a, name_a = pick(a); deck_b, name_b = pick(b)
    wins_a = wins_b = ties = 0
    for k in range(n):
        j = Jogo(deck_a, deck_b, seed=random.randint(0, 10**9))
        while j.turno < j.ultimo:
            energia = j.novo_turno()
            cpu.mover_cartas(j, 0, 5)
            cpu.mover_cartas(j, 1, 5)
            p0 = cpu.planejar(j, 0, energia[0], 5)
            jog0 = [(j.lados[0].mao[x], i) for x, i in p0]
            p1 = cpu.planejar(j, 1, energia[1], 5)
            jog1 = [(j.lados[1].mao[x], i) for x, i in p1]
            for p, jogadas in ((0, jog0), (1, jog1)):
                for c, _ in jogadas:
                    if c in j.lados[p].mao:
                        j.lados[p].mao.remove(c)
            j.revelar_jogadas(jog0, jog1)
            j.fim_turno([0, 0])
        v, _, _ = j.placar()
        if v == 0:
            wins_a += 1
        elif v == 1:
            wins_b += 1
        else:
            ties += 1
    print(f"\n{name_a}: {wins_a} ({wins_a/n:.1%})")
    print(f"{name_b}: {wins_b} ({wins_b/n:.1%})")
    print(f"Ties: {ties} ({ties/n:.1%})")
    input("Press ENTER")

def _nivel_from_arg():
    import sys
    args = sys.argv[1:]
    name_map = {"impossible": 5, "grandmaster": 6, "learning": 7}
    for i, a in enumerate(args):
        if a == "--bot" and i + 1 < len(args):
            v = args[i + 1].strip().lower()
            if v.isdigit() and int(v) in (5, 6, 7):
                return int(v)
            return name_map.get(v)
        if a.startswith("--bot="):
            v = a.split("=", 1)[1].strip().lower()
            if v.isdigit() and int(v) in (5, 6, 7):
                return int(v)
            return name_map.get(v)
    return None

def main() -> None:
    """Main menu loop."""
    pontos = [0, 0]
    nivel_cli = _nivel_from_arg()
    while True:
        tela.limpar()
        print("=== MARVEL SNAP (CLI) ===\n")
        print("Text-only Snap rules. No graphics.\n")
        print("1. New game (choose deck)")
        print("2. Quick match (random deck)")
        print("3. Automatic simulation (X matches)")
        print("4. View card collection")
        print("5. View locations")
        print("6. Create custom deck")
        print("7. Delete custom deck")
        print("0. Exit")
        r = input("> ").strip()
        if r == "0":
            return
        elif r == "4":
            tela.catalogo(CATALOGO)
        elif r == "5":
            from frentes import FRENTES
            tela.locais(FRENTES)
        elif r == "6":
            criar_deck()
        elif r == "7":
            deletar_deck()
        elif r in ("1", "2"):
            deck = escolher_deck() if r == "1" else make_random_deck()
            if deck is None:
                continue
            nivel = nivel_cli if nivel_cli is not None else escolher_nivel(default=5)
            while True:
                play_match(deck, nivel, pontos)
                again = input("Play again? (1=yes / 2=menu): ").strip()
                if again != "1":
                    break
        elif r == "3":
            simulacao_automatica()

if __name__ == "__main__":
    main()