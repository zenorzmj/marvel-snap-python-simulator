"""Core mechanics: setup, turns, energy, costs, scoring and initiative.

The stake (Snap) is not engine state: it lives in main.py and cpu.py.
"""
from __future__ import annotations

import random
import re as _re
from typing import Any, Optional

from cartas import CATALOGO
from constantes import MAX_CARTAS_POR_LOCAL, MAX_CARTAS_MAO, WAVE_TETO_CUSTO
from efeitos_cartas import (
    Carta,
    CartasMixin,
    _NV_PREFIXOS,
    _nv_acao,
    _nv_corpo,
    _nv_cresce,
    _nv_custo_c,
    _nv_fim_turno_cartas,
    _nv_forca,
    _nv_log,
    _nv_novo,
    instalar_objetivos,
)
from efeitos_locais import (
    Frente,
    LocaisMixin,
    _nv_after_play,
    _nv_end_turn,
    _nv_estado,
    _nv_loc_reveal,
    instalar_extras,
)
from frentes import FRENTES
from pending import PendingMixin

MAXIMO = MAX_CARTAS_POR_LOCAL


class Lado:
    """Estado de um jogador: deck, mao, mortas, energia extra e flags de efeito."""

    def __init__(self, nomes: list, rng: random.Random) -> None:
        self.deck: list = [Carta(n) for n in nomes]
        rng.shuffle(self.deck)
        self.mao: list = []
        self.mortas: list = []
        self.banidas: list = []
        self.extra: int = 0
        self.forja: int = 0
        self.max_bonus: int = 0
        self.arishem: bool = False
        self._black_swan_ate: int = -1
        self._jogo: Any = None
        self._p: Optional[int] = None

    def add_to_hand(self, c: Carta) -> bool:
        """Adiciona carta a mao se houver espaco (< MAX_CARTAS_MAO).

        Returns:
            True se a carta foi adicionada; False se a mao estava cheia.
        """
        if len(self.mao) < MAX_CARTAS_MAO:
            self.mao.append(c)
            return True
        return False

    def comprar(self, n: int = 1, rival_deck: Optional[list] = None) -> None:
        """Compra ate n cartas do deck (ou deck rival em Weirdworld), respeitando limite de mao."""
        for _ in range(n):
            if len(self.mao) >= MAX_CARTAS_MAO:
                break
            weird = (self._jogo is not None and any(
                self._jogo.tipo(j) == "weirdwld" for j in range(3)))
            fonte = self.deck
            if weird and self._jogo is not None and self._p is not None:
                fonte = self._jogo.lados[1 - self._p].deck
            if fonte and len(self.mao) < MAX_CARTAS_MAO:
                idx = len(fonte) - 1
                turno = self._jogo.turno if self._jogo is not None else None
                if turno is not None and fonte is self.deck:
                    domino = next((k for k, x in enumerate(fonte)
                                   if x.efeito == "c_domino"), None)
                    if domino is not None:
                        if turno == 2:
                            idx = domino
                        elif turno < 2 and fonte[idx].efeito == "c_domino":
                            outros = [k for k, x in enumerate(fonte)
                                      if x.efeito != "c_domino"]
                            if not outros:
                                continue
                            idx = outros[-1]
                c = fonte.pop(idx)
                bonus_forja = self.forja
                self.forja = 0
                # Copycat: when drawn, copy text from bottom of opponent deck
                if c.efeito == "r_copycat" and rival_deck:
                    fundo = rival_deck[0] if rival_deck else None
                    if fundo:
                        c.efeito, c.texto = fundo.efeito, fundo.texto
                self.mao.append(c)
                if bonus_forja:
                    if self._jogo is not None:
                        self._jogo._empoderar(c, bonus_forja, self._p)
                    else:
                        c.bonus += bonus_forja


class Jogo(PendingMixin, CartasMixin, LocaisMixin):
    """One match: turn flow, energy, costs, scoring and initiative."""

    def __init__(self, deck0, deck1, seed=None):
        self.rng = random.Random(seed)
        self.lados = [Lado(deck0, self.rng), Lado(deck1, self.rng)]
        for _p, _lado in enumerate(self.lados):
            _lado._jogo, _lado._p = self, _p
        self.frentes = [Frente(n) for n in self.rng.sample(list(FRENTES), 3)]
        self.turno = 0
        self.destruidas = 0
        self.poder_destruido = 0
        self._energia_turno = None
        self._gasto_turno = [0, 0]
        self._revelou_turno = False
        self.log_turnos = []
        self.iniciativa = None
        self.iniciativa_inicial = None
        self.ultima_jogada = [None, None]  # last card played by each side (for Mystique/Absorbing Man)
        self._jogou_turno_anterior = [False, False]
        self._jogou_este_turno = [False, False]
        self._moved_last_turn = False
        self._moved_any = False
        self._energia_sobrante = [0, 0]   # unspent energy last turn (She-Hulk)
        self._gastou_toda_energia = [True, True]  # every previous turn spent all energy (Wiccan)
        self._descartou = [False, False] # discarded at least once this game (Stature)
        self.black_knight_usado = False
        self._kang_triggered = None      # player index who played Kang this resolve, or None
        self._agatha_control = [False, False]  # Agatha controls this side
        for lado in self.lados:
            for k, x in enumerate(lado.deck):
                if x.efeito == "c_quicksilver":
                    lado.deck.append(lado.deck.pop(k))
                    break
        for i, lado in enumerate(self.lados):
            lado.comprar(3, rival_deck=self.lados[1-i].deck)
        # Position model: list indices map to 2Ã—2 grid
        # 0 = front-left, 1 = front-right, 2 = back-left, 3 = back-right
        # Cards are still stored as ordered lists; play order fills left-to-right then front-to-back.
        self._activated = set()  # (location_idx, player, card_id) already activated this turn
        self._reveal_stack = set()  # id(card) currently in revelar call stack (anti-recursion)
        self._reveal_depth = 0
        self._shuri = [None, None]   # Shuri: lane where the next card played gets doubled
        self._wave_ate = -1          # Wave: costs capped at 4 while turno <= this
        self._energia_local_usada = set()  # one-shot location energy bonuses already applied (pegasus/tinkerer)
        # ---- Event history (for Taskmaster, dynamic costs, delayed conditions, etc.) ----
        # Each entry: dict with keys kind, turn, player, name, cost, power, lane, created, card_id
        self.historico = []
        self._played_this_game = [[], []]   # list of (name, power_at_play, turn, lane) per player
        self._destroyed_this_game = [[], []]  # list of names destroyed (owner)
        self._discarded_this_game = [[], []]  # list of names discarded (owner)
        self._discard_pile = [[], []]         # actual discarded card objects (for Hela)
        self._nico_spell = [0, 0]             # Nico Minoru spell index per player
        self._moved_this_game = [[], []]     # list of (name, turn, from, to)
        self._created_this_game = [[], []]   # list of created card names
        # ---- Pending triggers: list of dicts ----
        # {when: 'eot'|'next_turn'|'end_game', turn: int, player: int|None,
        #  kind: str, card: Carta|None, lane: int|None, data: dict}
        self._pending = []
        # Game Start effects (deck still has un-drawn cards + hand)
        self._aplicar_game_start()

    def _aplicar_game_start(self):
        """Resolve Game Start abilities present in each side's starting deck+hand."""
        nomes_cat = list(CATALOGO)
        STONES = [
            ("Space Stone", "r_stone_space", "On Reveal: Move to another location."),
            ("Time Stone", "r_stone_time", "On Reveal: Get +1 Energy next turn."),
            ("Power Stone", "r_stone_power", "Ongoing: +2 Power."),
            ("Reality Stone", "r_stone_reality", "On Reveal: Replace this location with a random new one."),
            ("Soul Stone", "r_stone_soul", "On Reveal: Draw a card."),
            ("Mind Stone", "r_stone_mind", "On Reveal: Replace the text of a random card in your hand with this."),
        ]
        for p, lado in enumerate(self.lados):
            pool = list(lado.deck) + list(lado.mao)
            for c in pool:
                if c.efeito == "g_arishem":
                    lado.arishem = True
                    extras = [Carta(n) for n in self.rng.sample(nomes_cat, min(12, len(nomes_cat)))]
                    lado.deck.extend(extras)
                    self.rng.shuffle(lado.deck)
                    self.log_turnos.append(f"Game Start: {'YOU' if p == 0 else 'BOT'} Arishem +12 cards")
                if c.nome == "Thanos" or c.efeito == "r_thanos":
                    for sname, seff, stext in STONES:
                        stone = Carta(sname, dict(nome=sname, custo=1, forca=1, efeito=seff, texto=stext, criada=True))
                        stone.criada = True
                        lado.deck.append(stone)
                    self.rng.shuffle(lado.deck)
                    self.log_turnos.append(f"Game Start: {'YOU' if p == 0 else 'BOT'} Thanos +6 Stones")
                if c.nome == "Agamotto":
                    for _ in range(4):
                        lado.deck.append(Carta("Ancient Arcana", dict(
                            nome="Ancient Arcana", custo=1, forca=1, efeito="",
                            texto="Token.", criada=True)))
                    self.rng.shuffle(lado.deck)
                    self.log_turnos.append(f"Game Start: {'YOU' if p == 0 else 'BOT'} Agamotto +4 Ancient Arcana")

    # ---------- event history + pending triggers ----------
    def _registrar(self, kind, player, card=None, lane=None, power=None, extra=None):
        """Append a structured event to the game history."""
        nome = getattr(card, "nome", None) if card is not None else None
        custo = getattr(card, "custo", None) if card is not None else None
        criada = bool(getattr(card, "criada", False)) if card is not None else False
        if power is None and card is not None:
            power = getattr(card, "base", 0) + getattr(card, "bonus", 0)
        ev = {
            "kind": kind,
            "turn": self.turno,
            "player": player,
            "name": nome,
            "cost": custo,
            "power": power,
            "lane": lane,
            "created": criada,
            "card_id": id(card) if card is not None else None,
        }
        if extra:
            ev.update(extra)
        self.historico.append(ev)
        if kind == "play" and player is not None:
            self._played_this_game[player].append((nome, power, self.turno, lane))
        elif kind == "destroy" and player is not None:
            self._destroyed_this_game[player].append(nome)
        elif kind == "discard" and player is not None:
            self._discarded_this_game[player].append(nome)
        elif kind == "move" and player is not None:
            self._moved_this_game[player].append((nome, self.turno, (extra or {}).get("from"), lane))
        elif kind == "create" and player is not None:
            self._created_this_game[player].append(nome)

    # ---------- consultas ----------
    @property
    def ultimo(self) -> int:
        """Last turn of the match, based on the revealed, non-destroyed locations."""
        # TVA: game ends after turn 4 (official Snap)
        if any(f.revelada and f.tipo != "destruida" and f.nome == "TVA" for f in self.frentes):
            return 4
        # Locations that explicitly add a 7th turn
        if any(f.revelada and f.tipo != "destruida" and f.tipo == "turno7" for f in self.frentes):
            return 7
        # Unrevealed pool may still contain a turn7 location — only count revealed ones
        # so the match length is not locked before locations flip.
        return 6

    def pode_jogar(self, carta: Carta, i: int, p: int) -> bool:
        """True if the rules allow `p` to play `carta` at `i` (energy not included)."""
        t = self.tipo(i)
        if t == "torre" and self.turno == 6:
            return False
        if t == "fosso" and carta.custo >= 5:
            return False
        if t == "no_456" and carta.custo >= 4:
            return False  # Big House: no 4/5/6-cost
        if t == "no_123" and carta.custo <= 3:
            return False  # Crimson Cosmos: no 1/2/3-cost
        if t == "no_1" and carta.custo == 1:
            return False  # Hellfire Club: no 1-cost
        if t == "only_6" and carta.custo != 6:
            return False  # Plunder Castle: only 6-cost
        if t == "bloqueado":
            return False
        if t == "sandbar" and carta.efeito:
            return False  # The Sandbar: cards with abilities cannot be played here
        if t == "morag" and not getattr(self, "_jogou_este_turno", [False, False])[p]:
            return False  # Morag: cannot play your first card here each turn
        if t == "so_um" and len(self.frentes[i].cartas[p]) >= 1:
            return False
        # Turn-restricted locations
        if t == "so_turno1" and self.turno != 1:
            return False  # Guardians' Lounge: only turn 1
        if t == "so_turno5" and self.turno != 5:
            return False  # Milano: only turn 5
        if t == "ate_turno4" and self.turno > 4:
            return False  # Kyln: no plays after turn 4
        if t == "sem_t345" and self.turno in (3, 4, 5):
            return False  # Miniature Lab: blocked on turns 3, 4 and 5
        if t == "ate_turno":
            lim = getattr(self.frentes[i], "bloq_ate", 4)
            if self.turno > lim:
                return False
        # Flooding: the reveal turn is the last turn cards can be played here
        if t == "last_turn":
            last = getattr(self.frentes[i], "bloq_ate", None)
            if last is None:
                # Not yet stamped â€” treat current turn as last if already revealed
                if self.frentes[i].revelada:
                    self.frentes[i].bloq_ate = self.turno
                    last = self.turno
                else:
                    last = 99
            if self.turno > last:
                return False
        # Avengers Compound / Pet Mansion: on turn 5 ALL plays must go here
        if self.turno == 5:
            force_lanes = [j for j in range(3) if self.tipo(j) == "force_t5"]
            if force_lanes and i not in force_lanes:
                return False
        # Card-specific play restrictions (Snap)
        e = carta.efeito
        if e == "c_giganto" and i != 0:
            return False
        if e == "c_ebony" and self.turno > 3:
            return False
        if e == "c_crossbones" and self.total(i, p) <= self.total(i, 1 - p):
            return False
        if e == "c_cull" and not any(x.custo == 1 for x in self.frentes[i].cartas[p]):
            return False
        if e == "c_infinaut" and getattr(self, "_jogou_turno_anterior", [False, False])[p]:
            return False  # The Infinaut: cannot play if you played a card last turn
        # Goose: no 4,5,6-cost cards can be played here (while Goose is present)
        if any(x.efeito == "c_goose" and not x.silenciado for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1]):
            if carta.custo >= 4:
                return False
        # Electro Ongoing: You can only play 1 card a turn
        if getattr(self, "_jogou_este_turno", [False, False])[p]:
            if any(x.efeito == "r_electro" and not x.silenciado
                   and not self.tem(j, 1 - p, "c_cala")
                   for j in range(3) for x in self.frentes[j].cartas[p]):
                return False
        # Professor X / lock: location locked â€” no new cards
        if any(x.efeito == "c_lock" and not x.silenciado for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1]):
            return False
        return self.cabe(i, p)

    def custo_efetivo(self, c: Carta, p: int) -> int:
        """Custo efetivo para jogar a carta da mao (dinamico, Wave, Sera/Ravonna/Elysium)."""
        custo = self._custo_dinamico(c, p)
        if self.turno <= self._wave_ate:
            custo = min(custo, WAVE_TETO_CUSTO)
        reducao = 0
        # Sera: cards in your hand cost 1 less. Ravonna: your cards with 1 or less Power cost 1 less.
        reducao += sum(self.ativo(j, p, "c_sera") for j in range(3))
        if c.base + c.bonus <= 1:
            reducao += sum(self.ativo(j, p, "c_ravonna") for j in range(3))
        if reducao and custo >= 1:
            custo = max(1, custo - reducao)        # "(minimum 1)"; a 0-cost card stays 0
        if getattr(self.lados[p], "_black_swan_ate", -1) >= self.turno and custo == 1:
            custo = 0
        n_elysium = sum(1 for j in range(3) if self.tipo(j) == "elysium")
        if n_elysium:
            custo = max(0, custo - n_elysium)
        for j in range(3):
            tj = self.tipo(j)
            if tj == "madripoor" and self.total(j, p) < self.total(j, 1 - p):
                custo = max(0, custo - 1)
            elif tj == "dreamdim" and self.turno == 5:
                custo = min(6, custo + 1)
        return custo

    def _custo_dinamico(self, c, p):
        """Dynamic cost for Death / She-Hulk / Skaar / Stature / etc."""
        base = c.custo
        e = c.efeito
        if e == "c_death":
            return max(0, base - self.destruidas)
        if e == "c_shehulk":
            return max(0, base - self._energia_sobrante[p])
        if e == "c_skaar":
            # Costs 2 less for each ally with 10+ Power
            n = 0
            for f in self.frentes:
                for x in f.cartas[p]:
                    if (x.base + x.bonus) >= 10:
                        n += 1
            return max(0, base - 2 * n)
        if e == "c_stature":
            # Costs 1 if opponent discarded this game
            if self._descartou[1 - p]:
                return 1
            return base
        if e == "c_miles":
            # official: if a card moved last turn, this costs 1.
            if getattr(self, "_moved_last_turn", False):
                return 1
            return base
        if e == "c_mockingbird":
            # Costs 1 less for each created card you have in play
            return max(0, base - self.contagem_criadas(p))
        if e == "c_sasquatch":
            # Costs 1 less for each card you played last turn
            n = sum(1 for ev in self.historico
                    if ev.get("kind") == "play" and ev.get("player") == p
                    and ev.get("turn") == self.turno - 1)
            return max(0, base - n)
        return base

    def total(self, i: int, p: int) -> int:
        """Lane total. Living Tribunal (Ongoing) splits the owner's total Power evenly among all locations."""
        base = self._total_bruto(i, p)
        sede = next((j for j in range(3) if self.ativo(j, p, "c_tribunal") > 0), None)
        if sede is None:
            return base
        vivas = [j for j in range(3) if self.frentes[j].tipo != "destruida"]
        if i not in vivas:
            return base
        soma = sum(self._total_bruto(j, p) for j in vivas)
        parte, resto = divmod(soma, len(vivas))
        # the remainder stays on the Tribunal's own lane (or the first living lane if it was destroyed)
        dono = sede if sede in vivas else vivas[0]
        return parte + (resto if i == dono else 0)

    def _total_bruto(self, i, p):
        f = self.frentes[i]
        v = sum(self.forca(c, i, p) for c in f.cartas[p])
        # Iron Man (c_dobra_frente): double total Power here (each copy stacks)
        n_im = self.ativo(i, p, "c_dobra_frente")
        for _ in range(n_im):
            v = max(v, 0) * 2
        t_i = self.tipo(i)
        # Klaw: Ongoing +6 Power to the location to the right
        if i > 0 and not self.tem(i - 1, 1 - p, "c_cala"):
            v += 6 * sum((2 if self.tipo(i - 1) == "onslaught_cit" else 1)
                         for x in self.frentes[i - 1].cartas[p]
                         if x.nome == "Klaw" and x.efeito == "c_vizinha" and not x.silenciado)
        # Starbrand: Ongoing opponent has +3 Power at each other location
        for j in range(3):
            if j != i and not self.tem(j, p, "c_cala"):
                v += 3 * sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                             for x in self.frentes[j].cartas[1 - p]
                             if x.efeito == "c_starbrand" and not x.silenciado)
        if t_i == "planicie" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 3
        elif t_i == "mojoworld" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 100
        elif t_i == "throneroom" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 3
        # Omega Red: Ongoing if winning here, +3 Power to other locations
        for j in range(3):
            if j != i and not self.tem(j, 1 - p, "c_cala"):
                n_or = sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                           for x in self.frentes[j].cartas[p]
                           if x.nome == "Omega Red" and x.efeito == "c_vizinha" and not x.silenciado)
                if n_or and self._total_bruto_sem_baxter(j, p) > self._total_bruto_sem_baxter(j, 1 - p):
                    v += 3 * n_or
        # Nexus: your Power here is also granted to the other locations.
        for j in range(3):
            if j != i and self.tipo(j) == "nexus":
                v += self._total_bruto_sem_baxter(j, p)
        # Baxter Building: whoever is winning this location gets +3 Power at the others
        for j in range(3):
            if j != i and self.tipo(j) == "baxter":
                if self._total_bruto_sem_baxter(j, p) > self._total_bruto_sem_baxter(j, 1 - p):
                    v += 3
        # Crown City: whoever is winning here gives +4 Power to adjacent locations
        for j in range(3):
            if j != i and self.tipo(j) == "crowncity":
                if abs(j - i) == 1:
                    if self._total_bruto_sem_baxter(j, p) > self._total_bruto_sem_baxter(j, 1 - p):
                        v += 4
        return v

    def _total_bruto_sem_baxter(self, i, p):
        """Lane total without Baxter/CrownCity/Nexus recursion."""
        f = self.frentes[i]
        v = sum(self.forca(c, i, p) for c in f.cartas[p])
        n_im = self.ativo(i, p, "c_dobra_frente")
        for _ in range(n_im):
            v = max(v, 0) * 2
        t_i = self.tipo(i)
        # Klaw: Ongoing +6 Power to the location to the right
        if i > 0 and not self.tem(i - 1, 1 - p, "c_cala"):
            v += 6 * sum((2 if self.tipo(i - 1) == "onslaught_cit" else 1)
                         for x in self.frentes[i - 1].cartas[p]
                         if x.nome == "Klaw" and x.efeito == "c_vizinha" and not x.silenciado)
        # Starbrand: Ongoing opponent has +3 Power at each other location
        for j in range(3):
            if j != i and not self.tem(j, p, "c_cala"):
                v += 3 * sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                             for x in self.frentes[j].cartas[1 - p]
                             if x.efeito == "c_starbrand" and not x.silenciado)
        if t_i == "planicie" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 3
        elif t_i == "mojoworld" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 100
        elif t_i == "throneroom" and len(f.cartas[p]) > len(f.cartas[1 - p]):
            v += 3
        return v

    def placar(self, resolver_fim: bool = True) -> tuple[Optional[int], int, int]:
        """(vencedor, frentes0, frentes1). vencedor: 0, 1 ou None."""
        if resolver_fim and not getattr(self, '_escondidas_reveladas', False):
            self._escondidas_reveladas = True
            # Auto end-game: M'Baku still in deck jumps to a random location
            for p in (0, 1):
                for x in list(self.lados[p].deck):
                    if x.nome == "M'Baku" or x.efeito == "r_mbaku":
                        self.agendar("end_game", "mbaku_jump", player=p, card=x)
            # Captain Marvel: at the end of the game, try to move to a winning lane
            for p in (0, 1):
                for j in range(3):
                    for x in list(self.frentes[j].cartas[p]):
                        if x.nome == "Captain Marvel" and not getattr(x, "silenciado", False):
                            self.agendar("end_game", "captain_marvel_end", player=p,
                                         card=x, lane=j)
            # Dracula: at the end of the game, discard a card from hand to gain its Power
            for p in (0, 1):
                for j in range(3):
                    for x in list(self.frentes[j].cartas[p]):
                        if x.nome == "Dracula" and not getattr(x, "silenciado", False):
                            self.agendar("end_game", "dracula_end", player=p, card=x, lane=j)
            # End-of-game triggers (M'Baku, Martyr, Dracula, etc.) then hidden reveals
            self._processar_pending("end_game")
            self.revelar_escondidas()
        v, soma = [0, 0], [0, 0]
        for i in range(3):
            if self.frentes[i].tipo == "destruida":
                continue
            a, b = self.total(i, 0), self.total(i, 1)
            if a != b:
                # Bar With No Name: least Power wins this location
                if self.tipo(i) == "barnoname":
                    v[0 if a < b else 1] += 1
                else:
                    v[0 if a > b else 1] += 1
            peso = -1 if self.tipo(i) == "barnoname" else (2 if self.tipo(i) == "altar" else 1)
            soma[0] += a * peso
            soma[1] += b * peso
        chave0, chave1 = (v[0], soma[0]), (v[1], soma[1])
        venc = None if chave0 == chave1 else (0 if chave0 > chave1 else 1)
        return venc, v[0], v[1]

    def auto_plano(self, p: int, energia: int) -> list[tuple[Carta, int]]:
        """Agatha/Ego auto-play: spend energy on highest effective-cost valid cards."""
        plano = []  # list of (card, lane)
        mao = list(self.lados[p].mao)
        gasto = 0
        # Prefer highest cost that still fits
        ordem = sorted(range(len(mao)), key=lambda i: self.custo_efetivo(mao[i], p), reverse=True)
        usados = set()
        for idx in ordem:
            if idx in usados:
                continue
            c = mao[idx]
            cost = self.custo_efetivo(c, p)
            if cost > energia - gasto:
                continue
            # pick best lane: highest current deficit or empty
            best_i, best_s = None, -999
            for i in range(3):
                if not self.pode_jogar(c, i, p):
                    continue
                ocup = sum(1 for _, j in plano if j == i)
                if len(self.frentes[i].cartas[p]) + ocup >= self.limite(i):
                    continue
                score = self.total(i, 1-p) - self.total(i, p)  # contest losing lanes
                if c.efeito == "r_prodigy" and len(self.frentes[i].cartas[p]) >= 1:
                    score += 5
                if score > best_s:
                    best_s, best_i = score, i
            if best_i is not None:
                plano.append((c, best_i))
                usados.add(idx)
                gasto += cost
        return plano

    def novo_turno(self) -> list[int]:
        """Advance the turn and return the energy of each side."""
        self._jogou_turno_anterior = list(self._jogou_este_turno)
        self._jogou_este_turno = [False, False]
        self._moved_last_turn = getattr(self, "_moved_any", False)
        self._moved_any = False
        self._activated = set()  # reset Activate uses each turn
        self.turno += 1
        self.log_turnos.append(f"--- TURN {self.turno} start: draw/energy ---")
        # Resolve start-of-turn pending triggers
        self._processar_pending("next_turn")
        # Merlin: Start of Turn: Add an Incantation to your hand.
        for f in self.frentes:
            for p in (0, 1):
                for x in f.cartas[p]:
                    if x.nome == "Merlin" and not getattr(x, "silenciado", False):
                        self.add_to_hand(Carta("Incantation", dict(
                            nome="Incantation", custo=1, forca=1, efeito="",
                            texto="Token.", criada=True)), p)
        # H.E.R.B.I.E.: swap to a new Activate ability each turn until one is used.
        for f in self.frentes:
            for p in (0, 1):
                for x in f.cartas[p]:
                    if (x.efeito == "r_herbie" and not getattr(x, "silenciado", False)
                            and not getattr(x, "_herbie_usado", False)):
                        x._herbie_prog = (getattr(x, "_herbie_prog", 0) + 1) % 4
        # Starlight: After turn 4, swap the position of each location
        if self.turno == 5:
            has_star = any(f.nome == "Starlight" or getattr(f, "tipo", "") == "starlight" for f in self.frentes)
            # Also match texto-driven entries named Starlight with tipo nada
            has_star = has_star or any(f.nome == "Starlight" for f in self.frentes)
            if has_star:
                # Rotate locations: L<-M<-R<-L (one common interpretation of "swap positions")
                self.frentes[0], self.frentes[1], self.frentes[2] = self.frentes[2], self.frentes[0], self.frentes[1]
                self.log_turnos.append("T5: Starlight rotated locations")
        if self.turno <= 3 and not self.frentes[self.turno - 1].revelada:
            self.revelar_frente(self.turno - 1)
        energia = []
        for p, lado in enumerate(self.lados):
            lado.comprar()
            # Arishem: +1 Max Energy starting on turn 3
            if lado.arishem and self.turno >= 3:
                lado.max_bonus = max(lado.max_bonus, 1)
            e = self.turno + lado.extra + lado.max_bonus
            lado.extra = 0
            for i in range(3):
                t = self.tipo(i)
                # Reactor: winning side gets +1 energy
                if t == "usina" and self.total(i, p) > self.total(i, 1 - p):
                    e += 1
                # Project Pegasus: +5 Energy only on the turn it is revealed
                elif t == "pegasus" and i not in self._energia_local_usada:
                    e += 5
                # Tinkerer's Workshop: +1 Energy only on the turn it is revealed
                elif t == "tinkerer" and i not in self._energia_local_usada:
                    e += 1
                # Superflow: if you have no cards here, +1 Energy each turn
                elif t == "superflow" and len(self.frentes[i].cartas[p]) == 0:
                    e += 1
            energia.append(e)
        # Mark one-shot energy locations as consumed after both sides received the bonus
        for i in range(3):
            t = self.tipo(i)
            if t in ("pegasus", "tinkerer"):
                self._energia_local_usada.add(i)
        self._energia_turno = list(energia)
        self._gasto_turno = [0, 0]
        self._revelou_turno = False
        self._local_inicio_turno()

        return energia

    def salvar_snapshot(self) -> Jogo:
        """Store a deep copy of the current game state for Kang rewind."""
        import copy
        self._pre_reveal_snapshot = copy.deepcopy(self)
        # avoid recursive snapshot of the snapshot
        self._pre_reveal_snapshot._pre_reveal_snapshot = None
        return self._pre_reveal_snapshot

    def restaurar_snapshot_kang(self, kang_player: Optional[int]) -> bool:
        """Restore board/hand/energy from snapshot and banish Kang.
        Returns True if restoration succeeded."""
        import copy
        snap = getattr(self, "_pre_reveal_snapshot", None)
        if snap is None:
            return False
        restored = copy.deepcopy(snap)
        restored._pre_reveal_snapshot = None
        restored._kang_triggered = None
        if kang_player is not None:
            for c in list(restored.lados[kang_player].mao):
                if getattr(c, "efeito", None) == "r_kang":
                    restored.lados[kang_player].mao.remove(c)
                    restored.lados[kang_player].banidas.append(c)
                    break
        # transfer restored state into self in-place so callers keep the same object
        self.__dict__.clear()
        self.__dict__.update(restored.__dict__)
        self._pre_reveal_snapshot = None
        self._kang_triggered = None
        return True

    def revelar_jogadas(self, planos0: list, planos1: list, skip_kang: bool = False) -> bool:
        """Reveal plays in official Snap order: locations L->M->R,
        and within each location priority player first, then opponent.
        Cards inside a location keep the order they were planned/played.

        Initiative: coin flip on turn 1 (stored as iniciativa_inicial),
        then strict alternation every subsequent turn. Score never decides
        who reveals first.

        If Kang is revealed and a pre-reveal snapshot exists (via
        salvar_snapshot), this method automatically restores the snapshot
        and banishes Kang. Returns True if Kang interrupted the reveal.
        The caller must then re-plan plays and call revelar_jogadas again
        with skip_kang=True.
        """
        # Official Snap initiative: T1 coin flip, then alternate
        if getattr(self, "iniciativa_inicial", None) is None:
            self.iniciativa_inicial = self.rng.randrange(2)
        if (self.turno - 1) % 2 == 0:
            primeiro = self.iniciativa_inicial
        else:
            primeiro = 1 - self.iniciativa_inicial
        self.iniciativa = primeiro
        self._gasto_turno = [0, 0]
        self._revelou_turno = True
        self._kang_triggered = None
        for p in (primeiro, 1 - primeiro):
            jogadas = planos0 if p == 0 else planos1
            for c, loc in jogadas:
                if skip_kang and getattr(c, "efeito", None) == "r_kang":
                    continue
                custo_c = self.custo_efetivo(c, p)
                if self.jogar(c, loc, p) is not False:
                    self._gasto_turno[p] += custo_c
                if self._kang_triggered is not None:
                    kang_player = self._kang_triggered
                    # Auto-restore if snapshot was prepared by the caller
                    if getattr(self, "_pre_reveal_snapshot", None) is not None:
                        self.restaurar_snapshot_kang(kang_player)
                        self._kang_triggered = kang_player  # signal who triggered
                    return True
        return False

    def fim_turno(self, sobra: list[int]) -> None:
        """Resolve all End of Turn effects. `sobra` is each side's unspent energy."""
        if self._revelou_turno and self._energia_turno is not None:
            sobra = [max(0, self._energia_turno[p] - self._gasto_turno[p]) for p in (0, 1)]
        self._revelou_turno = False
        self.log_turnos.append(f"T{self.turno}: End of turn effects; energy left YOU={sobra[0]}, BOT={sobra[1]}")
        self._energia_sobrante = list(sobra)
        self._gastou_toda_energia = [
            self._gastou_toda_energia[p] and sobra[p] <= 0 for p in (0, 1)
        ]
        for i, f in enumerate(self.frentes):
            for p in (0, 1):
                for c in list(f.cartas[p]):
                    if self.tipo(i) == "deepspace":
                        pass
                    elif c.efeito == "f_cresce":
                        if getattr(c, "silenciado", False):
                            pass
                        elif c.nome == "Bruce Banner":
                            if sobra[p] > 0 and self.rng.random() < 1/3:
                                c.nome, c.custo, c.base = "Hulk", 6, 14
                                c.efeito, c.texto, c.bonus = "", "", 0
                        elif c.nome == "Eson":
                            if self.cabe(i, p):
                                criadas = [x for x in self.lados[p].mao
                                           if getattr(x, "criada", False)]
                                if criadas:
                                    x = self.rng.choice(criadas)
                                    self.lados[p].mao.remove(x)
                                    if not self.colocar(x, p, i):
                                        self.lados[p].mao.append(x)
                        elif c.nome == "Havok":
                            self.lados[p].max_bonus -= 1
                            c.bonus += 3
                        elif c.nome == "Red Hulk":
                            if sobra[1 - p] > 0:
                                c.bonus += 3
                        elif c.nome == "Thena":
                            n_jogadas = sum(1 for ev in self.historico
                                            if ev["kind"] == "play" and ev["player"] == p
                                            and ev["turn"] == self.turno)
                            if n_jogadas == 2:
                                c.bonus += 3
                        elif c.nome in ("Angela", "Bishop", "Clea", "Jim Hammond",
                                        "Nebula", "Nicholas Scratch", "Sebastian Shaw",
                                        "Surtur"):
                            pass
                        else:
                            c.bonus += 1
                    elif c.efeito == "f_adamwarlock":
                        if self.total(i, p) > self.total(i, 1 - p):
                            self.lados[p].comprar(rival_deck=self.lados[1 - p].deck)
                        else:
                            c.bonus += 1
                    elif c.efeito == "f_energia" and sobra[p] > 0:
                        c.bonus += 2
                    elif c.efeito == "f_frente":
                        outras = [x for x in f.cartas[p] if x is not c]
                        if outras:
                            self.rng.choice(outras).bonus += 1
                    elif c.efeito == "f_team":
                        for x in f.cartas[p]:
                            if x is not c:
                                x.bonus += 1
                    elif c.efeito == "f_sunspot" and sobra[p] > 0:
                        c.bonus += sobra[p]
                    elif c.efeito == "f_kitty":
                        if c in list(f.cartas[p]) and len(self.lados[p].mao) < 7:
                            f.cartas[p].remove(c)
                            c.bonus += 1
                            self.lados[p].mao.append(c)
                    elif c.efeito == "f_makkari":
                        if c in self.lados[p].mao:
                            livres = [j for j in range(3) if self.cabe(j, p)]
                            if livres:
                                j = self.rng.choice(livres)
                                self.lados[p].mao.remove(c)
                                if not self.colocar(c, p, j):
                                    self.lados[p].mao.append(c)
                    elif c.efeito == "f_mf" and self.lados[p].mao:
                        self.rng.choice(self.lados[p].mao).bonus += 1
                    elif c.efeito == "f_attuma" and len(f.cartas[p]) > 1:
                        outras = [x for x in f.cartas[p] if x is not c]
                        if outras:
                            self.destruir(min(outras, key=lambda x: self.forca(x, i, p)), i, p)
                    elif c.nome == "Thaddeus Ross" and not getattr(c, "silenciado", False) and sobra[1 - p] > 0:
                        alvos = [x for x in self.lados[p].deck if x.base + x.bonus >= 10]
                        if alvos and len(self.lados[p].mao) < 7:
                            x = self.rng.choice(alvos)
                            self.lados[p].deck.remove(x)
                            self.lados[p].mao.append(x)

                    if self.tipo(i) == "vulcao":
                        self.enfraquecer(c, 1)
                    elif self.tipo(i) == "jardim":
                        c.bonus += 1
                    elif self.tipo(i) == "abismo" and self.turno == 4:
                        self.destruir(c, i, p)

            # location end-of-turn
            if self.tipo(i) == "muirisle":
                for p2 in (0, 1):
                    for c2 in f.cartas[p2]:
                        c2.bonus += 1
            if self.tipo(i) == "jotunheim":
                for p2 in (0, 1):
                    for c2 in f.cartas[p2]:
                        self.enfraquecer(c2, 1)
            if self.tipo(i) == "warriorf":
                for p2 in (0, 1):
                    if f.cartas[p2]:
                        fraca = min(f.cartas[p2], key=lambda x: self.forca(x, i, p2))
                        self.destruir(fraca, i, p2)
            if self.tipo(i) == "rickety":
                for p2 in (0, 1):
                    if len(f.cartas[p2]) > 1:
                        for c2 in list(f.cartas[p2]):
                            self.destruir(c2, i, p2)

        # Black Cat: End of Turn: Discard this from your hand.
        for p in (0, 1):
            for x in list(self.lados[p].mao):
                if x.nome == "Black Cat" and not getattr(x, "silenciado", False):
                    self.lados[p].mao.remove(x)
                    self._aplicar_descarte(x, p)
        # Red Hulk: End of Turn +3 if opponent has unspent Energy (if in hand or in play)
        for p in (0, 1):
            if sobra[1 - p] > 0:
                for x in list(self.lados[p].mao):
                    if (x.efeito == "f_cresce" and x.nome == "Red Hulk"
                            and not getattr(x, "silenciado", False)):
                        x.bonus += 3
        # Doom 2099: End of Turn add DoomBot 2099 to a random location if played exactly 1 card
        for p in (0,1):
            played = sum(1 for ff in self.frentes for x in ff.cartas[p] if getattr(x,'_played_turn',None)==self.turno)
            if played == 1:
                dooms = [(ii, x) for ii, ff in enumerate(self.frentes) for x in ff.cartas[p] if x.nome in ("Doom 2099", "Doctor Doom 2099") and not getattr(x, 'silenciado', False)]
                for _ii, _x in dooms:
                    livres = [j for j in range(3) if self.cabe(j, p)]
                    if livres:
                        j = self.rng.choice(livres)
                        if "DoomBot 2099" in CATALOGO:
                            self.colocar(Carta("DoomBot 2099"), p, j)
                        else:
                            self.criar("DoomBot 2099", 4, p, j)
        for i, f in enumerate(self.frentes):
            if self.tipo(i) == "bridge":
                for p2 in (0, 1):
                    if len(f.cartas[p2]) > 1:
                        for c2 in list(f.cartas[p2]):
                            self.destruir(c2, i, p2)

        # Strange Supreme: End of Turn merge a created ally into this
        for i, f in enumerate(self.frentes):
            for p in (0, 1):
                for c in list(f.cartas[p]):
                    if getattr(c, "_ss_eot", False) and c in f.cartas[p]:
                        created = [x for x in f.cartas[p]
                                   if x is not c and (getattr(x, "criada", False)
                                   or (x.texto or "") in ("Token.", "Token copy.", "Infinity Stone."))]
                        if created:
                            alvo = self.rng.choice(created)
                            if self.merge_into(alvo, c, i, p):
                                c.bonus += 2  # Gains +2 Power from merging

        # Great Web: after each turn, move one random card to the Web for one player
        for i, f in enumerate(self.frentes):
            if f.tipo == "nada" and f.nome == "GreatWeb":
                # Interpret as: pick a random side that has a card here, move one card to another lane
                candidatos = []
                for p in (0, 1):
                    for x in f.cartas[p]:
                        candidatos.append((x, p))
                if candidatos:
                    x, p = self.rng.choice(candidatos)
                    livres = [j for j in range(3) if j != i and self.cabe(j, p)]
                    if livres:
                        self.mover(x, i, self.rng.choice(livres), p)

        self._local_fim_turno()

        # Resolve end-of-turn pending triggers (Hawkeye, Jessica Jones, clears, etc.)
        self._processar_pending("eot")


# ---------------- install ----------------
def _nv_instalar(Jogo, Lado):
    o_rev_f, o_rev, o_ativ = Jogo.revelar_frente, Jogo.revelar, Jogo.ativar
    o_nt, o_ft, o_jog, o_pj = Jogo.novo_turno, Jogo.fim_turno, Jogo.jogar, Jogo.pode_jogar
    o_for, o_cus, o_mpt, o_mov = Jogo.forca, Jogo.custo_efetivo, Jogo.pode_mover_para, Jogo.mover
    o_des, o_apd, o_dsc, o_emp = Jogo.destruir, Jogo._aplicar_descarte, Jogo.descartar, Jogo._empoderar
    o_tot, o_init = Jogo.total, Jogo.__init__
    o_ult = Jogo.ultimo
    o_comp = Lado.comprar

    def _ativa(self, tipo):
        try:
            return any(self.tipo(j) == tipo for j in range(3))
        except Exception:
            return False

    def __init__(self, *a, **k):
        o_init(self, *a, **k)
        try:
            self._nv_abertura = [[x.nome for x in lado.mao] for lado in self.lados]
            self._nv_jogadas = {}
        except Exception:
            pass

    def revelar_frente(self, i):
        r = o_rev_f(self, i)
        try:
            self.frentes[i]._rev_turno = self.turno
            _nv_loc_reveal(self, i, self.frentes[i])
        except Exception as ex:
            _nv_log(self, f"loc reveal: {ex!r}")
        return r

    def revelar(self, c, i, p):
        try:
            lem = any(self.tipo(j) == "lemuria" and getattr(self.frentes[j], "_rev_turno", -1) == self.turno
                      for j in range(3))
        except Exception:
            lem = False
        o_rev(self, c, i, p)
        if lem or not _nv_novo(c) or not c.efeito[:2] in ("r_", "a_"):
            return
        try:
            if getattr(c, "silenciado", False) or self.tipo(i) in ("silencio", "deepspace"):
                return
            if any(x.efeito == "c_cosmo" and not x.silenciado
                   for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1]):
                return
            if c not in self.frentes[i].cartas[p]:
                return
            _nv_acao(self, c, i, p, c.texto)
        except Exception as ex:
            _nv_log(self, f"revelar {c.nome}: {ex!r}")

    def ativar(self, c, i, p):
        r = o_ativ(self, c, i, p)
        if r or not _nv_novo(c) or not c.efeito.startswith("a_"):
            return r
        try:
            if c not in self.frentes[i].cartas[p] or "activate" not in (c.texto or "").lower():
                return r
            key = (i, p, id(c))
            if key in self._activated or self.tipo(i) in ("silencio", "deepspace"):
                return r
            self._activated.add(key)
            self.revelar(c, i, p)
            return True
        except Exception as ex:
            _nv_log(self, f"ativar {c.nome}: {ex!r}")
            return r

    def pode_jogar(self, carta, i, p):
        ok = o_pj(self, carta, i, p)
        if not ok:
            return False
        try:
            for j in range(3):
                if self.tipo(j) == "parkerindustries" and getattr(self.frentes[j], "_rev_turno", -1) == self.turno:
                    if self._nv_jogadas.get((self.turno, p), 0) >= 1:
                        return False
        except Exception:
            pass
        return True

    def jogar(self, c, i, p):
        try:
            for j in range(3):
                if self.tipo(j) == "parkerindustries" and getattr(self.frentes[j], "_rev_turno", -1) == self.turno \
                        and self._nv_jogadas.get((self.turno, p), 0) >= 1:
                    self.add_to_hand(c, p)
                    return False
        except Exception:
            pass
        r = o_jog(self, c, i, p)
        if r is not False:
            try:
                self._nv_jogadas[(self.turno, p)] = self._nv_jogadas.get((self.turno, p), 0) + 1
                _nv_after_play(self, c, i, p)
                _nv_cresce(self, "play", p, i)
            except Exception as ex:
                _nv_log(self, f"after_play: {ex!r}")
        return r

    def novo_turno(self):
        energia = o_nt(self)
        try:
            if self.turno == 6:
                for j in range(3):
                    if self.tipo(j) == "empirestateuniversity":
                        for p in (0, 1):
                            energia[p] += 2
            self._energia_turno = list(energia)
            for j in range(3):
                if self.tipo(j) == "timetheater":
                    _nv_estado(self.frentes[j], "tt", lambda: [True, True])
        except Exception as ex:
            _nv_log(self, f"novo_turno: {ex!r}")
        return energia

    def fim_turno(self, sobra):
        r = o_ft(self, sobra)
        try:
            _nv_end_turn(self)
            _nv_fim_turno_cartas(self)
        except Exception as ex:
            _nv_log(self, f"fim_turno: {ex!r}")
        return r

    def forca(self, c, i, p):
        v = o_for(self, c, i, p)
        return _nv_forca(self, c, i, p, v)

    def total(self, i, p):
        if self.tipo(i) == "cancun":
            return 0
        return o_tot(self, i, p)

    def custo_efetivo(self, c, p):
        custo = o_cus(self, c, p)
        try:
            if custo == 6 and _ativa(self, "titan"):
                custo = 5
            lado = self.lados[p]
            for j in range(3):
                if self.tipo(j) == "fracturedfrontier" and getattr(self.frentes[j], "_rev_turno", -1) == self.turno \
                        and lado.mao and lado.mao[-1] is c:
                    custo = max(0, custo - 2)
            custo = _nv_custo_c(self, c, p, custo)
        except Exception:
            pass
        return max(0, custo)

    def pode_mover_para(self, c, origem, destino, p):
        r = o_mpt(self, c, origem, destino, p)
        if r:
            return True
        try:
            if origem != destino and c.efeito != "c_imune" and self.cabe(destino, p):
                if self.tipo(origem) == "jeangreyschool" and self.turno >= 5:
                    return True
                if (c.texto or "").find("Moveable") >= 0 and c.efeito.startswith(_NV_PREFIXOS):
                    return True
        except Exception:
            pass
        return r

    def mover(self, c, origem, destino, p):
        r = o_mov(self, c, origem, destino, p)
        if r:
            _nv_cresce(self, "move", p)
        return r

    def destruir(self, c, i, p):
        r = o_des(self, c, i, p)
        if r:
            try:
                if _nv_novo(c) and c.efeito.startswith("d_") and not getattr(c, "silenciado", False):
                    txt = (c.texto or "")
                    if "destroy" in txt.lower() or "dies" in txt.lower() or "death" in txt.lower() or True:
                        _nv_acao_morte(self, c, i, p)
                _nv_cresce(self, "destroy", p)
            except Exception as ex:
                _nv_log(self, f"destruir hook: {ex!r}")
        return r

    def _aplicar_descarte(self, c, p):
        if _ativa(self, "tokyo2099"):
            self.add_to_hand(c, p)
            return
        o_apd(self, c, p)
        try:
            if _nv_novo(c) and c.efeito.startswith("desc_"):
                _nv_acao_desc(self, c, p)
            elif _nv_novo(c) and c.efeito.startswith("d_") and "discard" in (c.texto or "").lower():
                _nv_acao(self, c, c.morreu_em if c.morreu_em is not None else 0, p, c.texto)
            _nv_cresce(self, "discard", p)
        except Exception as ex:
            _nv_log(self, f"descarte hook: {ex!r}")

    def descartar(self, p):
        if _ativa(self, "tokyo2099"):
            return None
        return o_dsc(self, p)

    def _empoderar(self, c, n, p):
        try:
            if n and any(self.tipo(j) == "hospice" and c in self.frentes[j].cartas[p] for j in range(3)):
                n = n * 2
        except Exception:
            pass
        return o_emp(self, c, n, p)

    def ultimo_prop(self):
        r = o_ult.fget(self)
        try:
            if any(f.revelada and f.tipo == "sandcastle" for f in self.frentes):
                return min(r, max(5, self.turno))
        except Exception:
            pass
        return r

    def comprar(self, n=1, rival_deck=None):
        antes = list(self.mao)
        tt = None
        try:
            jogo = self._jogo
            if jogo is not None and self._p is not None:
                for j in range(3):
                    if jogo.tipo(j) == "timetheater":
                        g = _nv_estado(jogo.frentes[j], "tt", lambda: [True, True])
                        if g[self._p] and getattr(self, "_nv_ultima", None) is not None and len(self.mao) < 7:
                            g[self._p] = False
                            u = self._nv_ultima
                            self.mao.append(Carta(u.nome, dict(nome=u.nome, custo=u.custo, forca=u.base,
                                                               efeito=u.efeito, texto=u.texto, criada=True)))
                            n = max(0, n - 1)
                        break
        except Exception:
            pass
        r = o_comp(self, n, rival_deck) if rival_deck is not None else o_comp(self, n)
        try:
            novas = [x for x in self.mao if all(x is not y for y in antes)]
            if novas:
                self._nv_ultima = novas[-1]
        except Exception:
            pass
        return r

    Jogo.__init__ = __init__
    Jogo.revelar_frente, Jogo.revelar, Jogo.ativar = revelar_frente, revelar, ativar
    Jogo.pode_jogar, Jogo.jogar, Jogo.novo_turno, Jogo.fim_turno = pode_jogar, jogar, novo_turno, fim_turno
    Jogo.forca, Jogo.total, Jogo.custo_efetivo = forca, total, custo_efetivo
    Jogo.pode_mover_para, Jogo.mover, Jogo.destruir = pode_mover_para, mover, destruir
    Jogo._aplicar_descarte, Jogo.descartar, Jogo._empoderar = _aplicar_descarte, descartar, _empoderar
    Jogo.ultimo = property(ultimo_prop)
    Lado.comprar = comprar


def _nv_acao_morte(self, c, i, p):
    lane = c.morreu_em if c.morreu_em is not None else i
    txt = c.texto or ""
    low = txt.lower()
    corpo = _nv_corpo(txt)
    # self-reviving / returning variants
    if _re.search(r"(return|add)[^.]*(this card|it)[^.]*(hand)", corpo.lower()):
        self.add_to_hand(Carta(c.nome, dict(nome=c.nome, custo=c.custo, forca=c.base, efeito=c.efeito,
                                            texto=c.texto, criada=True)), p)
        corpo = _re.sub(r"[^.]*(return|add)[^.]*hand[^.]*\.?", "", corpo, flags=_re.I)
    _nv_acao(self, c, lane, p, "x: " + corpo, ctx={"lane": lane})


def _nv_acao_desc(self, c, p):
    corpo = _nv_corpo(c.texto)
    low = corpo.lower()
    if _re.search(r"(add|return|put)[^.]*(this card|it)[^.]*(random location|board|here)", low):
        self.por_em_jogo(c, p)
    elif _re.search(r"(add|return)[^.]*(this card|it)[^.]*hand", low):
        self.add_to_hand(c, p)
    else:
        _nv_acao(self, c, 0, p, "x: " + corpo)


# Hook layers. The order matters: each one wraps the previous one.
instalar_extras(Jogo)
_nv_instalar(Jogo, Lado)
instalar_objetivos(Jogo)
