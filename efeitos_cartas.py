"""Card effects: On Reveal, Ongoing, Activate, End of Turn and Objectives."""
from __future__ import annotations

import re as _re
import re as _re_obj
from typing import Any, Optional

from cartas import CATALOGO
from constantes import MAX_CARTAS_POR_LOCAL
from frentes import FRENTES

MAXIMO = MAX_CARTAS_POR_LOCAL


class Carta:
    """Instancia de carta em jogo. Stats base vêm do CATALOGO; bonus/flags mudam em runtime."""

    def __init__(self, nome: str, dados: Optional[dict] = None) -> None:
        if dados is not None:
            d = dados
        elif nome in CATALOGO:
            d = CATALOGO[nome]
        else:
            # Generated/token cards not in catalog (Infinity Stones, etc.)
            d = dict(nome=nome, custo=1, forca=1, efeito="", texto="Token.", criada=True)
        self.nome: str = d["nome"]
        self.custo: int = d["custo"]
        self.base: int = d["forca"]
        self.efeito: str = d.get("efeito", "")
        self.texto: str = d.get("texto", "")
        self.bonus: int = 0
        self.moveu: bool = False
        self.silenciado: bool = False
        self.efeito_roubado: str = ""
        self.texto_roubado: str = ""
        self.morreu_em: Optional[int] = None  # lane where last destroyed
        self.criada: bool = bool(d.get("criada", False))
        self._played_turn: Optional[int] = None
        self._pending: Any = None
        self.escondida: bool = False


class CartasMixin:
    """Card behaviour mixed into Jogo."""

    def merge_into(self, source: Carta, target: Carta, i: int, p: int) -> bool:
        """Merge source into target at location i for player p.
        Target gains source's power; source is removed without full On Destroy chains
        when possible (Snap merge is not a normal destroy). Peni Parker energy on merge."""
        if source is target:
            return False
        if source not in self.frentes[i].cartas[p]:
            return False
        if target not in self.frentes[i].cartas[p]:
            return False
        poder = source.base + source.bonus
        self._empoderar(target, poder, p)
        self.frentes[i].cartas[p].remove(source)
        self.lados[p].mortas.append(source)
        self._registrar("merge", p, card=source, lane=i, power=poder, extra={"into": getattr(target, "nome", None)})
        # Peni Parker: When this merges, you get +1 Energy next turn.
        if source.nome == "Peni Parker" or target.nome == "Peni Parker":
            self.lados[p].extra += 1
        self.log_turnos.append(
            f"T{self.turno}: {'YOU' if p==0 else 'BOT'} merged {source.nome} into {target.nome} at {'LMR'[i]}"
        )
        return True

    def _nico_cast(self, p, i, c):
        """Cast the next Nico Minoru spell and advance the cycle (7 spells)."""
        spells = [
            "damage3",      # +2 power and afflict enemy here -1 (approx of 3 dmg to enemy)
            "draw",         # draw a card
            "destroy_lowest",# destroy lowest enemy here
            "power2",       # +2 power to this
            "add_sister",   # add Sister Grimm-ish token
            "move_right",   # move to the right if possible
            "steal_power",  # steal 1 power from strongest enemy here
        ]
        idx = self._nico_spell[p] % len(spells)
        self._nico_spell[p] = idx + 1
        spell = spells[idx]
        q = 1 - p
        rivais = list(self.frentes[i].cartas[q])
        eu_lane = self.frentes[i].cartas[p]
        if spell == "damage3":
            c.bonus += 2
            if rivais:
                alvo = max(rivais, key=lambda x: x.base + x.bonus)
                self.enfraquecer(alvo, 1)
        elif spell == "draw":
            self.lados[p].comprar(rival_deck=self.lados[q].deck)
        elif spell == "destroy_lowest":
            if rivais:
                alvo = min(rivais, key=lambda x: x.base + x.bonus)
                self.destruir(alvo, i, q)
        elif spell == "power2":
            c.bonus += 2
        elif spell == "add_sister":
            self.criar("Sister Grimm", 2, p, i, texto="Token.")
        elif spell == "move_right":
            if i < 2 and self.cabe(i + 1, p) and c in eu_lane:
                self.mover(c, i, i + 1, p)
        elif spell == "steal_power":
            if rivais:
                alvo = max(rivais, key=lambda x: x.base + x.bonus)
                self.enfraquecer(alvo, 1)
                c.bonus += 1
        self.log_turnos.append(f"T{self.turno}: Nico spell[{idx}]={spell} for {'YOU' if p==0 else 'BOT'}")

    def contagem_criadas(self, p: int) -> int:
        """How many created cards this player currently has on board."""
        n = 0
        for f in self.frentes:
            for x in f.cartas[p]:
                if getattr(x, "criada", False) or (x.texto or "") in ("Token.", "Token copy.", "Infinity Stone."):
                    n += 1
        return n

    # ---------- 2Ã—2 position helpers ----------
    def pos_of(self, c: Carta, i: int, p: int) -> int:
        """Return slot index 0-3 or -1 if not present."""
        try:
            return self.frentes[i].cartas[p].index(c)
        except ValueError:
            return -1

    def is_front(self, c: Carta, i: int, p: int) -> bool:
        """True if card is in front row (slots 0 or 1)."""
        idx = self.pos_of(c, i, p)
        return 0 <= idx <= 1

    def is_back(self, c: Carta, i: int, p: int) -> bool:
        """True if card is in back row (slots 2 or 3)."""
        idx = self.pos_of(c, i, p)
        return idx >= 2

    def card_in_front_of(self, c: Carta, i: int, p: int) -> Optional[Carta]:
        """For a back-row card, return the card directly in front (same column), or None."""
        idx = self.pos_of(c, i, p)
        if idx >= 2:
            front_idx = idx - 2
            lista = self.frentes[i].cartas[p]
            if front_idx < len(lista):
                return lista[front_idx]
        return None

    def tem(self, i: int, p: int, efeito: str) -> bool:
        """True if side `p` has a card with `efeito` at `i`."""
        return any(c.efeito == efeito for c in self.frentes[i].cartas[p])

    def ativo(self, i: int, p: int, efeito: str) -> int:
        """Quantas cartas com esse Continuo estao valendo aqui."""
        if self.tipo(i) in ("islesil", "deepspace") or self.tem(i, 1 - p, "c_cala"):
            return 0
        n = sum(c.efeito == efeito and not c.silenciado for c in self.frentes[i].cartas[p])
        # Super-Skrull: gain enemy Ongoing effects at this location
        if any(c.efeito == "c_superskrull" and not c.silenciado for c in self.frentes[i].cartas[p]):
            n += sum(c.efeito == efeito and not c.silenciado for c in self.frentes[i].cartas[1 - p])
        # Onslaught / Moonstone / Onslaught's Citadel: Onslaught + Citadel = 6x (2^6 = 64x for Iron Man)
        if efeito not in ("c_onslaught",):
            n_ons = sum(1 for c in self.frentes[i].cartas[p]
                        if c.efeito == "c_onslaught" and not c.silenciado)
            has_cit = (self.tipo(i) == "onslaught_cit")
            if n_ons and has_cit:
                n *= (2 + 4 * n_ons)
            elif n_ons:
                n *= (2 * n_ons)
            elif has_cit:
                n *= 2
        return n

    def ve_topo(self, viewer: int, dono: int) -> bool:
        """True if `viewer` may see the top card of `dono`'s deck (Scout, Spy, Seer)."""
        if not self.lados[dono].deck:
            return False
        key = "c_espia" if viewer == dono else "c_espia_rival"
        return sum(self.ativo(i, viewer, k)
                   for i in range(3) for k in (key, "c_espia_ambos")) > 0

    def forca(self, c: Carta, i: int, p: int) -> int:
        """Current Power of a card, including Ongoing and location modifiers."""
        f = self.frentes[i]
        v = c.base + c.bonus
        t = self.tipo(i)
        cit_mult = 2 if t == "onslaught_cit" else 1
        calada = self.tem(i, 1 - p, "c_cala") or t in ("islesil", "deepspace")
        if not c.silenciado and not calada:
            if c.efeito == "c_front" and self.is_front(c, i, p):
                v += 3 * cit_mult
            if c.efeito == "c_back" and self.is_back(c, i, p):
                v += 3 * cit_mult
        if not calada:
            if c.efeito == "c_sozinha":
                if c.nome == "Namor":
                    if len(f.cartas[p]) == 1:
                        v += 5 * cit_mult
                elif c.nome == "Orka":
                    if len(f.cartas[p]) == 1:
                        v += 7 * cit_mult
                elif c.nome == "Warpath":
                    if any(len(ff.cartas[p]) == 0 and ff.tipo != "destruida" for ff in self.frentes):
                        v += 5 * cit_mult
                elif len(f.cartas[p]) == 1:
                    v += 3 * cit_mult
            if c.efeito == "c_cheia":
                if c.nome == "Mojo":
                    if (len(f.cartas[p]) >= self.limite(i)
                            and len(f.cartas[1 - p]) >= self.limite(i)):
                        v += 6 * cit_mult
                elif len(f.cartas[p]) >= self.limite(i):
                    v += 4 * cit_mult
        v += 2 * (self.ativo(i, p, "c_bonus") - (c.efeito == "c_bonus" and not calada))
        for j in (i - 1, i + 1):
            if 0 <= j < 3 and not self.tem(j, 1 - p, "c_cala"):
                v += sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                         for x in self.frentes[j].cartas[p]
                         if x.efeito == "c_vizinha" and not x.silenciado
                         and x.nome not in ("Klaw", "Omega Red"))
        if c.efeito == "c_dobra_bonus" and c.nome == "Devil Dinosaur" and not calada:
            v += 2 * len(self.lados[p].mao) * cit_mult
        if not calada:
            for j in range(3):
                if self.tem(j, 1 - p, "c_cala"):
                    continue
                mult_j = 2 if self.tipo(j) == "onslaught_cit" else 1
                for x in self.frentes[j].cartas[p]:
                    if x.efeito != "c_dobra_bonus" or x.silenciado or x is c:
                        continue
                    if x.nome == "Devil Dinosaur":
                        continue
                    if x.nome == "Ka-Zar":
                        if c.custo == 1:
                            v += 1 * mult_j
                    else:
                        v += 1 * mult_j
        if t == "forja":
            v += 2
        elif t == "pantano" and c.custo <= 1:
            v += 3
        elif t == "geleira" and c.custo >= 4:
            v -= 2
        elif t == "arena" and not c.efeito:
            v += 3

        # Snap-style Ongoing approximations
        n_cerebro = sum((2 if self.tipo(i2) == "onslaught_cit" else 1)
                        for i2 in range(3) for x in self.frentes[i2].cartas[p]
                        if x.efeito == "c_cerebro" and not x.silenciado
                        and not self.tem(i2, 1 - p, "c_cala"))
        if n_cerebro:
            # Cerebro: board-wide, stacks, counts ties ("your highest-Power CARDS have +3").
            maior = max(x.base + x.bonus for f2 in self.frentes for x in f2.cartas[p])
            if c.base + c.bonus == maior:
                v += 3 * n_cerebro
        if c.efeito == "c_darkhawk" and not calada:
            v += 2 * len(self.lados[1 - p].deck) * cit_mult
        # Red Skull: Ongoing enemies here have +2 Power
        if not self.tem(i, p, "c_cala"):
            v += 2 * self.ativo(i, 1 - p, "c_redskull")
        # Typhoid Mary: Ongoing other allies here have -2 Power
        if not self.tem(i, 1 - p, "c_cala"):
            v -= 2 * sum((2 if self.tipo(i) == "onslaught_cit" else 1)
                         for x in self.frentes[i].cartas[p]
                         if x.efeito == "c_typhoid" and not x.silenciado and x is not c)
        if c.efeito == "c_strongguy" and not calada and len(self.lados[p].mao) <= 1:
            v += 6 * cit_mult
        if c.efeito == "c_dazzler" and not calada:
            v += 2 * cit_mult * sum(1 for j in range(3) if len(self.frentes[j].cartas[p]) >= self.limite(j))
        if c.efeito == "c_ronan" and not calada:
            v += 2 * cit_mult * len(self.lados[1-p].mao)
        if c.efeito == "c_ajax" and not calada:
            v += cit_mult * sum(1 for j in range(3) for x in self.frentes[j].cartas[0]+self.frentes[j].cartas[1] if x.bonus < 0)
        if c.efeito == "c_knull" and not calada:
            v += self.poder_destruido * cit_mult
        if c.efeito == "c_gorr" and not calada:
            # Ongoing: +2 for each On Reveal card in play (both sides, all locations)
            n = 0
            for j in range(3):
                for lado in (0, 1):
                    for x in self.frentes[j].cartas[lado]:
                        if x.efeito.startswith("r_") and not x.silenciado:
                            n += 1
            v += 2 * n * cit_mult
        # Blue Marvel: +1 to your other cards at all locations
        if not calada and c.efeito != "c_bluemarvel":
            v += sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                     for j in range(3) for x in self.frentes[j].cartas[p]
                     if x.efeito == "c_bluemarvel" and not x.silenciado and x is not c)
        # DoomBot 2099: Ongoing, other allied DoomBots and Doom have +1 Power.
        if not calada and (c.nome == "Doctor Doom" or c.nome.startswith("DoomBot")
                           or c.nome in ("Doom 2099", "Doctor Doom 2099")):
            v += sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                     for j in range(3) for x in self.frentes[j].cartas[p]
                     if x.efeito == "c_doombot2099" and not x.silenciado and x is not c)
        if c.efeito == "c_cap" and not calada and len(self.frentes[i].cartas[p]) >= 2:
            v += 3 * cit_mult
        # Living Tribunal: the split is applied to lane totals in total().
        if c.efeito == "c_kraven" and c.moveu and not calada:
            v += 2
        # Hydra Stomper: Ongoing +1 for each time an ally moved this game.
        if (c.efeito == "m_forte" and c.nome == "Hydra Stomper"
                and not calada and not c.silenciado):
            v += len(self._moved_this_game[p]) * cit_mult

        if c.efeito == "c_punisher" and not calada:
            v += len(self.frentes[i].cartas[1 - p]) * cit_mult
        # Patriot: +2 to your cards with no abilities
        if not calada and not c.efeito:
            v += 2 * cit_mult * sum(1 for x in self.frentes[i].cartas[p]
                                    if x.efeito == "c_patriot" and not x.silenciado)
        if c.efeito == "c_msmarvel" and not calada:
            v += 2
        if c.efeito == "c_elsa" and not calada:
            if len(self.frentes[i].cartas[p]) >= self.limite(i):
                v += 2
        if c.efeito == "c_galacta" and not calada:
            v += 1

        if c.efeito == "c_lizard" and not calada and len(self.frentes[i].cartas[1-p]) >= 4:
            v -= 4 * cit_mult
        # Doom Witch: enemy cards have -4 Power at every other location.
        if not calada:
            for j in range(3):
                if j != i:
                    v -= 4 * sum((2 if self.tipo(j) == "onslaught_cit" else 1)
                                 for x in self.frentes[j].cartas[1-p]
                                 if x.efeito == "c_doomwitch" and not x.silenciado)
        if t == "nidavell":
            v += 5
        elif t == "washdc" and not c.efeito:
            v += 3
        elif t == "sozinho" and len(self.frentes[i].cartas[p]) == 1:
            v += 5
        elif t == "xandar":
            v += 1
        elif t == "necrosha":
            v -= 2
        elif t == "negzone":
            v -= 3
        elif t == "sewer":
            v -= 1
        elif t == "lakehell" and c.custo == 1:
            v += 2
        elif t == "monmetro":
            todas_mm = f.cartas[0] + f.cartas[1]
            if todas_mm:
                maior_mm = max(x.base + x.bonus for x in todas_mm)
                if c.base + c.bonus == maior_mm:
                    v += 3
        return v

    def vezes_on_reveal(self, c: Carta, i: int, p: int) -> int:
        """Return how many times the On Reveal of `c` fires at location `i` (1 or 2).

        Wong, 1-Cost doublers and doubling locations do not stack with each other.
        """
        if self.tipo(i) == "eco":
            return 2
        if self.tem(i, 1 - p, "c_cala"):
            return 1
        if self.ativo(i, p, "c_wong") or (c.custo == 1 and self.ativo(i, p, "c_wong1")):
            return 2
        return 1

    def disparar_on_reveal(self, c: Carta, i: int, p: int) -> None:
        """Fire the On Reveal of `c`, applying doublers, while it stays at `i`."""
        for _ in range(self.vezes_on_reveal(c, i, p)):
            if c in self.frentes[i].cartas[p]:
                self.revelar(c, i, p)

    def revelar_escondidas(self) -> None:
        """Reveal hidden cards and resolve their On Reveal."""
        for i, f in enumerate(self.frentes):
            for p in (0,1):
                for c in list(f.cartas[p]):
                    if getattr(c, 'escondida', False) and c in f.cartas[p]:
                        c.escondida = False
                        cosmo = any(x.efeito == "c_cosmo" and not x.silenciado
                                    for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1])
                        is_activate = (c.texto.startswith("Activate:") if getattr(c, "texto", "") else False) or c.efeito == "r_herbie"
                        if c.efeito.startswith("r_") and not is_activate and self.tipo(i) not in ("silencio", "deepspace") and not cosmo:
                            self.disparar_on_reveal(c, i, p)

    # ---------- acoes basicas ----------
    def _empoderar(self, c, n, p):
        """Apply +n Power from another ability and trigger Empowered cards."""
        if n == 0:
            return
        c.bonus += n
        if getattr(c, "silenciado", False) or c.efeito != "f_cresce":
            return
        if c.nome == "Clea":
            if c in self.lados[p].mao or any(c in f.cartas[p] for f in self.frentes):
                flames = Carta("Flames of the Faltine", dict(
                    nome="Flames of the Faltine", custo=1, forca=0, efeito="r_flames",
                    texto="On Reveal: Afflict an enemy here with -3 Power.", criada=True))
                self.add_to_hand(flames, p)
        elif c.nome == "Sebastian Shaw":
            if (c in self.lados[p].mao or c in self.lados[p].deck
                    or any(c in f.cartas[p] for f in self.frentes)):
                c.bonus += 2

    def _eh_skill(self, c):
        return (c.nome == "Fastball Special" or c.efeito == "r_fastball"
                or "skill" in (c.texto or "").lower())

    def enfraquecer(self, c: Carta, n: int) -> None:
        """Reduce the Power of a card by `n`, unless it is protected."""
        if c.efeito == "c_imune":
            return
        # Luke Cage (c_luke): owner's cards anywhere can't have Power reduced.
        for i, f in enumerate(self.frentes):
            for p in (0, 1):
                if c in f.cartas[p]:
                    has_luke = any(
                        x.efeito == "c_luke" and not x.silenciado
                        for ff in self.frentes for x in ff.cartas[p]
                    )
                    if has_luke:
                        return
                    break
        c.bonus -= n

    def destruir(self, c: Carta, i: int, p: int) -> bool:
        """Destroy a card and resolve its triggers. Return False if protected."""
        lista = self.frentes[i].cartas[p]
        if (c not in lista or c.efeito == "c_imune"
                or self.tipo(i) == "santuario" or self.ativo(i, p, "c_protege")):
            return False
        poder_c = self.forca(c, i, p)
        lista.remove(c)
        c.morreu_em = i
        self.destruidas += 1
        self.poder_destruido += poder_c
        self._registrar("destroy", p, card=c, lane=i, power=poder_c)
        for f in self.frentes:
            for lado in f.cartas:
                for x in lado:
                    if x.efeito == "cresce_morte":
                        x.bonus += 2
        if c.efeito == "d_energia":
            self.lados[p].extra += 2
        # Nova: When Destroyed: Give allies +1 Power.
        if c.nome == "Nova":
            for j in range(3):
                for x in list(self.frentes[j].cartas[p]):
                    if x is not c:
                        self._empoderar(x, 1, p)
        if c.efeito == "d_nimrod":
            self.lados[p].mortas.append(c)
            self._nimrod_copias(c, i, p)
        elif c.efeito == "d_dobra":
            # Legacy shared key: double power, stay on same location
            c.bonus += c.base + c.bonus
            if not self.colocar(c, p, i):
                self.lados[p].mortas.append(c)
        elif c.efeito == "d_wolverine":
            # Wolverine: +2 Power, regenerate at a random location
            c.bonus += 2
            if not self.por_em_jogo(c, p):
                self.lados[p].mortas.append(c)
        elif c.efeito == "d_x23":
            # X-23: random location +1 energy next turn
            self.lados[p].extra += 1
            if not self.por_em_jogo(c, p):
                self.lados[p].mortas.append(c)
        elif c.efeito == "d_deadpool":
            # Deadpool: back to hand with double Power
            c.bonus += c.base + c.bonus
            if not self.add_to_hand(c, p):
                self.lados[p].mortas.append(c)
        elif c.efeito == "d_bucky":
            # Bucky: Winter Soldier here
            self.lados[p].mortas.append(c)
            if self.cabe(i, p):
                self.criar("Winter Soldier", 6, p, i)
        elif c.efeito == "d_ben":
            # Uncle Ben: Spider-Man here
            self.lados[p].mortas.append(c)
            if self.cabe(i, p):
                try:
                    if "Spider-Man" in CATALOGO:
                        if not self.colocar(Carta("Spider-Man"), p, i):
                            pass
                    else:
                        self.criar("Spider-Man", 3, p, i)
                except Exception:
                    self.criar("Spider-Man", 3, p, i)
        else:
            self.lados[p].mortas.append(c)
        return True

    def copiar(self, alvo: Carta, p: int, j: int, poder: Optional[int] = None, trigger_reveal: bool = False) -> Optional[Carta]:
        """Add a copy of `alvo` to lane j. Copies are marked criada=True.
        By default the copy does NOT fire On Reveal (Snap default for most copy effects)."""
        if not self.cabe(j, p):
            return None
        nova = Carta(alvo.nome, dict(nome=alvo.nome, custo=alvo.custo, forca=alvo.base,
                                      efeito=alvo.efeito, texto=alvo.texto, criada=True))
        nova.criada = True
        nova.silenciado = getattr(alvo, "silenciado", False)
        if poder is not None:
            nova.bonus = poder - nova.base
        else:
            nova.bonus = getattr(alvo, "bonus", 0)
        if not self.colocar(nova, p, j):
            return None
        self._registrar("create", p, card=nova, lane=j, power=nova.base + nova.bonus)
        if trigger_reveal and nova.efeito.startswith("r_") and not nova.silenciado:
            self.disparar_on_reveal(nova, j, p)
        return nova

    def _nimrod_copias(self, c, i, p):
        """Nimrod: when destroyed, add a copy to each other location."""
        poder = c.base + c.bonus
        for j in range(3):
            if j != i:
                self.copiar(c, p, j, poder)

    def pode_mover_para(self, c: Carta, origem: int, destino: int, p: int) -> bool:
        """True if card c may move from origem to destino (incl. New York on turn 6)."""
        if origem == destino or c.efeito == "c_imune" or not self.cabe(destino, p):
            return False
        if self.turno == 6 and self.tipo(destino) == "newyork":
            return True
        return c.efeito in ("movel", "m_forte") or (getattr(c, "texto", "") or "").startswith("Moveable")

    def mover(self, c: Carta, origem: int, destino: int, p: int) -> bool:
        """Move a card between locations. Return True on success."""
        if c.efeito == "c_imune" or origem == destino or not self.cabe(destino, p):
            return False
        # movel once: cannot move again if already moved and is one-shot move card
        if getattr(c, "efeito", None) == "movel" or (c.texto or "").startswith("Moveable once"):
            if getattr(c, "_moved_once", False) and c.nome not in ("Human Torch",):
                # Human Torch is repeatedly moveable in practice via effects; Jeff is once
                if c.nome == "Jeff" or "once" in (c.texto or "").lower():
                    return False
        self.frentes[origem].cartas[p].remove(c)
        if not self.colocar(c, p, destino):
            # destination became invalid/full; keep at origin (no-op move)
            if not self.colocar(c, p, origem):
                # should never happen (we just freed origin)
                self.lados[p].mortas.append(c)
            return False
        c.moveu = True
        c._moved_once = True
        self._moved_any = True
        self._registrar("move", p, card=c, lane=destino, power=c.base + c.bonus, extra={"from": origem})
        if self.tipo(destino) == "kunlun":
            c.bonus += 2
        # Human Torch / Jim Hammond: When this moves, double its Power.
        if c.nome in ("Human Torch", "Jim Hammond"):
            c.bonus += c.base + c.bonus
        elif c.efeito == "m_forte":
            # Per-card move rules; fallback keeps the legacy +3 for custom cards.
            if c.nome == "Dagger":
                c.bonus += 2 * len(self.frentes[destino].cartas[1 - p])
            elif c.nome == "Vulture":
                c.bonus += 4
            elif c.nome == "Redwing":
                if not getattr(c, "_redwing_used", False):
                    c._redwing_used = True
                    mao = self.lados[p].mao
                    if mao and self.cabe(origem, p):
                        carta = self.rng.choice(mao)
                        mao.remove(carta)
                        if not self.colocar(carta, p, origem):
                            mao.append(carta)
            elif c.nome in ("Captain Marvel", "Hercules", "Hydra Stomper",
                            "Iron Fist", "Werewolf"):
                pass
            else:
                c.bonus += 3
        # Multiple Man: When this moves, add a copy to the old location.
        if c.nome == "Multiple Man":
            if self.cabe(origem, p):
                clone = self.copiar(c, p, origem)
                if clone:
                    clone.moveu = False
        # Kraven: When a card moves here, this gets +2 Power.
        for x in self.frentes[destino].cartas[p]:
            if x is not c and x.efeito == "c_kraven" and not x.silenciado:
                x.bonus += 2
        # Hercules: first time another ally moves here each turn, move it to another location
        for x in list(self.frentes[destino].cartas[p]):
            if x is not c and x.nome == "Hercules" and not getattr(x, "silenciado", False):
                key = (self.turno, p, destino)
                used = getattr(self, "_hercules_used", set())
                if key not in used:
                    used.add(key)
                    self._hercules_used = used
                    livres = [j for j in range(3) if j != destino and self.cabe(j, p)]
                    if livres and c in self.frentes[destino].cartas[p]:
                        self.mover(c, destino, self.rng.choice(livres), p)
                break
        return True

    def colocar(self, c: Carta, p: int, i: int) -> bool:
        """Safely place a card object into a lane (no-op if lane full/invalid)."""
        if i is None or i < 0 or i > 2:
            return False
        if not self.cabe(i, p):
            return False
        self.frentes[i].cartas[p].append(c)
        return True

    def por_em_jogo(self, c: Carta, p: int, i: Optional[int] = None) -> bool:
        """Put a card at `i`, or at a random location with room."""
        livres = [j for j in range(3) if self.cabe(j, p)] if i is None else [j for j in ([i] if i is not None else []) if self.cabe(j, p)]
        if not livres:
            return False
        j = self.rng.choice(livres)
        return self.colocar(c, p, j)

    def _aplicar_descarte(self, c, p):
        lado = self.lados[p]
        self._descartou[p] = True
        self._registrar("discard", p, card=c, power=c.base + c.bonus)
        for f in self.frentes:
            for x in f.cartas[p]:
                if x.efeito == "cresce_desc" and x.nome != "Dracula":
                    x.bonus += 2
        # Apocalypse: +4 Power and returns to hand
        if c.nome == "Apocalypse":
            c.bonus += 4
            self.add_to_hand(c, p)
            self._trigger_black_knight(p, c)
            return
        # Dracula interaction? no
        if c.efeito == "desc_volta" and c.nome != "Apocalypse" and self.por_em_jogo(c, p):
            # generic desc_volta cards (kept for custom), Apocalypse handled above
            self._trigger_black_knight(p, c)
            return
        if c.nome == "Swarm":
            for _ in range(2):
                copia = Carta("Swarm")
                copia.custo = 0
                self.add_to_hand(copia, p)
            lado.banidas.append(c)
            self._trigger_black_knight(p, c)
            return
        # Black Knight: when discarded, do not also trigger his own Ongoing
        if c.nome == "Black Knight":
            lado.banidas.append(c)
            return
        if c.efeito == "d_wolverine":
            c.bonus += 2
            if self.por_em_jogo(c, p):
                self._trigger_black_knight(p, c)
                return
        if c.efeito == "d_x23":
            self.lados[p].extra += 1
            if self.por_em_jogo(c, p):
                self._trigger_black_knight(p, c)
                return
        if c.efeito == "d_deadpool":
            c.bonus += c.base + c.bonus
            if self.add_to_hand(c, p):
                self._trigger_black_knight(p, c)
                return
        # Normal discard: keep card available for Hela resurrection
        self._discard_pile[p].append(c)
        lado.banidas.append(c)
        self._trigger_black_knight(p, c)

    def descartar(self, p: int) -> None:
        """Discard one card from the hand of `p`."""
        lado = self.lados[p]
        if not lado.mao:
            return
        self._descartou[p] = True
        voltam = [c for c in lado.mao if c.efeito == "desc_volta"]
        c = self.rng.choice(voltam or lado.mao)
        lado.mao.remove(c)
        self._aplicar_descarte(c, p)

    def _trigger_black_knight(self, p, discarded_card=None):
        if self.black_knight_usado:
            return
        lado = self.lados[p]
        # Ongoing: After you discard a card, add the Ebony Blade to your hand with that card's Power. (once per game)
        for f in self.frentes:
            for x in f.cartas[p]:
                if x.nome == "Black Knight" and not getattr(x, "silenciado", False) and x.efeito in ("c_ebony_blade_trigger", "r_disc_self"):
                    if any(y.nome == "Ebony Blade" for y in lado.mao):
                        self.black_knight_usado = True
                        return
                    power = self.forca(discarded_card, discarded_card.morreu_em, p) if (discarded_card is not None and discarded_card.morreu_em is not None) else (discarded_card.base + discarded_card.bonus if discarded_card is not None else 0)
                    blade = Carta("Ebony Blade", dict(nome="Ebony Blade", custo=4, forca=max(0, power), efeito="r_ebony_blade", texto="On Reveal: Destroy one of your other cards here. Gain its Power."))
                    self.add_to_hand(blade, p)
                    self.black_knight_usado = True
                    return

    def add_to_hand(self, c: Carta, p: int) -> bool:
        """Add a generated/returned card to hand and trigger The Collector (not deck draws)."""
        lado = self.lados[p]
        if not lado.add_to_hand(c):
            return False
        for f in self.frentes:
            for collector in f.cartas[p]:
                if collector.efeito == "c_collector" and not collector.silenciado:
                    collector.bonus += 1
        return True

    def criar(self, nome: str, forca: int, p: int, i: int, efeito: str = "", texto: str = "Token.", custo: int = 1) -> Optional[Carta]:
        """Create a token/generated card on the board. Always marked as criada=True."""
        if self.cabe(i, p):
            dados = dict(nome=nome, custo=custo, forca=forca, efeito=efeito, texto=texto, criada=True)
            c = Carta(nome, dados)
            c.criada = True
            if self.colocar(c, p, i):
                self._registrar("create", p, card=c, lane=i, power=forca)
                return c
        return None

    # ---------- jogada e efeitos ----------
    def jogar(self, c: Carta, i: int, p: int) -> Optional[bool]:
        """Reveal a card that has already been paid for and removed from hand."""
        if not self.cabe(i, p):
            self.add_to_hand(c, p)  # respect 7-card hand limit
            return False
        if not self.colocar(c, p, i):
            self.add_to_hand(c, p)
            return False
        if c.efeito == "r_herbie":
            c._herbie_prog = 0
            c._herbie_usado = False
        self.log_turnos.append(f"T{self.turno}: {'YOU' if p == 0 else 'BOT'} played {c.nome} -> {'L' if i == 0 else 'M' if i == 1 else 'R'}")
        # Keep previous card for Mystique / Absorbing Man (they look at the card played just before them)
        self._prev_jogada = getattr(self, '_prev_jogada', [None, None])
        prev_card = self.ultima_jogada[p]
        self._prev_jogada[p] = prev_card
        self.ultima_jogada[p] = c
        self._jogou_este_turno[p] = True
        c._played_turn = self.turno
        # History: power at the moment of play (before On Reveal mutates it further mid-resolve)
        self._registrar("play", p, card=c, lane=i, power=c.base + c.bonus)

        # Hope Summers: After you play a card here, you get +1 Energy next turn.
        for hope in self.frentes[i].cartas[p]:
            if hope is not c and hope.nome == "Hope Summers" and not getattr(hope, "silenciado", False):
                self.lados[p].extra += 1

        # Agony: After you play a card here, merge this into it.
        for agony in list(self.frentes[i].cartas[p]):
            if agony is c:
                continue
            if agony.nome == "Agony" or agony.efeito == "r_agony":
                self.merge_into(agony, c, i, p)

        # Nico Minoru: after you play your next card, cast a spell
        if c.nome != "Nico Minoru":
            for j in range(3):
                for nico in list(self.frentes[j].cartas[p]):
                    if nico.nome == "Nico Minoru" and not getattr(nico, "silenciado", False):
                        # one spell per Nico waiting; use a flag so only the first play after Nico triggers
                        if getattr(nico, "_nico_armed", False):
                            nico._nico_armed = False
                            self._nico_cast(p, i, nico)
        if self._shuri[p] is not None:        # Shuri: the next card you play, if at her location
            if self._shuri[p] == i:
                c.bonus += c.base + c.bonus
            self._shuri[p] = None
        # f_cresce on-play triggers (Angela, Bishop, Surtur, Nicholas Scratch)
        for x in list(self.frentes[i].cartas[p]):
            if (x is not c and not getattr(x, "silenciado", False)
                    and x.efeito == "f_cresce" and x.nome == "Angela"):
                x.bonus += 1
        for j in range(3):
            for x in list(self.frentes[j].cartas[p]):
                if x is c or getattr(x, "silenciado", False) or x.efeito != "f_cresce":
                    continue
                if x.nome == "Bishop":
                    x.bonus += 1
                elif x.nome == "Surtur" and c.base + c.bonus >= 10:
                    x.bonus += 2
        if self._eh_skill(c):
            for j in range(3):
                for x in list(self.frentes[j].cartas[p]):
                    if (x is not c and not getattr(x, "silenciado", False)
                            and x.efeito == "f_cresce" and x.nome == "Nicholas Scratch"):
                        x.bonus += 1
        if self.tipo(i) == "compra":
            self.lados[p].comprar()

        # Invisible Woman (official): cards you play here are not revealed until the game ends.
        invis = any((x.efeito in ("c_invis", "c_invisible_woman") and x.nome == "Invisible Woman" and not getattr(x,'silenciado',False))
                    for x in self.frentes[i].cartas[p] if x is not c)
        # Dark Dimension: cards here are not revealed until the game ends
        darkdim = self.tipo(i) == "darkdim"
        # Super-Giant: cards played here on the protected turn stay hidden until end of that turn
        sg_until = getattr(self.frentes[i], "_supergiant_until", None)
        if invis or darkdim:
            c.escondida = True
            return
        if sg_until is not None and self.turno <= sg_until:
            c.escondida = True
            # Unhide + resolve at end of this turn
            self.agendar("eot", "supergiant_reveal", player=p, card=c, lane=i, turn=self.turno)
            return

        # Cosmo Ongoing: no On Reveal at this location
        cosmo = any(x.efeito == "c_cosmo" and not x.silenciado
                    for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1])
        # Activate cards do NOT fire on play; they wait for an Activate action
        is_activate = (c.texto.startswith("Activate:") if getattr(c, "texto", "") else False) or c.efeito == "r_herbie"
        if c.efeito.startswith("r_") and not is_activate and self.tipo(i) not in ("silencio", "deepspace") and not cosmo:
            # Wong Ongoing: each c_wong here doubles On Reveal (multiplicative, like Snap).
            # Joaquin Torres (c_wong1): only doubles 1-Cost On Reveals.
            # Location "eco" also doubles once.
            self.disparar_on_reveal(c, i, p)

        if c.efeito == "c_stature":
            pass  # cost reduction when enemy discarded - approximate elsewhere
        self._local_apos_jogar(c, i, p)

        # Iron Fist: after you play your next card, move it one location to the left.
        armed_fist = None
        for j in range(3):
            for x in self.frentes[j].cartas[p]:
                if (x is not c and x.nome == "Iron Fist"
                        and not getattr(x, "silenciado", False)
                        and getattr(x, "_ironfist_armed", False)):
                    armed_fist = x
                    break
            if armed_fist is not None:
                break
        if armed_fist is not None:
            armed_fist._ironfist_armed = False
            if i > 0 and c in self.frentes[i].cartas[p] and self.cabe(i - 1, p):
                self.mover(c, i, i - 1, p)
        if (c.nome == "Iron Fist" and not c.silenciado
                and self.tipo(i) != "silencio" and not cosmo
                and any(c in f.cartas[p] for f in self.frentes)):
            c._ironfist_armed = True

        # Werewolf: after you play a card with an On Reveal, move there and gain +2.
        if c.efeito.startswith("r_") and not is_activate and not getattr(c, "silenciado", False):
            for j in range(3):
                for w in list(self.frentes[j].cartas[p]):
                    if (w.nome == "Werewolf" and not getattr(w, "silenciado", False)
                            and j != i and self.cabe(i, p)):
                        self.mover(w, j, i, p)
                        w.bonus += 2

        # Titania only: after ANY card is played here, she switches sides once.
        # Separate key from Goblin r_switch so Goblins are not bounced back.
        moved = set()
        for side in (0, 1):
            for x in list(self.frentes[i].cartas[side]):
                if id(x) in moved:
                    continue
                if x.efeito == "c_titania" and x is not c and x in self.frentes[i].cartas[side]:
                    if self.cabe(i, 1 - side):
                        self.frentes[i].cartas[side].remove(x)
                        self.frentes[i].cartas[1 - side].append(x)
                        moved.add(id(x))

    def ativar(self, c: Carta, i: int, p: int) -> bool:
        """Activate a card that is already on the board (Activate phase / action)."""
        if c not in self.frentes[i].cartas[p]:
            return False
        if not ((getattr(c, "texto", "") or "").startswith("Activate:")
                or c.efeito == "r_herbie"):
            return False
        if c.efeito == "r_herbie" and (getattr(c, "silenciado", False)
                                       or getattr(c, "_herbie_usado", False)):
            return False
        key = (i, p, id(c))
        if key in self._activated:
            return False  # already activated this turn
        # Cosmo still blocks
        cosmo = any(x.efeito == "c_cosmo" and not x.silenciado
                    for x in self.frentes[i].cartas[0] + self.frentes[i].cartas[1])
        if cosmo or self.tipo(i) in ("silencio", "deepspace"):
            return False
        self._activated.add(key)
        self.log_turnos.append(f"T{self.turno}: {'YOU' if p == 0 else 'BOT'} ACTIVATED {c.nome}")
        self.revelar(c, i, p)
        return True

    def revelar(self, c: Carta, i: int, p: int) -> None:
        """Resolve the On Reveal of a card once, guarding against recursion."""
        cid = id(c)
        if cid in self._reveal_stack or self._reveal_depth > 12:
            return
        self._reveal_stack.add(cid)
        self._reveal_depth += 1
        try:
            self._revelar_body(c, i, p)
        finally:
            self._reveal_stack.discard(cid)
            self._reveal_depth -= 1

    def _revelar_body(self, c, i, p):
        e, eu, q = c.efeito, self.lados[p], 1 - p
        aqui = self.frentes[i].cartas[p]
        rivais = self.frentes[i].cartas[q]
        outras = [x for x in aqui if x is not c]
        def forte(lista, j, lado):
            return max(lista, key=lambda x: self.forca(x, j, lado))
        def fraca(lista, j, lado):
            return min(lista, key=lambda x: self.forca(x, j, lado))

        # Nico Minoru: arm spell for the next card you play (does not draw like generic r_compra)
        if c.nome == "Nico Minoru":
            c._nico_armed = True
            self.log_turnos.append(f"T{self.turno}: Nico Minoru armed for {'YOU' if p==0 else 'BOT'}")
            return

        if e == "r_turn7":
            self.reescrever(i, "Time Rift", "turno7", "This match has 7 turns.")
        elif e == "r_rewrite":
            usados = {f.nome for f in self.frentes}
            nome = self.rng.choice([n for n in FRENTES if n not in usados])
            self.reescrever(i, nome, *FRENTES[nome])
        elif e == "r_galactus":
            if len(aqui) == 1 and self.total(i, p) > self.total(i, q):
                for j in range(3):
                    if j != i:
                        self.destruir_lane(j)
        elif e == "r_magik":
            if self.turno <= 5:
                self.reescrever(i, "Limbo", *FRENTES["Limbo"])
        elif e == "r_inversion":
            cards = [(x, side) for side in (0, 1) for x in list(self.frentes[i].cartas[side])]
            if cards:
                lowest = min(self.forca(x, i, side) for x, side in cards)
                for x, side in cards:
                    power = self.forca(x, i, side)
                    if power == lowest:
                        x.bonus -= 2 * power
        elif e == "r_spectrum":
            for f2 in self.frentes:
                for x in f2.cartas[p]:
                    if x.efeito.startswith("c_") and x is not c:
                        self._empoderar(x, 2, p)
        elif e == "r_shuri":
            self._shuri[p] = i
        elif e == "r_carnage":
            for x in outras:
                if self.destruir(x, i, p):
                    c.bonus += 2
        elif e == "r_ebony_blade" and outras:
            alvo = forte(outras, i, p)
            poder = max(0, self.forca(alvo, i, p))
            if self.destruir(alvo, i, p):
                c.bonus += poder
        elif e == "r_fastball":
            # Sacrifice your highest-Power OTHER ally, then afflict the
            # highest-Power enemy by exactly that ally's current Power.
            if rivais and outras:
                alvo = max(outras, key=lambda x: self.forca(x, i, p))
                poder = max(0, self.forca(alvo, i, p))
                inimigo = max(rivais, key=lambda x: self.forca(x, i, q))
                if self.destruir(alvo, i, p):
                    self.enfraquecer(inimigo, poder)
            # Fastball Special is a Skill card: it has no Power and is banished
            # (gone forever, not "destroyed") right after its own effect resolves.
            if c in aqui:
                aqui.remove(c)
                eu.banidas.append(c)
        elif e == "r_adamantium" and c in aqui:
            mortos = [x for x in eu.mortas if x.morreu_em == i]
            if mortos:
                x = max(mortos, key=lambda y: y.base + y.bonus)
                eu.mortas.remove(x)
                aqui.remove(c)
                eu.banidas.append(c)
                x.bonus = 2 * (x.base + x.bonus) - x.base
                x.morreu_em = None
                aqui.append(x)
        elif e == "r_symbiote" and outras:
            alvo = min(outras, key=lambda x: (x.custo, self.pos_of(x, i, p)))
            if c in aqui and alvo in aqui:
                poder = self.forca(alvo, i, p)
                aqui.remove(alvo)
                c.bonus += poder
                if alvo.efeito.startswith("r_") and alvo.efeito != "r_symbiote":
                    c.efeito = alvo.efeito          # fire it as if it had just revealed
                    try:
                        self._revelar_body(c, i, p)
                    finally:
                        c.efeito = "r_symbiote"      # keeps its own Activate
                elif alvo.efeito and alvo.efeito != "r_symbiote":
                    c.efeito, c.texto = alvo.efeito, alvo.texto
        elif e == "r_kill_left":
            self.destruir_lane(0)
        elif e == "r_kill_right":
            self.destruir_lane(2)
        elif e == "r_kill_sides":
            self.destruir_lane(0)
            self.destruir_lane(2)
        elif e == "r_kill_two":
            vivas = [j for j in range(3) if self.frentes[j].tipo != "destruida"]
            for j in self.rng.sample(vivas, min(2, len(vivas))):
                self.destruir_lane(j)
        elif e == "r_enfraquece" and rivais:
            self.enfraquecer(self.rng.choice(rivais), 1)
        elif e == "r_compra":
            if c.nome == "Agent 13":
                nome = self.rng.choice(list(CATALOGO))
                d = CATALOGO[nome]
                self.add_to_hand(Carta(nome, dict(d, criada=True)), p)
            elif c.nome == "Cable":
                if self.lados[q].deck and len(eu.mao) < 7:
                    x = self.lados[q].deck.pop()
                    eu.mao.append(x)
            elif c.nome == "Crystal":
                eu.comprar(rival_deck=self.lados[q].deck)
                self.lados[q].comprar(rival_deck=eu.deck)
            elif c.nome == "Daken":
                self.add_to_hand(Carta("Muramasa Shard", dict(
                    nome="Muramasa Shard", custo=0, forca=0, efeito="",
                    texto="Token.", criada=True)), p)
            elif c.nome == "Esme Cuckoo":
                if eu.deck and len(eu.mao) < 7:
                    src = self.rng.choice(eu.deck)
                    nova = Carta(src.nome, dict(
                        nome=src.nome, custo=3, forca=4, efeito=src.efeito,
                        texto=src.texto, criada=True))
                    self.add_to_hand(nova, p)
            elif c.nome == "Frigga":
                prev = getattr(self, "_prev_jogada", [None, None])[p]
                if prev is not None and prev is not c:
                    nova = Carta(prev.nome, dict(
                        nome=prev.nome, custo=prev.custo, forca=prev.base,
                        efeito=prev.efeito, texto=prev.texto, criada=True))
                    nova.bonus = prev.bonus
                    self.add_to_hand(nova, p)
            elif c.nome == "Iron Patriot":
                opts = [n for n, d in CATALOGO.items() if d["custo"] in (4, 5, 6)]
                if opts:
                    nome = self.rng.choice(opts)
                    d = CATALOGO[nome]
                    nova = Carta(nome, dict(d, criada=True))
                    if self.add_to_hand(nova, p):
                        self.agendar("eot", "iron_patriot_check", player=p, card=nova,
                                     lane=i, turn=self.turno + 1)
            elif c.nome == "King Eitri":
                if len(eu.mao) < 7:
                    criadas = [x for x in eu.deck
                               if getattr(x, "criada", False)
                               or (x.texto or "") in ("Token.", "Token copy.", "Infinity Stone.")]
                    if criadas:
                        alvo = self.rng.choice(criadas)
                        eu.deck.remove(alvo)
                        eu.mao.append(alvo)
            elif c.nome == "Mantis":
                jogados = [x for x in rivais if getattr(x, "_played_turn", None) == self.turno]
                if jogados and len(eu.mao) < 7:
                    src = self.rng.choice(jogados)
                    nova = Carta(src.nome, dict(
                        nome=src.nome, custo=src.custo, forca=src.base,
                        efeito=src.efeito, texto=src.texto, criada=True))
                    nova.bonus = src.bonus
                    self.add_to_hand(nova, p)
            elif c.nome == "Maria Hill":
                opts = [n for n, d in CATALOGO.items() if d["custo"] == 2]
                if opts:
                    nome = self.rng.choice(opts)
                    d = CATALOGO[nome]
                    self.add_to_hand(Carta(nome, dict(d, criada=True)), p)
            elif c.nome == "Merlin":
                # Start of Turn trigger handled in novo_turno()
                pass
            elif c.nome == "Mirage":
                mao_r = self.lados[q].mao
                if mao_r:
                    menor = min(x.custo for x in mao_r)
                    opts = [x for x in mao_r if x.custo == menor]
                    src = self.rng.choice(opts)
                    nova = Carta(src.nome, dict(
                        nome=src.nome, custo=src.custo, forca=src.base,
                        efeito=src.efeito, texto=src.texto, criada=True))
                    nova.bonus = src.bonus + 2
                    self.add_to_hand(nova, p)
            elif c.nome == "Nico Minoru":
                pass
            elif c.nome == "Sam Wilson":
                livres = [j for j in range(3) if j != i and self.cabe(j, p)]
                if livres:
                    j = self.rng.choice(livres)
                    self.criar("Cap's Shield", 0, p, j, efeito="movel",
                               texto="Moveable", custo=0)
            elif c.nome == "Sentinel":
                d = CATALOGO.get("Sentinel") or dict(nome="Sentinel", custo=2, forca=3, efeito="", texto="Token.", criada=True)
                self.add_to_hand(Carta("Sentinel", dict(d, criada=True)), p)
            elif c.nome == "Snowguard":
                for tn in ("Hawk", "Bear"):
                    self.add_to_hand(Carta(tn, dict(
                        nome=tn, custo=1, forca=2, efeito="", texto="Token.",
                        criada=True)), p)
            elif c.nome == "Thaddeus Ross":
                # End of Turn trigger handled in fim_turno()
                pass
            elif c.nome == "Ancient One":
                self.add_to_hand(Carta("Tao Mandala", dict(
                    nome="Tao Mandala", custo=1, forca=1, efeito="",
                    texto="Token.", criada=True)), p)
            elif c.nome == "The Hood":
                self.add_to_hand(Carta("Demon", dict(
                    nome="Demon", custo=0, forca=2, efeito="", texto="Token.",
                    criada=True)), p)
            elif c.nome == "Valentina":
                opts = [n for n, d in CATALOGO.items() if d["custo"] == 6]
                if opts:
                    nome = self.rng.choice(opts)
                    d = CATALOGO[nome]
                    self.add_to_hand(Carta(nome, dict(
                        nome=nome, custo=max(0, d["custo"] - 2),
                        forca=d["forca"] - 2, efeito=d["efeito"],
                        texto=d["texto"], criada=True)), p)
            elif c.nome == "White Queen":
                mao_r = self.lados[q].mao
                if mao_r:
                    maior = max(x.custo for x in mao_r)
                    opts = [x for x in mao_r if x.custo == maior]
                    src = self.rng.choice(opts)
                    nova = Carta(src.nome, dict(
                        nome=src.nome, custo=src.custo, forca=src.base,
                        efeito=src.efeito, texto=src.texto, criada=True))
                    nova.bonus = src.bonus
                    self.add_to_hand(nova, p)
            else:
                eu.comprar(rival_deck=self.lados[q].deck)
        elif e == "r_compra2":
            if c.nome == "Agamotto":
                # Game Start effect (handled in _aplicar_game_start); no On Reveal.
                pass
            elif c.nome == "Agent Coulson":
                for custo in (4, 5):
                    opts = [n for n, d in CATALOGO.items() if d["custo"] == custo]
                    if opts:
                        nome = self.rng.choice(opts)
                        d = CATALOGO[nome]
                        self.add_to_hand(Carta(nome, dict(d, criada=True)), p)
            elif c.nome == "Beta Ray Bill":
                eu.deck.append(Carta("Stormbreaker", dict(
                    nome="Stormbreaker", custo=1, forca=1, efeito="",
                    texto="Token.", criada=True)))
                self.rng.shuffle(eu.deck)
            elif c.nome == "Blink":
                prev = getattr(self, "_prev_jogada", [None, None])[p]
                if prev is not None and prev is not c:
                    origem = next((j for j in range(3)
                                   if prev in self.frentes[j].cartas[p]), None)
                    opts = [x for x in eu.deck if x.custo >= prev.custo]
                    if origem is not None and opts:
                        novo = self.rng.choice(opts)
                        eu.deck.remove(novo)
                        self.frentes[origem].cartas[p].remove(prev)
                        eu.deck.append(prev)
                        self.rng.shuffle(eu.deck)
                        if self.colocar(novo, p, origem):
                            novo._played_turn = self.turno
                            self._registrar("play", p, card=novo, lane=origem,
                                            power=novo.base + novo.bonus)
                            if novo.efeito.startswith("r_") and not novo.silenciado:
                                self.revelar(novo, origem, p)
            elif c.nome == "Kate Bishop":
                arrows = ["Acid Arrow", "Basic Arrow", "Grapple Arrow", "Pym Arrow"]
                for aname in self.rng.sample(arrows, 2):
                    self.add_to_hand(Carta(aname, dict(
                        nome=aname, custo=1, forca=1, efeito="",
                        texto="Token.", criada=True)), p)
            elif c.nome == "Infinity Ultron":
                stones = [
                    ("Space Stone", "r_stone_space", "On Reveal: Move to another location."),
                    ("Time Stone", "r_stone_time", "On Reveal: Get +1 Energy next turn."),
                    ("Power Stone", "r_stone_power", "Ongoing: +2 Power."),
                    ("Reality Stone", "r_stone_reality", "On Reveal: Replace this location with a random new one."),
                    ("Soul Stone", "r_stone_soul", "On Reveal: Draw a card."),
                    ("Mind Stone", "r_stone_mind", "On Reveal: Replace the text of a random card in your hand with this."),
                ]
                for sname, seff, stext in self.rng.sample(stones, 2):
                    self.add_to_hand(Carta(sname, dict(
                        nome=sname, custo=1, forca=1, efeito=seff,
                        texto=stext, criada=True)), p)
            elif c.nome in ("Jane Foster", "Jane Foster Thor"):
                for x in [x for x in list(eu.deck) if x.custo == 0]:
                    if len(eu.mao) >= 7:
                        break
                    eu.deck.remove(x)
                    eu.mao.append(x)
            elif c.nome == "Nick Fury":
                opts = [n for n, d in CATALOGO.items() if d["custo"] == 6]
                for _ in range(3):
                    if len(eu.mao) >= 7 or not opts:
                        break
                    nome = self.rng.choice(opts)
                    d = CATALOGO[nome]
                    self.add_to_hand(Carta(nome, dict(d, criada=True)), p)
            else:
                eu.comprar(2, rival_deck=self.lados[q].deck)
        elif e == "r_dar":
            self.lados[q].comprar(rival_deck=eu.deck)
        elif e == "r_mao":
            for x in list(eu.mao):
                self._empoderar(x, 1, p)
        elif e == "r_negative":
            # Mister Negative: swap Cost and Power of all cards in your deck
            for x in list(eu.deck):
                old_c, old_b = x.custo, x.base
                x.custo = max(0, min(6, old_b))  # cost clamp 0-6
                x.base = old_c
        elif e == "r_descarta":
            if c.nome == "Black Cat":
                # End of Turn effect handled in fim_turno()
                pass
            elif c.nome == "Blade":
                if eu.mao:
                    alvo = eu.mao[-1]
                    eu.mao.remove(alvo)
                    self._descartou[p] = True
                    self._aplicar_descarte(alvo, p)
            elif c.nome == "M.O.D.O.K.":
                mao_snapshot = list(eu.mao)
                eu.mao.clear()
                for alvo in mao_snapshot:
                    self._descartou[p] = True
                    self._aplicar_descarte(alvo, p)
            elif c.nome == "Sword Master":
                # Discard an odd-costed card from your hand.
                odds = [x for x in eu.mao if x.custo % 2 == 1]
                if odds:
                    alvo = self.rng.choice(odds)
                    eu.mao.remove(alvo); self._descartou[p]=True; self._aplicar_descarte(alvo,p)
            elif c.nome == "Lady Sif":
                # discard highest cost card from hand
                if eu.mao:
                    alvo = max(eu.mao, key=lambda x: x.custo)
                    eu.mao.remove(alvo); self._descartou[p]=True; self._aplicar_descarte(alvo,p)
            elif c.nome == "Colleen Wing":
                if eu.mao:
                    alvo = min(eu.mao, key=lambda x: x.custo)
                    eu.mao.remove(alvo); self._descartou[p]=True; self._aplicar_descarte(alvo,p)
            elif c.nome == "Gambit":
                # Discard a card from your hand to destroy a random enemy.
                if eu.mao:
                    alvo = self.rng.choice(eu.mao)
                    eu.mao.remove(alvo); self._descartou[p]=True; self._aplicar_descarte(alvo,p)
                    inimigos = [(x, j) for j in range(3) for x in self.frentes[j].cartas[1 - p]]
                    if inimigos:
                        xj = self.rng.choice(inimigos)
                        self.destruir(xj[0], xj[1], 1-p)
            elif c.nome == "Corvus Glaive":
                alvos = self.rng.sample(list(eu.mao), min(2, len(eu.mao)))
                for alvo in alvos:
                    if alvo in eu.mao:
                        eu.mao.remove(alvo)
                        self._aplicar_descarte(alvo, p)
                if len(alvos) == 2:
                    eu.max_bonus += 1
            elif c.nome == "Hellcow":
                if eu.mao:
                    alvo = self.rng.choice(eu.mao)
                    eu.mao.remove(alvo)
                    self._aplicar_descarte(alvo, p)
            elif c.nome == "1st Ghost Rider":
                if eu.mao:
                    alvo = min(eu.mao, key=lambda x: x.base + x.bonus)
                    poder_alvo = alvo.base + alvo.bonus
                    eu.mao.remove(alvo)
                    self._aplicar_descarte(alvo, p)
                    c.bonus -= poder_alvo
            elif eu.mao:
                c.bonus += 3
                self.descartar(p)
        elif e == "r_frente":
            if c.nome == "Hulkbuster" and outras:
                alvo = self.rng.choice(list(outras))
                self.merge_into(c, alvo, i, p)
            else:
                for x in outras:
                    self._empoderar(x, 1, p)
        elif e == "r_clone":
            # Mister Sinister / generic: plain copy of self at another location
            livres = [j for j in range(3) if j != i and self.cabe(j, p)]
            if livres:
                j = self.rng.choice(livres)
                self.criar(c.nome, c.base + c.bonus, p, j)
        elif e == "r_tiger":
            # White Tiger: add an 8-Power Tiger to another location
            livres = [j for j in range(3) if j != i and self.cabe(j, p)]
            if livres:
                j = self.rng.choice(livres)
                self.criar("Tiger", 8, p, j)
        elif e == "r_zola" and outras:
            # Arnim Zola: destroy one of your other cards here, copy THAT card to the other locations
            alvo = forte(outras, i, p)
            poder = self.forca(alvo, i, p)
            ativavel = (alvo.texto or "").startswith("Activate:") or alvo.efeito == "r_herbie"
            if self.destruir(alvo, i, p):
                for j in range(3):
                    if j != i:
                        bloqueado = self.tipo(j) in ("silencio", "deepspace") or any(
                            x.efeito == "c_cosmo" and not x.silenciado
                            for x in self.frentes[j].cartas[0] + self.frentes[j].cartas[1])
                        # trigger_reveal fires the copy's On Reveal in its own lane (j)
                        self.copiar(alvo, p, j, poder, trigger_reveal=not (ativavel or bloqueado))
        elif e == "r_devora1" and outras:
            if c.nome == "Deathlok":
                for x in list(outras):
                    if x in self.frentes[i].cartas[p]:
                        self.destruir(x, i, p)
            elif c.nome == "Kid Omega":
                # Activate handled elsewhere; fallback no-op
                pass
            elif c.nome == "Strange Supreme":
                # Gains +2 from merging; End of Turn: Merge a created ally into this.
                # Mark for EOT processing in fim_turno
                c._ss_eot = True
            else:
                if self.destruir(fraca(outras, i, p), i, p):
                    c.bonus += 4
        elif e == "r_devora":
            if c.nome == "Destroyer":
                for j in range(3):
                    if j == i:
                        continue
                    for x in list(self.frentes[j].cartas[p]):
                        self.destruir(x, j, p)
            elif c.nome == "Misery":
                # Repeat On Reveal abilities of other allies here, then destroy them.
                alvos = list(outras)
                for x in alvos:
                    if x in self.frentes[i].cartas[p] and x.efeito.startswith("r_") and not x.silenciado:
                        self.revelar(x, i, p)
                for x in alvos:
                    if x in self.frentes[i].cartas[p]:
                        self.destruir(x, i, p)
            else:
                # Venom (default): destroy other allies here, add their Power
                for x in list(outras):
                    if x in self.frentes[i].cartas[p]:
                        valor = self.forca(x, i, p)
                        if self.destruir(x, i, p):
                            c.bonus += max(valor, 0)
        elif e == "r_puxa":
            # official differs by card: Ghost-Spider moves last card you played here;
            # Polaris moves enemy 1/2-cost here; Xorn is reactive (handled elsewhere);
            # Doctor Strange pulls highest-power ally here.
            if c.nome == "Ghost-Spider":
                prev = getattr(self, "_prev_jogada", [None, None])[p]
                if prev and prev is not c:
                    for j in range(3):
                        if prev in self.frentes[j].cartas[p] and j != i and self.cabe(i, p):
                            self.mover(prev, j, i, p)
                            break
            elif c.nome == "Polaris":
                alvos = [(x, j) for j in range(3) if j != i for x in self.frentes[j].cartas[1-p]
                         if x.custo in (1, 2) and x.efeito != "c_imune" and self.cabe(i, 1 - p)]
                if alvos:
                    x, j = self.rng.choice(alvos)
                    self.mover(x, j, i, 1-p)
            else:
                # Doctor Strange (and generic): move highest-Power other card(s) ally to here
                fora = [(x, j) for j in range(3) if j != i
                        for x in self.frentes[j].cartas[p] if x is not c]
                if fora:
                    best = max(self.forca(x, j, p) for x, j in fora)
                    alvos = [(x, j) for x, j in fora if self.forca(x, j, p) == best]
                    for x, j in alvos:
                        if self.cabe(i, p) and x in self.frentes[j].cartas[p]:
                            self.mover(x, j, i, p)
        elif e == "r_area":
            for x in rivais:
                self.enfraquecer(x, 1)
        elif e == "r_praga":
            for x in rivais:
                self.enfraquecer(x, 2)
        elif e == "r_rouba" and rivais:
            x = forte(rivais, i, q)
            if x.efeito != "c_imune":
                x.bonus -= 2
                c.bonus += 2
        elif e == "r_hela":
            # Hela: For each different Cost among discarded cards, resurrect one to a random location.
            pile = self._discard_pile[p]
            if not pile:
                # fallback: banidas that look like discards
                pile = [x for x in eu.banidas if x not in eu.mortas]
            by_cost = {}
            for x in list(pile):
                by_cost.setdefault(getattr(x, "custo", 0), []).append(x)
            for cost, xs in list(by_cost.items()):
                alvo = self.rng.choice(xs)
                livres = [j for j in range(3) if self.cabe(j, p)]
                if not livres:
                    break
                # remove from tracking piles
                if alvo in self._discard_pile[p]:
                    self._discard_pile[p].remove(alvo)
                if alvo in eu.banidas:
                    eu.banidas.remove(alvo)
                if alvo in eu.mortas:
                    eu.mortas.remove(alvo)
                alvo.silenciado = False
                j = self.rng.choice(livres)
                if not self.colocar(alvo, p, j):
                    eu.mortas.append(alvo)
                # resurrected card's On Reveal does not trigger
        elif e == "r_revive" and eu.mortas:
            # Generic revive (other cards): bring back last destroyed/discarded card to this location.
            x = eu.mortas.pop()
            x.silenciado = False
            if not self.colocar(x, p, i):
                eu.mortas.append(x)
        elif e == "r_matilha":
            if c.nome == "Ares":
                topo_eu = sum(x.base + x.bonus for x in eu.deck[-3:])
                topo_riv = sum(x.base + x.bonus for x in self.lados[q].deck[-3:])
                if topo_eu > topo_riv:
                    c.bonus += 6
            elif c.nome in ("Drax", "Gamora", "Groot", "Rocket Raccoon", "Star-Lord"):
                if any(getattr(x, "_played_turn", None) == self.turno for x in rivais):
                    c.bonus += 4
            elif c.nome == "Hit-Monkey":
                n = sum(1 for ev in self.historico
                        if ev["kind"] == "play" and ev["player"] == p
                        and ev["turn"] == self.turno and ev["card_id"] != id(c))
                c.bonus += 2 * n
            elif c.nome == "Sage":
                poderes = {self.forca(x, i, lado)
                           for lado in (p, q) for x in self.frentes[i].cartas[lado]
                           if x is not c}
                c.bonus += 2 * len(poderes)
            else:
                c.bonus += 2 * len(outras)
        elif e == "r_forja":
            eu.forja += 3
        elif e == "r_mata_fraca":
            for x in list(rivais):
                if self.forca(x, i, q) <= 2:
                    self.destruir(x, i, q)
        elif e == "r_filhotes":
            if c.nome == "Brood":
                # Add 2 Broodlings here with the same Power.
                for _ in range(2):
                    if self.cabe(i,p):
                        b = Carta("Broodling", dict(nome="Broodling", custo=3, forca=c.base, efeito="", texto="Token."))
                        b.bonus = c.bonus
                        self.colocar(b, p, i)
            elif c.nome == "Debrii":
                for j in range(3):
                    if j != i:
                        for lado in (0,1):
                            if self.cabe(j,lado):
                                self.criar("Rock", 0, lado, j)
            elif c.nome == "Doom 2099" or c.nome == "Doctor Doom 2099":
                pass # End of Turn effect handled in fim_turno
            elif c.nome == "Shanna":
                ones = [n for n,d in CATALOGO.items() if d["custo"]==1 and n not in ("Shanna",)]
                for j in range(3):
                    if self.cabe(j,p) and ones:
                        n = self.rng.choice(ones)
                        d = CATALOGO[n]
                        self.colocar(Carta(n, dict(nome=n,custo=d["custo"],forca=d["forca"],efeito=d["efeito"],texto=d["texto"])), p, j)
            elif c.nome == "Luna Snow":
                # Add an Ice Cube to each side of this location.
                for lado in (0,1):
                    if self.cabe(i,lado):
                        self.criar("Ice Cube", 0, lado, i)
            else:
                # generic/default: two 2-Power tokens here
                self.criar("Cub", 2, p, i)
                self.criar("Cub", 2, p, i)
        elif e == "r_doom":
            # Doctor Doom: 5-Power DoomBot at each other location
            for j in range(3):
                if j != i and self.cabe(j, p):
                    self.criar("DoomBot", 5, p, j)
        elif e == "r_squirrel":
            # Squirrel Girl: 1-Power Squirrel at each other location
            for j in range(3):
                if j != i and self.cabe(j, p):
                    self.criar("Squirrel", 1, p, j)
        elif e == "r_ultron":
            # Ultron: 2-Power Drone at each other location
            for j in range(3):
                if j != i and self.cabe(j, p):
                    self.criar("Drone", 2, p, j)
        elif e == "r_empurra" and rivais:
            livres = [j for j in range(3) if j != i and self.cabe(j, q)]
            if livres:
                self.mover(fraca(rivais, i, q), i, self.rng.choice(livres), q)
        elif e == "r_mata_forte":
            alvos = [x for x in rivais if x.custo <= 3]
            if alvos:
                self.destruir(forte(alvos, i, q), i, q)
        elif e == "r_atrai":
            # Magneto: Move all 3 and 4-Cost enemy cards to this location (official)
            if c.nome == "Magneto":
                for j in range(3):
                    if j == i: continue
                    for x in list(self.frentes[j].cartas[q]):
                        if x.custo in (3, 4) and self.cabe(i, q) and x in self.frentes[j].cartas[q]:
                            self.mover(x, j, i, q)
            else:
                fora = [(x, j) for j in range(3) if j != i
                        for x in self.frentes[j].cartas[q]]
                if fora:
                    x, j = self.rng.choice(fora)
                    self.mover(x, j, i, q)
        elif e in ("r_todas", "r_todas3"):
            n = 3 if e == "r_todas3" else 2
            for f in self.frentes:
                for x in list(f.cartas[p]):
                    if x is not c:
                        self._empoderar(x, n, p)
        elif e == "r_copia" and rivais:
            c.bonus += max(0, self.forca(forte(rivais, i, q), i, q)) + 4
        elif e == "r_energia":
            if c.nome == "Black Swan":
                eu._black_swan_ate = max(getattr(eu, "_black_swan_ate", -1), self.turno + 1)
            elif c.nome == "Hope Summers":
                pass  # After you play a card here hook in jogar()
            elif c.nome == "Jennifer Kale":
                eu.extra += 1
            elif c.nome == "Peni Parker":
                spdr = Carta("SP//dr", dict(
                    nome="SP//dr", custo=3, forca=5, efeito="",
                    texto="Token.", criada=True))
                self.add_to_hand(spdr, p)
            elif c.nome == "Psylocke":
                eu.extra += 1
            elif c.nome == "Wiccan":
                if self._gastou_toda_energia[p]:
                    eu.max_bonus += 2
            else:
                eu.extra += 2
        elif e == "r_chamas":
            for j in range(3):
                alvo = list(self.frentes[j].cartas[q])
                if alvo:
                    self.enfraquecer(forte(alvo, j, q), 3)
        elif e == "r_flames" and rivais:
            self.enfraquecer(self.rng.choice(rivais), 3)
        elif e == "r_mortos":
            # Legacy On Reveal version (kept for tests / older cards)
            c.bonus += 2 * self.destruidas
        elif e == "r_silence" and rivais:
            alvo = forte(rivais, i, q)
            alvo.silenciado = True
        elif e == "r_steal_text" and rivais:
            # Generic fallback (legacy / other cards still on this key)
            alvos = [x for x in rivais if x.efeito.startswith("c_")]
            if alvos:
                alvo = forte(alvos, i, q)
                c.efeito, c.texto = alvo.efeito, alvo.texto
                c.bonus += 2
        elif e == "r_prodigy":
            # 2Ã—2: back-row (2 or 3) copies the card directly in front (same column)
            frente = self.card_in_front_of(c, i, p)
            if frente is not None and frente is not c:
                c.efeito, c.texto = frente.efeito, frente.texto
        elif e == "r_mystique":
            # Copy Ongoing of the last card you played (before this one), if still in play.
            # Fallback: ultima_jogada if _prev_jogada missing (edge cases / older saves).
            prev = None
            prevs = getattr(self, "_prev_jogada", [None, None])
            if isinstance(prevs, list) and p < len(prevs):
                prev = prevs[p]
            if prev is None:
                prev = getattr(self, "ultima_jogada", [None, None])[p]
            if prev is not None and prev is not c and getattr(prev, "efeito", "").startswith("c_"):
                em_jogo = any(prev in f.cartas[p] for f in self.frentes)
                if em_jogo:
                    c.efeito = prev.efeito
                    c.texto = prev.texto or prev.efeito
        elif e == "r_ironlad":
            if eu.deck:
                topo = eu.deck[-1]
                c.efeito, c.texto = topo.efeito, topo.texto
        elif e == "r_copycat":
            # Trigger is on draw; if somehow revealed, try bottom of enemy deck
            rival_deck = self.lados[q].deck
            if rival_deck:
                fundo = rival_deck[0]
                c.efeito, c.texto = fundo.efeito, fundo.texto
        elif e == "r_absorbing":
            prev = getattr(self, "_prev_jogada", [None, None])[p]
            if prev and prev.efeito.startswith("r_"):
                em_jogo = any(prev in f.cartas[p] for f in self.frentes)
                if em_jogo:
                    c.efeito, c.texto = prev.efeito, prev.texto
                    # Re-trigger the copied On Reveal once
                    if self.tipo(i) != "silencio":
                        self.revelar(c, i, p)
                        return  # avoid fall-through
        elif e == "r_rogue" and rivais:
            alvos = [x for x in rivais if x.efeito.startswith("c_") and not x.silenciado]
            if alvos:
                alvo = forte(alvos, i, q)
                c.efeito, c.texto = alvo.efeito, alvo.texto
                c.efeito_roubado, c.texto_roubado = alvo.efeito, alvo.texto
                alvo.silenciado = True
                alvo.efeito, alvo.texto = "", "Silenced by Rogue."
        elif e in ("r_discard_enemy", "r_discard_even", "r_discard_odd", "r_discard_high"):
            mao = self.lados[q].mao
            if mao:
                if e == "r_discard_even":
                    opcoes = [x for x in mao if x.custo % 2 == 0]
                elif e == "r_discard_odd":
                    opcoes = [x for x in mao if x.custo % 2 == 1]
                elif e == "r_discard_high":
                    maior = max(x.custo for x in mao); opcoes = [x for x in mao if x.custo == maior]
                else:
                    opcoes = mao[:]
                if opcoes:
                    x = self.rng.choice(opcoes); mao.remove(x); self.lados[q].banidas.append(x)
                    for f in self.frentes:
                        for y in f.cartas[q]:
                            if y.efeito == "cresce_desc" and y.nome != "Dracula": y.bonus += 2
        elif e == "r_destroy_self" and outras:
            if self.destruir(self.rng.choice(outras), i, p): c.bonus += 5
        elif e == "r_deck_lane":
            if eu.deck and self.cabe(i, p):
                x = eu.deck.pop()
                bonus_forja = eu.forja
                eu.forja = 0
                if not self.colocar(x, p, i):
                    eu.deck.append(x)
                    x.bonus += bonus_forja
                else:
                    if bonus_forja:
                        self._empoderar(x, bonus_forja, p)
                    if x.efeito.startswith("r_") and self.tipo(i) != "silencio":
                        self.revelar(x, i, p)

        elif e == "r_dobra_self":
            c.bonus += c.base + c.bonus  # double current power
        elif e == "r_storm":
            # official: next turn is the last turn cards can be played here
            self.reescrever(i, "Flooded", "ate_turno", "Next turn is the last turn cards can be played here.")
            self.frentes[i].bloq_ate = self.turno + 1
        elif e == "r_wave":
            self._wave_ate = max(self._wave_ate, self.turno + 1)   # until the end of next turn
        elif e == "r_switch":
            # Goblin: switch sides if space
            if self.cabe(i, q) and c in aqui:
                aqui.remove(c)
                if not self.colocar(c, q, i):
                    aqui.append(c)
        elif e == "r_viper" and outras:
            x = self.rng.choice(outras)
            if self.cabe(i, q):
                aqui.remove(x)
                if not self.colocar(x, q, i):
                    aqui.append(x)
        elif e == "r_valkyrie":
            for lado in (p, q):
                for x in self.frentes[i].cartas[lado]:
                    alvo = 3
                    x.bonus = alvo - x.base
        elif e == "r_shadowking":
            for lado in (p, q):
                for x in self.frentes[i].cartas[lado]:
                    x.bonus = 0
        elif e == "r_beast":
            for x in list(outras):
                if x in aqui:
                    aqui.remove(x)
                    x.custo = max(1, x.custo - 1)
                    if not self.add_to_hand(x, p):
                        aqui.append(x)  # hand full: leave on board
        elif e == "r_falcon":
            for j in range(3):
                for x in list(self.frentes[j].cartas[p]):
                    if x.custo == 1:
                        self.frentes[j].cartas[p].remove(x)
                        if not self.add_to_hand(x, p):
                            if not self.colocar(x, p, j):
                                self.lados[p].mortas.append(x)  # should not happen; never overflow
        elif e == "r_zabu":
            for x in eu.deck:
                if x.custo == 4:
                    x.custo = max(1, x.custo - 1)
        elif e == "r_taskmaster":
            # Copy the Power of the last card you played (before Taskmaster)
            prev = getattr(self, "_prev_jogada", [None, None])[p]
            if prev is not None and prev is not c:
                loc_prev = next((j for j in range(3) if prev in self.frentes[j].cartas[p]), None)
                if loc_prev is not None:
                    target_p = self.forca(prev, loc_prev, p)
                else:
                    target_p = prev.base + prev.bonus
                c.bonus = target_p - c.base
        elif e == "r_shang" and rivais:
            alvos = [x for x in rivais if self.forca(x, i, q) >= 10]
            if alvos:
                alvo = forte(alvos, i, q)
                self.destruir(alvo, i, q)
        elif e == "r_enchantress":
            for lado in (p, q):
                for x in self.frentes[i].cartas[lado]:
                    if x.efeito.startswith("c_") and not x.silenciado:
                        x.silenciado = True
        elif e == "r_odin":
            # Re-trigger ally On Reveals here; Wong still doubles each trigger
            if self.tipo(i) in ("silencio", "deepspace"):
                pass
            else:
                for x in list(outras):
                    if x.efeito.startswith("r_") and x in self.frentes[i].cartas[p]:
                        self.disparar_on_reveal(x, i, p)
        elif e == "r_electro":
            eu.max_bonus += 1  # +1 Max Energy (Ongoing limits to 1 card/turn in pode_jogar)
        elif e == "r_spiderman":
            # move to another location and pull an enemy
            livres = [j for j in range(3) if j != i and self.cabe(j, p)]
            if livres:
                j = self.rng.choice(livres)
                if self.mover(c, i, j, p) and rivais:
                    alvos = list(self.frentes[i].cartas[q])
                    if alvos:
                        alvo = alvos[0]
                        if alvo in self.frentes[i].cartas[q] and self.cabe(j, q):
                            self.frentes[i].cartas[q].remove(alvo)
                            if not self.colocar(alvo, q, j):
                                if not self.colocar(alvo, q, i):
                                    self.lados[q].mortas.append(alvo)
        elif e == "r_jugg" and rivais:
            # Juggernaut (official): Move away all enemy cards played here this turn (including unrevealed)
            for x in list(self.frentes[i].cartas[q]):
                if getattr(x, '_played_turn', None) == self.turno:
                    dests = [j for j in range(3) if j != i and self.cabe(j, q)]
                    if dests and x in self.frentes[i].cartas[q]:
                        self.mover(x, i, self.rng.choice(dests), q)
        elif e == "r_leech":
            for x in self.lados[q].mao:
                if x.custo >= 6:
                    x.silenciado = True
                    x.efeito = ""
                    x.texto = ""
        elif e == "r_korg":
            # shuffle rock into enemy deck
            rock = type(c)("Rock", dict(nome="Rock", custo=1, forca=0, efeito="", texto="Token."))
            self.lados[q].deck.append(rock)
            self.rng.shuffle(self.lados[q].deck)
        elif e == "r_rockslide":
            for _ in range(2):
                rock = type(c)("Rock", dict(nome="Rock", custo=1, forca=0, efeito="", texto="Token."))
                self.lados[q].deck.append(rock)
            self.rng.shuffle(self.lados[q].deck)
        elif e == "r_iceman" and self.lados[q].mao:
            x = self.rng.choice(self.lados[q].mao)
            x.custo += 1
        elif e == "r_cloak":
            # Cloak: next turn, cards can move to this location (both sides). Flag on the location.
            self.frentes[i]._cloak_until = self.turno + 1
            self.agendar("eot", "cloak_clear", player=None, lane=i, turn=self.turno + 1)

        elif e == "r_hawkeye":
            # Hawkeye: +3 Power if no card was played at this location next turn
            self.agendar("eot", "hawkeye_check", player=p, card=c, lane=i, turn=self.turno + 1)
        elif e == "r_jj":
            # Jessica Jones: +4 if you don't play a card here next turn
            self.agendar("eot", "jj_check", player=p, card=c, lane=i, turn=self.turno + 1)
        elif e == "r_rhino":
            self.criar("Rock", 0, p, i)
        elif e == "r_heimdall":
            # move other cards one left
            for j in (2, 1):
                for x in list(self.frentes[j].cartas[p]):
                    if x is not c and self.cabe(j - 1, p):
                        self.mover(x, j, j - 1, p)
        elif e == "r_gilgamesh":
            boost = sum(1 for j in range(3) for x in self.frentes[j].cartas[p] if x is not c and x.bonus > 0)
            c.bonus += boost
        elif e == "r_cassandra":
            for x in self.lados[q].deck:
                x.bonus -= 1
            c.bonus += max(1, len(self.lados[q].deck) // 5)
        elif e == "r_mordo":
            if self.lados[q].deck:
                self.lados[q].deck[-1].custo = 6
        elif e == "r_sandman":
            for lado in self.lados:
                for x in lado.mao:
                    x.custo = min(6, x.custo + 1)
        elif e == "r_annihilus":
            for j in range(3):
                for x in list(self.frentes[j].cartas[p]):
                    if self.forca(x, j, p) < 0 and self.cabe(j, q):
                        self.frentes[j].cartas[p].remove(x)
                        if not self.colocar(x, q, j):
                            if not self.colocar(x, p, j):
                                self.lados[p].mortas.append(x)
        elif e == "r_toxin":
            n = 0
            for x in list(outras):
                if x in aqui:
                    aqui.remove(x)
                    if self.add_to_hand(x, p):
                        n += 1
                    else:
                        aqui.append(x)  # hand full: leave on board
            c.bonus += 2 * n
        elif e == "r_morph" and self.lados[q].mao:
            alvo = self.rng.choice(self.lados[q].mao)
            c.base = alvo.base
            c.bonus = alvo.bonus
            c.efeito = alvo.efeito
            c.texto = alvo.texto
        elif e == "r_sentry":
            self.criar("Void", -8, p, 2 if i != 2 else 1)
        elif e == "r_blob":
            gained = 0
            while eu.deck and gained < 13:
                x = eu.deck.pop()
                gained += max(0, x.base)
                c.bonus += max(0, x.base)
                eu.mortas.append(x)
        elif e == "r_sersi":
            # Sersi: transform other cards here into random cards of same cost
            by_cost = {}
            for nome, d in CATALOGO.items():
                by_cost.setdefault(d["custo"], []).append(nome)
            for x in list(outras):
                if x not in self.frentes[i].cartas[p]:
                    continue
                opts = by_cost.get(x.custo) or by_cost.get(min(6, x.custo + 1)) or []
                if not opts:
                    continue
                novo_nome = self.rng.choice(opts)
                d = CATALOGO[novo_nome]
                # Replace in-place stats/text; keep board position object identity for simplicity
                old_power = x.base + x.bonus
                x.nome = d["nome"]
                x.custo = d["custo"]
                x.base = d["forca"]
                x.efeito = d["efeito"]
                x.texto = d["texto"]
                x.bonus = 0
                x.silenciado = False
        elif e == "r_supergiant":
            # Super-Giant: cards played here next turn are not revealed until the end of that turn.
            # Model: flag the location; jogar() already supports escondida via Invisible Woman-like check.
            f = self.frentes[i]
            f._supergiant_until = self.turno + 1
            self.agendar("eot", "supergiant_clear", player=p, lane=i, turn=self.turno + 1,
                         data={})


        elif e == "r_agatha":
            # Agatha stays on board and takes control of this side's plays
            self._agatha_control[p] = True
            self.log_turnos.append(f"T{self.turno}: Agatha takes control of {'YOU' if p==0 else 'BOT'}")
        elif e == "r_agony":
            # Agony text: "After you play a card here, merge this into it."
            # Trigger is handled in jogar() when a later card is played at this location.
            pass
        elif e == "r_herbie":
            if not getattr(c, "_herbie_usado", False):
                prog = getattr(c, "_herbie_prog", 0)
                if prog == 0:
                    eu.extra += 2
                elif prog == 1:
                    for j in range(3):
                        if j == i:
                            continue
                        aliados = [x for x in self.frentes[j].cartas[p] if x is not c]
                        for x in self.rng.sample(aliados, min(2, len(aliados))):
                            self._empoderar(x, 1, p)
                elif prog == 2:
                    self.criar("Rock", 4, p, i)
                elif prog == 3:
                    c.bonus += c.base + c.bonus
                c._herbie_usado = True
        elif e == "r_highevo":
            # unlock vanilla cards: give +1 to no-ability cards in hand/deck
            for x in list(eu.mao) + list(eu.deck):
                if not x.efeito:
                    self._empoderar(x, 1, p)
        elif e == "r_kang":
            # Signal main loop to rewind the turn (snapshot restored, Kang banished)
            self._kang_triggered = p
            self.log_turnos.append(f"T{self.turno}: Kang REWIND triggered by {'YOU' if p==0 else 'BOT'}")
        elif e == "r_lockjaw":
            if eu.deck and outras:
                x = self.rng.choice(list(outras))
                if x in aqui:
                    y = eu.deck.pop()
                    aqui.remove(x)
                    eu.deck.append(x)
                    self.rng.shuffle(eu.deck)
                    aqui.append(y)
                    if y.efeito.startswith("r_") and self.tipo(i) != "silencio":
                        self.revelar(y, i, p)
        elif e == "r_loki":
            # steal opponent deck costs -1
            opp = list(self.lados[q].deck)
            if opp:
                eu.deck = []
                for x in opp:
                    y = type(x)(x.nome, dict(nome=x.nome, custo=max(1, x.custo-1), forca=x.base, efeito=x.efeito, texto=x.texto))
                    eu.deck.append(y)
                self.rng.shuffle(eu.deck)
        elif e == "r_mbaku":
            # M'Baku's real effect is end-of-game from the deck; if revealed on board he is just a body.
            pass
        elif e == "r_martyr":
            # Martyr: at the end of the game, move to the location where you are losing by the most
            # and try to win it (simplified via end_game pending that equalizes)
            self.agendar("end_game", "martyr_end", player=p, card=c, lane=i)
        elif e == "r_medusa":
            if i == 1:
                c.bonus += 3
        elif e == "r_thanos":
            # Stones are added at Game Start; body on board is just power.
            pass
        elif e == "r_stone_space":
            livres = [j for j in range(3) if j != i and self.cabe(j, p)]
            if livres and c in self.frentes[i].cartas[p]:
                self.mover(c, i, self.rng.choice(livres), p)
        elif e == "r_stone_time":
            eu.extra += 1
        elif e == "r_stone_power":
            # Ongoing handled via forca/ativo if needed; give flat +2 as ongoing-like
            c.bonus += 2
        elif e == "r_stone_reality":
            usados = {f.nome for f in self.frentes}
            opts = [n for n in FRENTES if n not in usados]
            if opts:
                nome = self.rng.choice(opts)
                self.reescrever(i, nome, *FRENTES[nome])
        elif e == "r_stone_soul":
            eu.comprar(rival_deck=self.lados[q].deck)
        elif e == "r_stone_mind" and eu.mao:
            alvo = self.rng.choice(eu.mao)
            alvo.efeito, alvo.texto = c.efeito, c.texto

        elif e == "r_limpa":
            # Killmonger: Destroy ALL 1-Cost cards (all locations, both sides)
            for j in range(3):
                for lado in (0, 1):
                    for x in list(self.frentes[j].cartas[lado]):
                        if x is not c and x.custo == 1:
                            self.destruir(x, j, lado)

    def tem_agatha(self, p: int) -> bool:
        """True if Agatha controls this side (card on board or flag)."""
        if self._agatha_control[p]:
            return True
        for f in self.frentes:
            if any(c.efeito == "r_agatha" and not c.silenciado for c in f.cartas[p]):
                return True
        return False


def _tok(nome, custo=1, forca=1):
    return Carta(nome, dict(nome=nome, custo=custo, forca=forca, efeito="", texto="Token.", criada=True))


def _ex_draw_cost(lado, custo):
    for x in list(lado.deck):
        if x.custo == custo and len(lado.mao) < 7:
            lado.deck.remove(x)
            lado.mao.append(x)
            return x
    return None


# ---------- text-driven layer for cards without hand-written code ----------
_NV_PREFIXOS = ("r_", "c_", "f_", "d_", "a_", "cresce_", "desc_")
_NV_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_NV_CACHE_REGRAS = {}
# Effect ids that the hand-written engine already implements. Any other id is
# interpreted from the card text. Add the id here when you code a new effect.
_NV_KNOWN = frozenset("""
    c_ajax c_back c_bluemarvel c_bonus c_cala c_cap
    c_cerebro c_cheia c_collector c_cosmo c_crossbones c_cull
    c_darkhawk c_dazzler c_death c_dobra_bonus c_dobra_frente c_domino
    c_doombot2099 c_doomwitch c_ebony c_ebony_blade_trigger c_elsa c_espia
    c_espia_ambos c_espia_rival c_front c_galacta c_giganto c_goose
    c_gorr c_imune c_infinaut c_invis c_invisible_woman c_knull
    c_kraven c_lizard c_lock c_luke c_miles c_mockingbird
    c_msmarvel c_onslaught c_patriot c_protege c_punisher c_quicksilver
    c_ravonna c_redskull c_ronan c_sasquatch c_sera c_shehulk
    c_skaar c_sozinha c_starbrand c_stature c_strongguy c_superskrull
    c_titania c_tribunal c_typhoid c_vizinha c_wong c_wong1
    cresce_desc cresce_morte d_ben d_bucky d_deadpool d_dobra
    d_energia d_nimrod d_wolverine d_x23 desc_volta f_adamwarlock
    f_attuma f_cresce f_energia f_frente f_kitty f_makkari
    f_mf f_sunspot f_team m_forte movel r_absorbing
    r_adamantium r_agatha r_agony r_annihilus r_area r_atrai
    r_beast r_blob r_carnage r_cassandra r_chamas r_cloak
    r_clone r_compra r_compra2 r_copia r_copycat r_dar
    r_deck_lane r_descarta r_destroy_self r_devora r_devora1 r_disc_self
    r_discard_enemy r_discard_even r_discard_high r_discard_odd r_dobra_self r_doom
    r_ebony_blade r_electro r_empurra r_enchantress r_energia r_enfraquece
    r_falcon r_fastball r_filhotes r_flames r_forja r_frente
    r_galactus r_gilgamesh r_hawkeye r_heimdall r_hela r_herbie
    r_highevo r_iceman r_inversion r_ironlad r_jj r_jugg
    r_kang r_kill_left r_kill_right r_kill_sides r_kill_two r_korg
    r_leech r_limpa r_lockjaw r_loki r_magik r_mao
    r_martyr r_mata_forte r_mata_fraca r_matilha r_mbaku r_medusa
    r_mordo r_morph r_mortos r_mystique r_negative r_odin
    r_praga r_prodigy r_puxa r_revive r_rewrite r_rhino
    r_rockslide r_rogue r_rouba r_sandman r_sentry r_sersi
    r_shadowking r_shang r_shuri r_silence r_spectrum r_spiderman
    r_squirrel r_steal_text r_stone_mind r_stone_power r_stone_reality r_stone_soul
    r_stone_space r_stone_time r_storm r_supergiant r_switch r_symbiote
    r_taskmaster r_thanos r_tiger r_todas r_todas3 r_toxin
    r_turn7 r_ultron r_valkyrie r_viper r_wave r_zabu
    r_zola
""".split())


def _nv_novo(c):
    """True when the card's effect id is not coded in the base engine."""
    e = getattr(c, "efeito", "") or ""
    if _NV_KNOWN is None or not e or e in _NV_KNOWN:
        return False
    return e.startswith(_NV_PREFIXOS)


def _nv_n(tok, padrao=1):
    tok = (tok or "").lower()
    if tok.isdigit():
        return int(tok)
    return _NV_NUM.get(tok, padrao)


def _nv_corpo(texto):
    t = texto or ""
    if ":" in t[:48]:
        t = t.split(":", 1)[1]
    return t.strip()


def _nv_log(self, msg):
    try:
        self.log_turnos.append("[nv] " + msg)
    except Exception:
        pass


def _nv_lanes_vivas(self):
    return [j for j in range(3) if self.frentes[j].tipo != "destruida"]


def _nv_todas(self):
    out = []
    for j, f in enumerate(self.frentes):
        if f.tipo == "destruida":
            continue
        for s in (0, 1):
            for x in f.cartas[s]:
                out.append((x, j, s))
    return out


def _nv_acha(self, c):
    for j, f in enumerate(self.frentes):
        for s in (0, 1):
            if c in f.cartas[s]:
                return j, s
    return None, None


def _nv_catalogo_por_nome(nome):
    n = (nome or "").strip().lower()
    for k in CATALOGO:
        if k.lower() == n:
            return k
    return None


def _nv_cond(self, c, i, p, cond):
    q = 1 - p
    cond = cond.lower()
    try:
        aqui = self.frentes[i].cartas[p]
        if "winning" in cond:
            return self.total(i, p) > self.total(i, q)
        if "losing" in cond:
            return self.total(i, p) < self.total(i, q)
        if "only card" in cond or "alone" in cond or "no other cards" in cond or "no other card" in cond:
            return len(aqui) <= 1
        if "hand is empty" in cond or "no cards in your hand" in cond or "empty hand" in cond:
            return not self.lados[p].mao
        if "no cards here" in cond or "no card here" in cond:
            return not aqui
        if "opponent has more" in cond or "more cards here" in cond:
            return len(self.frentes[i].cartas[q]) > len(aqui)
        m = _re.search(r"(?:turn|turns?) (\d)", cond)
        if m and ("after" in cond or "on" in cond):
            return self.turno >= int(m.group(1))
        m = _re.search(r"(\d+) or more cards", cond)
        if m:
            return len(aqui) >= int(m.group(1))
    except Exception:
        return True
    return True


def _nv_alvos(self, c, i, p, sl):
    """Resolve targets named in a sentence. Returns [(card, lane|None, side)]. lane None = in hand."""
    q = 1 - p
    inimigo = ("enemy" in sl or "enemies" in sl or "opponent's card" in sl or "opposing" in sl)
    if "this card" in sl or " itself" in sl:
        j, s = _nv_acha(self, c)
        if j is not None:
            return [(c, j, s)]
        return []
    if "in your hand" in sl or "from your hand" in sl or "your hand" in sl:
        cand = [(x, None, p) for x in self.lados[p].mao]
    elif "opponent's hand" in sl or "enemy hand" in sl:
        cand = [(x, None, q) for x in self.lados[q].mao]
    else:
        lanes = []
        if "other location" in sl or "elsewhere" in sl or "another location" in sl:
            lanes = [j for j in _nv_lanes_vivas(self) if j != i]
        elif "each location" in sl or "all locations" in sl or "every location" in sl:
            lanes = _nv_lanes_vivas(self)
        else:
            lanes = [i]
        lados = []
        if inimigo and "your" not in sl.split("enem")[0][-12:]:
            lados = [q]
        elif "all cards" in sl or "each card" in sl or "every card" in sl or "all other cards" in sl or "ALL" in sl:
            lados = [p, q]
        elif "ally" in sl or "allies" in sl or "your" in sl:
            lados = [p]
        else:
            lados = [p, q]
        cand = [(x, j, s) for j in lanes for s in lados for x in self.frentes[j].cartas[s]]
    if "other" in sl:
        cand = [t for t in cand if t[0] is not c]
    if not cand:
        return []
    cand = [t for t in cand if t[0] is not None]
    pot = lambda t: (t[0].base + t[0].bonus)
    if "random" in sl:
        return [self.rng.choice(cand)]
    if "lowest" in sl or "weakest" in sl:
        m = min(pot(t) for t in cand)
        return [t for t in cand if pot(t) == m]
    if "highest" in sl or "strongest" in sl:
        m = max(pot(t) for t in cand)
        return [t for t in cand if pot(t) == m]
    if _re.search(r"\b(each|all|every)\b", sl) or _re.search(r"\bcards\b|\ballies\b|\benemies\b", sl):
        return cand
    return [self.rng.choice(cand)]


def _nv_sing(nome):
    nome = (nome or "").strip()
    if _nv_catalogo_por_nome(nome):
        return nome
    low = nome.lower()
    if low.endswith("ies") and len(low) > 4:
        return nome[:-3] + "y"
    if low.endswith("s") and not low.endswith("ss") and len(low) > 3:
        return nome[:-1]
    return nome


def _nv_add_mao(self, nome_txt, c, p, n=1, texto_frase=""):
    """Add n cards described by nome_txt to side p's hand."""
    nome_txt = (nome_txt or "").strip()
    low = nome_txt.lower()
    for _ in range(max(1, min(n, 7))):
        novo = None
        if "copy" in low or "copies" in low:
            novo = Carta(c.nome, dict(nome=c.nome, custo=c.custo, forca=c.base, efeito=c.efeito,
                                      texto=c.texto, criada=True))
        else:
            m = _re.search(r"(\d+)-cost", low)
            if "random" in low or not _re.search(r"[a-z]", low.replace("cost", "").replace("card", "")):
                pool = [k for k, d in CATALOGO.items() if not m or d["custo"] == int(m.group(1))]
                m2 = _re.search(r"(\d+)\+? ?power", low)
                if pool:
                    novo = Carta(self.rng.choice(pool))
            else:
                limpo = _re.sub(r"\b(random|cards?|of|the|a|an)\b", " ", nome_txt, flags=_re.I).strip(" ,.")
                cat = _nv_catalogo_por_nome(limpo) or _nv_catalogo_por_nome(nome_txt)
                if cat:
                    novo = Carta(cat)
                    novo.criada = True
                else:
                    pw = _re.search(r"(\d+)-power", low)
                    ct = _re.search(r"(\d+)-cost", low)
                    nm = _nv_sing(limpo.title()) if limpo else "Token"
                    novo = _tok(nm, int(ct.group(1)) if ct else 1, int(pw.group(1)) if pw else 1)
        if novo is not None:
            self.add_to_hand(novo, p)


def _nv_frase(self, c, i, p, s, ctx=None):
    """Interpret one sentence of card text. ctx: dict with optional 'lane' override."""
    q = 1 - p
    eu = self.lados[p]
    sl = s.strip().rstrip(".").lower()
    if not sl:
        return
    m = _re.match(r"(?:if|when|while) ([^,:]+)[,:]\s*(.*)", sl)
    if m and m.group(1).strip() and not sl.startswith("when this"):
        if not _nv_cond(self, c, i, p, m.group(1)):
            return
        sl = m.group(2)
    # ---- draw
    for m in _re.finditer(r"\bdraws?\s+(?:(a|an|one|two|three|four|five|\d+)\s+)?(?:(\d)-cost\s+)?cards?", sl):
        n = _nv_n(m.group(1))
        pre = sl[:m.start()]
        quem = [p]
        if "each player" in pre or "both players" in pre or "all players" in pre:
            quem = [p, q]
        elif "opponent" in pre or "enemy" in pre:
            quem = [q]
        for w in quem:
            for _ in range(n):
                if m.group(2):
                    _ex_draw_cost(self.lados[w], int(m.group(2)))
                else:
                    self.lados[w].comprar()
    # ---- add to hand
    for m in _re.finditer(r"\badds?\s+(?:(a|an|one|two|three|four|five|\d+)\s+)?(.+?)\s+to\s+(your|each player's|all players'|your opponent's|the opponent's|their)\s+hand", sl):
        n = _nv_n(m.group(1))
        quem = {"your": [p], "each player's": [p, q], "all players'": [p, q]}.get(m.group(3), [q])
        for w in quem:
            _nv_add_mao(self, m.group(2), c, w, n)
    # ---- add to board
    for m in _re.finditer(r"\badds?\s+(?:(a|an|one|two|three|four|five|\d+)\s+)?(.+?)\s+(here|to each location|to another location|to a random location|at each location|to every location)(?:\s+for each player|\s+on each side)?", sl):
        if " hand" in m.group(2):
            continue
        n = _nv_n(m.group(1))
        lane_txt = m.group(3)
        if lane_txt == "here":
            lanes = [ctx.get("lane", i) if ctx else i]
        elif "another" in lane_txt:
            lanes = [self.rng.choice([j for j in _nv_lanes_vivas(self) if j != i] or [i])]
        elif "random" in lane_txt:
            lanes = [self.rng.choice(_nv_lanes_vivas(self))]
        else:
            lanes = _nv_lanes_vivas(self)
        lados = [p, q] if ("each side" in sl or "each player" in sl or "both" in sl) else [p]
        if "enemy side" in sl or "opponent's side" in sl:
            lados = [q]
        nome_txt = m.group(2)
        low = nome_txt.lower()
        cat = _nv_catalogo_por_nome(_re.sub(r"\b(random|cards?|copies of|copy of|a|an|the)\b", " ", nome_txt, flags=_re.I).strip(" ,."))
        pw = _re.search(r"(\d+)-power", low)
        ct = _re.search(r"(\d+)-cost", low)
        for j in lanes:
            for w in lados:
                for _ in range(max(1, min(n, 4))):
                    if "copy" in low or "copies" in low:
                        self.criar(c.nome, c.base, w, j, efeito=c.efeito, texto=c.texto, custo=c.custo)
                    elif "random" in low and not cat:
                        pool = [k for k, d in CATALOGO.items() if not ct or d["custo"] == int(ct.group(1))]
                        if pool:
                            self.colocar(Carta(self.rng.choice(pool)), w, j)
                    elif cat:
                        self.colocar(Carta(cat), w, j)
                    else:
                        nm = _nv_sing(_re.sub(r"\b(random|cards?|a|an)\b", " ", nome_txt, flags=_re.I).strip(" ,.").title()) or "Token"
                        self.criar(nm, int(pw.group(1)) if pw else 1, w, j, custo=int(ct.group(1)) if ct else 1)
    # ---- power changes
    for m in _re.finditer(r"([+-])\s?(\d+)\s+power", sl):
        n = int(m.group(2)) * (1 if m.group(1) == "+" else -1)
        pre = sl[:m.start()]
        if _re.search(r"\b(afflict|give|gives|grant|get|gets|has|have)\b", pre) or _re.search(r"\bgains?\b", pre) or True:
            alvos = _nv_alvos(self, c, i, p, pre if pre.strip() else "this card")
            if not _re.search(r"\b(give|gives|afflict|grant|steal)\b", pre) and "this card" not in pre and \
                    _re.search(r"\b(gain|gains|get|gets)\b", pre) and "your" not in pre and "cards" not in pre:
                j0, s0 = _nv_acha(self, c)
                alvos = [(c, j0, s0)] if j0 is not None else []
            if _re.search(r"\bafflict\b", pre) and "enem" not in pre and "your" not in pre:
                alvos = _nv_alvos(self, c, i, p, "an enemy card here")
            for x, j, s in alvos:
                if n > 0:
                    self._empoderar(x, n, s)
                else:
                    self.enfraquecer(x, -n)
    # ---- energy
    for m in _re.finditer(r"\+(\d+)\s+(max(?:imum)? )?energy", sl):
        n = int(m.group(1))
        quem = [p, q] if ("each player" in sl or "all players" in sl or "both players" in sl) else [p]
        for w in quem:
            if m.group(2):
                self.lados[w].max_bonus += n
            else:
                self.lados[w].extra += n
    # ---- destroy
    m = _re.search(r"\bdestroy\s+(.*)", sl)
    if m:
        txt = m.group(1)
        if txt.startswith(("your hand", "the top card", "the bottom")):
            pass
        else:
            alvos = _nv_alvos(self, c, i, p, txt)
            for x, j, s in alvos:
                if j is not None:
                    self.destruir(x, j, s)
    # ---- move
    m = _re.search(r"\bmoves?\s+(.*?)\s+to\s+(.*)", sl) or _re.search(r"\bmoves?\s+(this card|it)\b", sl)
    if m:
        alvo_txt = m.group(1) if m.lastindex and m.lastindex >= 1 else "this card"
        alvos = _nv_alvos(self, c, i, p, alvo_txt)
        for x, j, s in alvos:
            if j is None:
                continue
            livres = [k for k in _nv_lanes_vivas(self) if k != j and self.cabe(k, s)]
            if livres:
                self.mover(x, j, self.rng.choice(livres), s)
    # ---- discard
    m = _re.search(r"\bdiscards?\s+(your hand|a card|an? [a-z-]+ card|\d+ cards|two cards|one card|a random card)?", sl)
    if m and "when discarded" not in sl and "if discarded" not in sl:
        txt = m.group(1) or "a card"
        quem = [q] if ("opponent" in sl[:m.start()] or "enemy" in sl[:m.start()]) else \
            ([p, q] if ("each player" in sl or "both" in sl) else [p])
        for w in quem:
            n = len(self.lados[w].mao) if "your hand" in txt else _nv_n(txt.split()[0] if txt.split() else "a")
            for _ in range(n):
                self.descartar(w)
    # ---- return to hand
    m = _re.search(r"\breturns?\s+(.*?)\s+to\s+(?:your |its owner's |their |the owner's )?hand", sl)
    if m:
        for x, j, s in _nv_alvos(self, c, i, p, m.group(1) or "this card"):
            if j is not None and x in self.frentes[j].cartas[s]:
                self.frentes[j].cartas[s].remove(x)
                x.bonus = 0
                self.add_to_hand(x, s)
    # ---- double / set power
    m = _re.search(r"\bdoubles?\s+(.*?)power", sl)
    if m:
        txt = m.group(1) or "this card"
        for x, j, s in _nv_alvos(self, c, i, p, txt if txt.strip() else "this card"):
            if j is not None:
                x.bonus += max(0, self.forca(x, j, s))
    m = _re.search(r"\bset\s+(.*?)power\s+to\s+(\d+)", sl)
    if m:
        for x, j, s in _nv_alvos(self, c, i, p, m.group(1) or "this card"):
            if j is not None:
                x.bonus = int(m.group(2)) - x.base
    # ---- shuffle into deck
    m = _re.search(r"\bshuffles?\s+(?:(a|an|one|two|three|four|five|\d+)\s+)?(.+?)\s+into\s+(your|each|the|their|your opponent's)\s*(?:player's )?(?:opponent's )?deck", sl)
    if m:
        n = _nv_n(m.group(1))
        quem = [q] if "opponent" in m.group(3) else ([p, q] if m.group(3) == "each" else [p])
        nm = _re.sub(r"\b(cards?|copies of|copy of|a|an)\b", " ", m.group(2)).strip(" ,.").title() or "Rock"
        for w in quem:
            for _ in range(min(n, 6)):
                if "copy" in m.group(2) or "this card" in m.group(2):
                    novo = Carta(c.nome, dict(nome=c.nome, custo=c.custo, forca=c.base, efeito=c.efeito,
                                              texto=c.texto, criada=True))
                else:
                    cat = _nv_catalogo_por_nome(nm.rstrip("s")) or _nv_catalogo_por_nome(nm)
                    novo = Carta(cat) if cat else _tok(nm.rstrip("s"), 1, 1)
                d = self.lados[w].deck
                d.insert(self.rng.randrange(len(d) + 1), novo)
    # ---- copy this card to another location
    m = _re.search(r"\b(?:copy|duplicate)\s+(?:this card|it)\s+(?:to|at)\s+(?:another|a random)\s+location", sl)
    if m:
        outros = [k for k in _nv_lanes_vivas(self) if k != i and self.cabe(k, p)]
        if outros:
            self.criar(c.nome, c.base + c.bonus, p, self.rng.choice(outros), efeito=c.efeito, texto=c.texto, custo=c.custo)


def _nv_acao(self, c, i, p, texto, ctx=None):
    corpo = _nv_corpo(texto)
    frases = [f for f in _re.split(r"(?<=[.!])\s+", corpo) if f.strip()]
    for fr in frases:
        try:
            _nv_frase(self, c, i, p, fr, ctx)
        except Exception as ex:
            _nv_log(self, f"acao '{c.nome}': {ex!r}")


def _nv_regras(c):
    chave = (c.efeito, c.texto)
    if chave in _NV_CACHE_REGRAS:
        return _NV_CACHE_REGRAS[chave]
    regras = []
    corpo = _nv_corpo(c.texto).lower()
    for fr in _re.split(r"(?<=[.!])\s+", corpo):
        for m in _re.finditer(r"([+-])\s?(\d+)\s+power", fr):
            n = int(m.group(2)) * (1 if m.group(1) == "+" else -1)
            pre = fr[:m.start()]
            pos = fr[m.end():]
            if "enem" in pre or "opponent" in pre:
                quem = "inimigos"
            elif "other location" in fr or "elsewhere" in fr:
                quem = "outras_lanes"
            elif "adjacent" in pre:
                quem = "adjacente"
            elif "other cards here" in pre or "other allies" in pre or "your other cards here" in pre or "other cards" in pre:
                quem = "outras_aqui"
            elif "your cards here" in pre or "allies here" in pre or "ally here" in pre:
                quem = "aliadas_aqui"
            elif "your cards" in pre or "allies" in pre:
                quem = "aliadas_todas"
            elif "cards here" in pre or "all cards" in pre:
                quem = "todas_aqui"
            else:
                quem = "self"
            per = None
            pm = _re.search(r"for each ([^.,]*)", fr)
            if pm:
                per = pm.group(1)
            cond = None
            cm = _re.search(r"\b(?:if|while|when)\s+([^,.]*)", fr)
            if cm:
                cond = cm.group(1)
            regras.append(dict(quem=quem, n=n, per=per, cond=cond))
        m = _re.search(r"cost[s]?\s+(\d+)\s+(less|more)", fr)
        if m:
            regras.append(dict(quem="custo_" + ("inimigo" if ("enem" in fr or "opponent" in fr) else "meu"),
                               n=int(m.group(1)) * (-1 if m.group(2) == "less" else 1), per=None, cond=None))
    _NV_CACHE_REGRAS[chave] = regras
    return regras


def _nv_contagem(self, per, src, j, ps):
    per = per.lower()
    lado = self.lados[ps]
    f = self.frentes[j]
    try:
        if "in your hand" in per:
            return len(lado.mao)
        if "enemy" in per or "opponent" in per:
            return len(f.cartas[1 - ps])
        if "other card" in per or "other ally" in per:
            return max(0, len(f.cartas[ps]) - 1)
        if "card here" in per or "ally here" in per or "cards here" in per:
            return len(f.cartas[ps])
        if "discard" in per:
            return len(self._discarded_this_game[ps])
        if "destroyed" in per:
            return len(self._destroyed_this_game[ps])
        if "played" in per:
            return len(self._played_this_game[ps])
        if "moved" in per:
            return len(self._moved_this_game[ps])
        if "created" in per:
            return len(self._created_this_game[ps])
    except Exception:
        return 1
    return 1


def _nv_forca(self, c, i, p, v):
    if getattr(self, "_nv_em_forca", 0) > 0:
        return v
    self._nv_em_forca = 1
    try:
        t = self.tipo(i)
        if t in ("islesil", "deepspace"):
            return v
        mult = 2 if t == "onslaught_cit" else 1
        if self.tem(i, 1 - p, "c_cala"):
            return v
        for src, j, ps in _nv_todas(self):
            if not _nv_novo(src) or not src.efeito.startswith("c_") or getattr(src, "silenciado", False):
                continue
            if self.tipo(j) in ("islesil", "deepspace"):
                continue
            mj = 2 if self.tipo(j) == "onslaught_cit" else 1
            for r in _nv_regras(src):
                q = r["quem"]
                if q.startswith("custo_"):
                    continue
                ok = False
                if q == "self":
                    ok = src is c
                elif q == "outras_aqui":
                    ok = j == i and ps == p and src is not c
                elif q == "aliadas_aqui":
                    ok = j == i and ps == p
                elif q == "todas_aqui":
                    ok = j == i
                elif q == "inimigos":
                    ok = j == i and ps != p
                elif q == "outras_lanes":
                    ok = ps == p and j != i
                elif q == "aliadas_todas":
                    ok = ps == p
                elif q == "adjacente":
                    ok = ps == p and abs(j - i) == 1
                if not ok:
                    continue
                if r["cond"] and not _nv_cond_forca(self, src, j, ps, r["cond"]):
                    continue
                n = r["n"] * mj
                if r["per"]:
                    n *= _nv_contagem(self, r["per"], src, j, ps)
                v += n
    except Exception as ex:
        _nv_log(self, f"forca: {ex!r}")
    finally:
        self._nv_em_forca = 0
    return v


def _nv_cond_forca(self, src, j, ps, cond):
    cond = cond.lower()
    try:
        f = self.frentes[j]
        if "only card" in cond or "alone" in cond or "no other cards" in cond:
            return len(f.cartas[ps]) <= 1
        if "front" in cond:
            return self.is_front(src, j, ps)
        if "back" in cond:
            return self.is_back(src, j, ps)
        if "hand is empty" in cond or "no cards in your hand" in cond or "empty hand" in cond:
            return not self.lados[ps].mao
        if "winning" in cond or "losing" in cond:
            return False
        m = _re.search(r"turn (\d)", cond)
        if m:
            return self.turno >= int(m.group(1))
    except Exception:
        return True
    return True


def _nv_custo_c(self, c, p, custo):
    try:
        for src, j, ps in _nv_todas(self):
            if not _nv_novo(src) or not src.efeito.startswith("c_") or getattr(src, "silenciado", False):
                continue
            for r in _nv_regras(src):
                if r["quem"] == "custo_meu" and ps == p:
                    custo += r["n"]
                elif r["quem"] == "custo_inimigo" and ps != p:
                    custo += r["n"]
    except Exception:
        pass
    return max(0, custo)


# ---------------- growth (cresce_) ----------------
def _nv_cresce(self, evento, p=None, lane=None):
    try:
        for x, j, s in _nv_todas(self):
            if not x.efeito.startswith("cresce_") or not _nv_novo(x) or getattr(x, "silenciado", False):
                continue
            t = (x.texto or "").lower()
            m = _re.search(r"\+(\d+)\s+power", t)
            n = int(m.group(1)) if m else 1
            evs = set()
            if _re.search(r"you play|you've played|is played|after you play|when you play", t):
                evs.add("play")
            if "destroyed" in t or "dies" in t:
                evs.add("destroy")
            if "discard" in t:
                evs.add("discard")
            if _re.search(r"\bmove", t):
                evs.add("move")
            if _re.search(r"end of turn|each turn|every turn", t):
                evs.add("eot")
            if not evs:
                evs.add("eot")
            if evento not in evs:
                continue
            if evento == "play":
                if p is not None and s != p:
                    continue
                if " here" in t and lane is not None and lane != j:
                    continue
            if evento in ("discard", "destroy", "move") and p is not None and "enemy" not in t and "opponent" not in t and s != p:
                continue
            self._empoderar(x, n, s)
    except Exception as ex:
        _nv_log(self, f"cresce {evento}: {ex!r}")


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


def _nv_fim_turno_cartas(self):
    """Run text-driven End of Turn cards and growth effects."""
    # f_ cards (End of Turn)
    for x, j, s in list(_nv_todas(self)):
        if x.efeito.startswith("f_") and _nv_novo(x) and not getattr(x, "silenciado", False):
            if self.tipo(j) in ("islesil", "deepspace"):
                continue
            if x in self.frentes[j].cartas[s]:
                _nv_acao(self, x, j, s, x.texto)
    _nv_cresce(self, "eot")


# ---------- Objective cards ----------
def _obj_eh_objetivo(c):
    """True se a carta tem texto Objective: e ainda não completou."""
    if c is None or getattr(c, "silenciado", False):
        return False
    if getattr(c, "objetivo_completo", False):
        return False
    txt = c.texto or ""
    return "Objective:" in txt or "Objective :" in txt


def _obj_parse_meta(texto):
    """Extrai (meta, progresso_inicial) do sufixo (a/b) no texto."""
    m = _re_obj.search(r"\((\d+)\s*/\s*(\d+)\)\s*$", (texto or "").strip())
    if m:
        return int(m.group(2)), int(m.group(1))
    return 1, 0


def _obj_init(c):
    """Inicializa atributos de progresso na carta."""
    if getattr(c, "_obj_init_ok", False):
        return
    meta, ini = _obj_parse_meta(c.texto or "")
    c.objetivo_meta = meta
    if not hasattr(c, "objetivo_progresso"):
        # Wolverine etc. may ship with (4/6) in printed text — use as start only if >0
        c.objetivo_progresso = 0
    c.objetivo_completo = False
    c._obj_init_ok = True
    c._obj_energia_streak = 0
    c._obj_lane_marcada = None


def _obj_cartas_objetivo(self, p=None):
    """Todas as cartas em jogo (e mão, se fizer sentido) com Objective ativo."""
    out = []
    for i in range(3):
        for lado in (0, 1):
            if p is not None and lado != p:
                continue
            for c in list(self.frentes[i].cartas[lado]):
                if _obj_eh_objetivo(c):
                    _obj_init(c)
                    out.append((c, i, lado))
    return out


def _obj_aliados(self, p, excluir=None):
    for i in range(3):
        for x in self.frentes[i].cartas[p]:
            if excluir is not None and x is excluir:
                continue
            yield x, i


def _obj_contar_condicao(self, c, i, p):
    """
    Avalia o progresso atual (0..meta) conforme o texto da carta.
    Retorna inteiro >= 0.
    """
    _obj_init(c)
    nome = c.nome or ""
    txt = (c.texto or "")
    low = txt.lower()
    meta = c.objetivo_meta

    # --- Archangel: allies destroyed (event counter stored on card) ---
    if "allies are destroyed" in low:
        return min(meta, int(getattr(c, "objetivo_progresso", 0)))

    # --- Caliban: have N allies that are 4-Cost or more ---
    if "allies that are 4-cost" in low or "4-cost or more" in low:
        n = sum(1 for x, _ in _obj_aliados(self, p, c) if getattr(x, "custo", 0) >= 4)
        return min(meta, n)

    # --- En Sabah Nur: full front row at each location (slots 0 and 1 filled) ---
    # Text says (0/6): 3 locations * 2 front slots = 6
    if "full front row" in low:
        n = 0
        for j in range(3):
            lista = self.frentes[j].cartas[p]
            # front row = indices 0 and 1
            if len(lista) >= 1:
                n += 1
            if len(lista) >= 2:
                n += 1
        return min(meta, n)

    # --- Gambit Horseman: total cost of created cards played ---
    if "created cards" in low:
        return min(meta, int(getattr(c, "objetivo_progresso", 0)))

    # --- Juggernaut Horseman: different powers among other cards ---
    if "different powers" in low:
        poderes = set()
        for x, j in _obj_aliados(self, p, c):
            try:
                poderes.add(self.forca(x, j, p))
            except Exception:
                poderes.add(x.base + x.bonus)
        return min(meta, len(poderes))

    # --- Polaris: cards afflicted with -5 Power (bonus <= -5) ---
    if "afflicted with -5" in low or "afflicted with -5 power" in low:
        n = 0
        for j in range(3):
            for lado in (0, 1):
                for x in self.frentes[j].cartas[lado]:
                    if getattr(x, "bonus", 0) <= -5:
                        n += 1
        return min(meta, n)

    # --- Selene: allies with no abilities ---
    if "no abilities" in low:
        n = 0
        for x, _ in _obj_aliados(self, p, c):
            ef = (x.efeito or "").strip()
            tx = (x.texto or "").strip()
            if not ef and not tx:
                n += 1
            elif not ef and tx in ("", "Ongoing: Continuing effect."):
                n += 1
            elif ef == "" and not tx:
                n += 1
            elif not ef:
                # no effect key and no meaningful ability words
                if not any(w in tx.lower() for w in ("on reveal", "ongoing", "activate", "objective", "when ")):
                    n += 1
        return min(meta, n)

    # --- Storm Horseman: turns ending with unspent energy (event) ---
    if "unspent energy" in low:
        return min(meta, int(getattr(c, "objetivo_progresso", 0)))

    # --- Stryfe: On Reveal cards played (event) ---
    if "on reveal cards" in low or "play 3 on reveal" in low:
        return min(meta, int(getattr(c, "objetivo_progresso", 0)))

    # --- Vampire Deacon Frost: cards that stole Power ---
    if "stolen power" in low:
        n = 0
        for x, _ in _obj_aliados(self, p, c):
            if getattr(x, "_obj_roubou_poder", False) or getattr(x, "bonus", 0) > 0 and "steal" in (x.texto or "").lower():
                n += 1
            if getattr(x, "_roubou_poder", False):
                n += 1
        # also count stored progress events
        return min(meta, max(n, int(getattr(c, "objetivo_progresso", 0))))

    # --- Wolverine Horseman: this has 6 or more Power ---
    if "this has 6 or more power" in low or "this has 6 or more" in low:
        try:
            poder = self.forca(c, i, p)
        except Exception:
            poder = c.base + c.bonus
        # map power into progress: min(poder, meta) so 6 power fills (0/6)
        return min(meta, max(0, poder))

    # --- Punisher War Machine: win marked location ---
    if "win that location" in low or "mark one of your empty" in low:
        lane = getattr(c, "_obj_lane_marcada", None)
        if lane is None:
            return 0
        try:
            return 1 if self.total(lane, p) > self.total(lane, 1 - p) else 0
        except Exception:
            return 0

    # --- Sinister Six style: EVIL cards played ---
    if "evil" in low and "merge" in low:
        return min(meta, int(getattr(c, "objetivo_progresso", 0)))

    # fallback: use stored event progress
    return min(meta, int(getattr(c, "objetivo_progresso", 0)))


def _obj_executar_recompensa(self, c, i, p):
    """Executa o efeito de recompensa descrito após a condição no texto."""
    nome = c.nome or ""
    txt = (c.texto or "")
    low = txt.lower()
    q = 1 - p

    try:
        # Archangel: Resurrect one here with +5 Power
        if "resurrect" in low:
            mortas = list(getattr(self.lados[p], "mortas", []) or [])
            if mortas and self.cabe(i, p):
                alvo = mortas.pop()
                self.lados[p].mortas = mortas
                alvo.bonus = getattr(alvo, "bonus", 0) + 5
                self.colocar(alvo, p, i)
            return

        # Caliban: Afflict the highest-Cost enemy with -6 Power
        if "afflict the highest-cost enemy" in low:
            rivais = []
            for j in range(3):
                for x in self.frentes[j].cartas[q]:
                    rivais.append((x, j))
            if rivais:
                alvo, j = max(rivais, key=lambda t: (t[0].custo, self.forca(t[0], t[1], q)))
                alvo.bonus = getattr(alvo, "bonus", 0) - 6
            return

        # En Sabah Nur: Transform into Apocalypse (Celestials' Chosen not in catalog → Apocalypse)
        if "transform into apocalypse" in low:
            from cartas import CATALOGO as _CAT
            base = _CAT.get("Apocalypse", {"nome": "Apocalypse", "custo": 6, "forca": 10,
                                           "efeito": "desc_volta", "texto": ""})
            c.nome = "Apocalypse, Celestials' Chosen"
            c.base = base.get("forca", 10)
            c.custo = base.get("custo", 6)
            c.efeito = base.get("efeito", "")
            c.texto = base.get("texto", "") or "Transformed from En Sabah Nur."
            c.bonus = getattr(c, "bonus", 0)
            c.objetivo_completo = True
            return

        # Gambit Horseman: Randomly destroy up to 3 total Cost of enemies
        if "randomly destroy up to 3 total cost" in low:
            rivais = [(x, j) for j in range(3) for x in list(self.frentes[j].cartas[q])]
            self.rng.shuffle(rivais)
            custo_rest = 3
            for x, j in rivais:
                if custo_rest <= 0:
                    break
                if x.custo <= custo_rest:
                    custo_rest -= x.custo
                    self.destruir(x, j, q)
            return

        # Juggernaut Horseman: +6 Power
        if "different powers" in low and "+6 power" in low:
            c.bonus = getattr(c, "bonus", 0) + 6
            return

        # Polaris: Put a card from your hand here
        if "put a card from your hand here" in low:
            mao = self.lados[p].mao
            if mao and self.cabe(i, p):
                carta = mao.pop(0)
                self.colocar(carta, p, i)
            return

        # Selene: Steal 5 Power from an enemy here
        if "steal 5 power" in low:
            rivais = list(self.frentes[i].cartas[q])
            if rivais:
                alvo = max(rivais, key=lambda x: self.forca(x, i, q))
                alvo.bonus = getattr(alvo, "bonus", 0) - 5
                c.bonus = getattr(c, "bonus", 0) + 5
                c._roubou_poder = True
            return

        # Storm: +2 Power to other cards here and in hand
        if "unspent energy" in low:
            for x in list(self.frentes[i].cartas[p]):
                if x is not c:
                    x.bonus = getattr(x, "bonus", 0) + 2
            for x in self.lados[p].mao:
                x.bonus = getattr(x, "bonus", 0) + 2
            return

        # Stryfe: Use the highest-Cost On Reveal in your hand
        if "highest-cost on reveal" in low:
            candidatos = [x for x in self.lados[p].mao
                          if (x.efeito or "").startswith("r_") or "on reveal" in (x.texto or "").lower()]
            if candidatos and self.cabe(i, p):
                alvo = max(candidatos, key=lambda x: x.custo)
                self.lados[p].mao.remove(alvo)
                if self.colocar(alvo, p, i):
                    try:
                        self.revelar(alvo, i, p)
                    except Exception:
                        pass
            return

        # Vampire Deacon Frost: Transform into Crimson Behemoth
        if "crimson behemoth" in low:
            c.nome = "Crimson Behemoth"
            c.base = 12
            c.custo = 5
            c.efeito = ""
            c.texto = "Transformed from Vampire Deacon Frost."
            c.bonus = getattr(c, "bonus", 0)
            c.objetivo_completo = True
            return

        # Wolverine Horseman: +4 Power to one card at each location
        if "each location" in low and "+4" in low:
            for j in range(3):
                aliados = list(self.frentes[j].cartas[p])
                if not aliados:
                    continue
                escolhido = self.rng.choice(aliados)
                escolhido.bonus = getattr(escolhido, "bonus", 0) + 4
            return

        # Punisher: +1 Max Energy
        if "max energy" in low:
            self.lados[p].extra = getattr(self.lados[p], "extra", 0) + 1
            return

        # Sinister Six: merge EVIL into this (simplified: +2 power per progress)
        if "merge them into this" in low:
            c.bonus = getattr(c, "bonus", 0) + 2 * int(getattr(c, "objetivo_progresso", 0))
            return

        # Generic fallback: +2 Power
        c.bonus = getattr(c, "bonus", 0) + 2
    except Exception as ex:
        try:
            self.log_turnos.append(f"obj reward {nome}: {ex!r}")
        except Exception:
            pass


def verificar_objetivo(carta: Carta, jogo: Any, jogador: int) -> bool:
    """
    Verifica e atualiza o Objective de `carta` para `jogador`.
    Retorna True se o objetivo foi completado neste check.
    """
    if not _obj_eh_objetivo(carta):
        return False
    _obj_init(carta)
    # localizar lane
    lane = 0
    for j in range(3):
        if carta in jogo.frentes[j].cartas[jogador]:
            lane = j
            break
    progresso = _obj_contar_condicao(jogo, carta, lane, jogador)
    carta.objetivo_progresso = progresso
    # Atualiza texto visual (não mexe no CATALOGO; só instância)
    meta = carta.objetivo_meta
    base_txt = carta.texto or ""
    base_txt = _re_obj.sub(r"\(\d+\s*/\s*\d+\)\s*$", "", base_txt).rstrip()
    carta.texto = f"{base_txt} ({progresso}/{meta})"
    if progresso >= meta and not carta.objetivo_completo:
        carta.objetivo_completo = True
        _obj_executar_recompensa(jogo, carta, lane, jogador)
        try:
            jogo.log_turnos.append(
                f"OBJECTIVE COMPLETE: {carta.nome} P{jogador} ({progresso}/{meta})"
            )
        except Exception:
            pass
        return True
    return False


def _obj_ao_destruir(self, c, i, p):
    """Incrementa contadores de Objective ligados a destruição de aliados."""
    try:
        # Archangel on same side: ally destroyed
        for carta, j, lado in _obj_cartas_objetivo(self, p):
            low = (carta.texto or "").lower()
            if "allies are destroyed" in low:
                carta.objetivo_progresso = int(getattr(carta, "objetivo_progresso", 0)) + 1
                verificar_objetivo(carta, self, lado)
        # also check other state-based objectives after board change
        for carta, j, lado in _obj_cartas_objetivo(self):
            verificar_objetivo(carta, self, lado)
    except Exception as ex:
        try:
            self.log_turnos.append(f"obj destruir: {ex!r}")
        except Exception:
            pass


def _obj_ao_jogar(self, c, i, p):
    """Eventos de jogada: On Reveal, created cards, EVIL, etc."""
    try:
        criada = bool(getattr(c, "criada", False))
        on_reveal = (c.efeito or "").startswith("r_") or "on reveal" in (c.texto or "").lower()
        evil = "evil" in (c.texto or "").lower() or getattr(c, "_evil", False)
        for carta, j, lado in _obj_cartas_objetivo(self, p):
            if lado != p:
                continue
            low = (carta.texto or "").lower()
            if "created cards" in low and criada:
                carta.objetivo_progresso = int(getattr(carta, "objetivo_progresso", 0)) + max(1, int(c.custo or 0))
            if ("on reveal cards" in low or "play 3 on reveal" in low) and on_reveal and carta is not c:
                carta.objetivo_progresso = int(getattr(carta, "objetivo_progresso", 0)) + 1
            if "evil" in low and (evil or "evil" in (c.nome or "").lower()):
                carta.objetivo_progresso = int(getattr(carta, "objetivo_progresso", 0)) + 1
            verificar_objetivo(carta, self, lado)
        # Punisher mark on draw handled separately; state checks
        for carta, j, lado in _obj_cartas_objetivo(self):
            verificar_objetivo(carta, self, lado)
    except Exception as ex:
        try:
            self.log_turnos.append(f"obj jogar: {ex!r}")
        except Exception:
            pass


def _obj_fim_turno(self, sobra):
    """Checagem de Objectives no fim do turno (inclui energia não gasta)."""
    try:
        for carta, j, lado in _obj_cartas_objetivo(self):
            low = (carta.texto or "").lower()
            if "unspent energy" in low:
                try:
                    resto = 0
                    if isinstance(sobra, (list, tuple)) and len(sobra) > lado:
                        resto = sobra[lado]
                    elif hasattr(self, "_energia_sobrante"):
                        resto = self._energia_sobrante[lado]
                    if resto and resto > 0:
                        carta.objetivo_progresso = int(getattr(carta, "objetivo_progresso", 0)) + 1
                except Exception:
                    pass
            verificar_objetivo(carta, self, lado)
    except Exception as ex:
        try:
            self.log_turnos.append(f"obj fim_turno: {ex!r}")
        except Exception:
            pass


def _obj_ao_comprar(self, p, cartas_novas):
    """Punisher War Machine: When drawn, mark one empty location."""
    try:
        for c in cartas_novas:
            if not _obj_eh_objetivo(c) and "Objective:" not in (c.texto or ""):
                continue
            if "mark one of your empty" not in (c.texto or "").lower():
                continue
            _obj_init(c)
            vazias = [j for j in range(3) if len(self.frentes[j].cartas[p]) == 0]
            if vazias:
                c._obj_lane_marcada = self.rng.choice(vazias)
    except Exception:
        pass


# --- Instalar ganchos no Jogo (após _nv_instalar) ---
def instalar_objetivos(Jogo: type) -> None:
    """Wrap Jogo with the Objective card hooks."""
    _ft = Jogo.fim_turno
    _des = Jogo.destruir
    _jog = Jogo.jogar
    _rev = Jogo.revelar

    def fim_turno(self, sobra):
        r = _ft(self, sobra)
        try:
            _obj_fim_turno(self, sobra)
        except Exception as ex:
            try:
                self.log_turnos.append(f"obj fim_turno wrap: {ex!r}")
            except Exception:
                pass
        return r

    def destruir(self, c, i, p):
        r = _des(self, c, i, p)
        if r:
            try:
                _obj_ao_destruir(self, c, i, p)
            except Exception as ex:
                try:
                    self.log_turnos.append(f"obj destruir wrap: {ex!r}")
                except Exception:
                    pass
        return r

    def jogar(self, c, i, p):
        r = _jog(self, c, i, p)
        if r is not False:
            try:
                _obj_ao_jogar(self, c, i, p)
            except Exception as ex:
                try:
                    self.log_turnos.append(f"obj jogar wrap: {ex!r}")
                except Exception:
                    pass
        return r

    def revelar(self, c, i, p):
        r = _rev(self, c, i, p)
        try:
            # após revelar, checar objectives de estado
            for carta, j, lado in _obj_cartas_objetivo(self):
                verificar_objetivo(carta, self, lado)
        except Exception:
            pass
        return r

    Jogo.fim_turno = fim_turno
    Jogo.destruir = destruir
    Jogo.jogar = jogar
    Jogo.revelar = revelar
    Jogo.verificar_objetivo = lambda self, carta, jogador: verificar_objetivo(carta, self, jogador)
