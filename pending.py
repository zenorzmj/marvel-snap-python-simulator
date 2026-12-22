"""Delayed triggers: scheduling and resolution (_executar_pending)."""
from __future__ import annotations

from typing import Any, Optional


class PendingMixin:
    """Deferred trigger queue used by Jogo."""

    def agendar(self, when: str, kind: str, player: Optional[int] = None, card: Any = None, lane: Optional[int] = None,
                data: Optional[dict] = None, turn: Optional[int] = None) -> None:
        """Schedule a deferred trigger.
        when: 'eot' (end of current turn), 'next_turn' (start of next turn), 'end_game'
        """
        t = self.turno if turn is None else turn
        if when == "next_turn":
            t = self.turno + 1
        self._pending.append({
            "when": when,
            "turn": t,
            "player": player,
            "kind": kind,
            "card": card,
            "lane": lane,
            "data": data or {},
        })

    def _processar_pending(self, when):
        """Resolve all pending triggers for the given phase."""
        if not self._pending:
            return
        keep = []
        # snapshot so new schedules during resolution don't run immediately
        due = []
        for tr in self._pending:
            if tr["when"] != when:
                keep.append(tr)
                continue
            if when == "eot" and tr["turn"] != self.turno:
                keep.append(tr)
                continue
            if when == "next_turn" and tr["turn"] != self.turno:
                keep.append(tr)
                continue
            # end_game has no turn filter
            due.append(tr)
        self._pending = keep
        for tr in due:
            self._executar_pending(tr)

    def _executar_pending(self, tr):
        kind = tr["kind"]
        p = tr["player"]
        c = tr["card"]
        i = tr["lane"]
        data = tr.get("data") or {}
        try:
            if kind == "hawkeye_check":
                # Hawkeye: If you play a card at this location next turn, +4 Power
                if c is None or i is None or p is None:
                    return
                if c not in self.frentes[i].cartas[p]:
                    return
                played_here = any(
                    ev["kind"] == "play" and ev["player"] == p and ev["lane"] == i
                    and ev["turn"] == self.turno and ev["card_id"] != id(c)
                    for ev in self.historico
                )
                if played_here:
                    c.bonus += 4
            elif kind == "jj_check":
                # Jessica Jones: If you don't play a card here next turn, +5 Power
                if c is None or i is None or p is None:
                    return
                if c not in self.frentes[i].cartas[p]:
                    return
                played_here = any(
                    ev["kind"] == "play" and ev["player"] == p and ev["lane"] == i
                    and ev["turn"] == self.turno and ev["card_id"] != id(c)
                    for ev in self.historico
                )
                if not played_here:
                    c.bonus += 5
            elif kind == "nico_spell":
                # Cast Nico spell after the next card you play
                if p is None or i is None:
                    return
                # find Nico on board to receive/context
                nico = None
                for j in range(3):
                    for x in self.frentes[j].cartas[p]:
                        if x.nome == "Nico Minoru":
                            nico = x
                            i = j
                            break
                    if nico:
                        break
                if nico is None:
                    nico = c
                if nico is not None:
                    self._nico_cast(p, i if i is not None else 0, nico)
            elif kind == "cloak_clear":
                if i is not None:
                    setattr(self.frentes[i], "_cloak_until", None)
            elif kind == "supergiant_clear":
                if i is not None:
                    setattr(self.frentes[i], "_supergiant_until", None)
            elif kind == "mbaku_jump":
                # End of game: if still in deck, jump to a random location
                if p is None:
                    return
                lado = self.lados[p]
                alvo = None
                for x in list(lado.deck):
                    if x.nome == "M'Baku" or x.efeito == "r_mbaku":
                        alvo = x
                        break
                if alvo is None:
                    return
                livres = [j for j in range(3) if self.cabe(j, p)]
                if not livres:
                    return
                lado.deck.remove(alvo)
                j = self.rng.choice(livres)
                self.colocar(alvo, p, j)
                self.log_turnos.append(f"End: M'Baku jumps to {'LMR'[j]} for {'YOU' if p==0 else 'BOT'}")
            elif kind == "supergiant_reveal":
                # Cards played the turn Super-Giant was active stay hidden until end of next turn / end game
                if c is not None:
                    c.escondida = False
                    if i is not None and p is not None and c in self.frentes[i].cartas[p]:
                        if c.efeito.startswith("r_"):
                            self.revelar(c, i, p)
            elif kind == "captain_marvel_end":
                if c is None or p is None:
                    return
                origem = None
                for j in range(3):
                    if c in self.frentes[j].cartas[p]:
                        origem = j
                        break
                if origem is None:
                    return
                if self.placar(resolver_fim=False)[0] == p:
                    return
                melhor = None
                for j in range(3):
                    if j == origem or self.frentes[j].tipo == "destruida" or not self.cabe(j, p):
                        continue
                    self.frentes[origem].cartas[p].remove(c)
                    self.frentes[j].cartas[p].append(c)
                    vence = self.placar(resolver_fim=False)[0] == p
                    self.frentes[j].cartas[p].remove(c)
                    self.frentes[origem].cartas[p].append(c)
                    if vence:
                        melhor = j
                        break
                if melhor is not None:
                    self.mover(c, origem, melhor, p)
            elif kind == "dracula_end":
                # End of game: discard a card from your hand to gain its Power
                if c is None or p is None:
                    return
                if not any(c in f.cartas[p] for f in self.frentes):
                    return
                if getattr(c, "silenciado", False):
                    return
                mao = self.lados[p].mao
                if not mao:
                    return
                alvo = self.rng.choice(mao)
                mao.remove(alvo)
                self._aplicar_descarte(alvo, p)
                ganho = max(0, alvo.base + alvo.bonus)
                c.bonus = ganho - c.base
                self.log_turnos.append(f"End: Dracula discarded {alvo.nome} ({ganho} Power)")
            elif kind == "martyr_end":
                origem = next((j for j in range(3) if c in self.frentes[j].cartas[p]), None)
                if origem is None:  # destroyed or returned to hand before the game ended
                    return
                # take the card off the board first, so it is never in two places
                self.frentes[origem].cartas[p].remove(c)
                best_j = origem
                try:
                    opcoes = [j for j in range(3) if self.frentes[j].tipo != "destruida"
                              and (j == origem or self.cabe(j, p))]
                    best_j = max(opcoes, key=lambda j: self.total(j, 1 - p) - self.total(j, p),
                                 default=origem)
                finally:
                    # the card must always go back on the board
                    if not self.colocar(c, p, best_j):
                        self.frentes[origem].cartas[p].append(c)
                        best_j = origem
            elif kind == "iron_patriot_check":
                    if c is not None and p is not None and i is not None:
                        if self.total(i, p) > self.total(i, 1 - p):
                            c.custo = max(0, c.custo - 4)
        except Exception:
            # Never let a pending crash the match
            pass
