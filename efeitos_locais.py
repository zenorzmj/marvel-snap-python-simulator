"""Location effects."""
from __future__ import annotations


from cartas import CATALOGO
from constantes import MAX_CARTAS_POR_LOCAL
from efeitos_cartas import Carta, _ex_draw_cost, _nv_todas, _tok
from frentes import FRENTES

MAXIMO = MAX_CARTAS_POR_LOCAL


class Frente:
    """Um local (lane) no tabuleiro: nome, tipo, cartas por lado e flags de efeito."""

    def __init__(self, nome: str) -> None:
        self.nome: str = nome
        self.tipo: str
        self.texto: str
        self.tipo, self.texto = FRENTES[nome]
        self.revelada: bool = False
        self.cartas: list = [[], []]
        self.vormir_usado: list = [False, False]


class LocaisMixin:
    """Location behaviour mixed into Jogo."""

    def tipo(self, i: int) -> str:
        """Effect type of location `i` ("" while unrevealed)."""
        f = self.frentes[i]
        if not f.revelada:
            return ""
        if f.tipo == "destruida":
            return "destruida"
        return self._TIPO_POR_NOME.get(f.nome, f.tipo)

    def limite(self, i: int) -> int:
        """Maximum cards per side at location `i`."""
        if self.frentes[i].tipo == "destruida":
            return 0
        t = self.tipo(i)
        if t == "so_um":
            return 1
        if t == "ruinas":
            return 2
        return MAXIMO

    def cabe(self, i: int, p: int) -> bool:
        """True if player `p` has room at location `i`."""
        return len(self.frentes[i].cartas[p]) < self.limite(i)

    _TIPO_POR_NOME = {
        "TVA": "turno4",
        "Elysium": "elysium",
        "Onslaught": "onslaught_cit",
        "MojoWorld": "mojoworld",
        "Nexus": "nexus",
    }

    # ---------- lanes ----------
    def reescrever(self, i: int, nome: str, tipo: str, texto: str) -> None:
        """Replace location `i` and reveal it."""
        f = self.frentes[i]
        f.nome, f.tipo, f.texto = nome, tipo, texto
        self.revelar_frente(i)

    def destruir_lane(self, i: int) -> None:
        """Destroy location `i` and every card there."""
        f = self.frentes[i]
        if f.tipo == "destruida":
            return
        mortas = [(c, p, self.forca(c, i, p)) for p in (0, 1) for c in f.cartas[p]]
        f.cartas = [[], []]
        f.nome, f.tipo, f.texto = "DESTROYED", "destruida", "This lane no longer exists."
        f.revelada = True
        for c, p, poder_c in mortas:     # even protected cards go with the lane
            c.morreu_em = i
            self.destruidas += 1
            self.poder_destruido += poder_c
            for outra in self.frentes:
                for lado in outra.cartas:
                    for x in lado:
                        if x.efeito == "cresce_morte":
                            x.bonus += 2
            if c.efeito == "d_energia":
                self.lados[p].extra += 2
            # Nova: When Destroyed: Give allies +1 Power.
            if c.nome == "Nova":
                for j2 in range(3):
                    for x in list(self.frentes[j2].cartas[p]):
                        if x is not c:
                            self._empoderar(x, 1, p)
            if c.efeito == "d_nimrod":
                self.lados[p].mortas.append(c)
                self._nimrod_copias(c, i, p)
            elif c.efeito == "d_wolverine":
                c.bonus += 2
                livres = [j for j in range(3) if j != i and self.cabe(j, p)]
                if not (livres and self.colocar(c, p, self.rng.choice(livres))):
                    self.lados[p].mortas.append(c)
            elif c.efeito == "d_x23":
                self.lados[p].extra += 1
                livres = [j for j in range(3) if j != i and self.cabe(j, p)]
                if not (livres and self.colocar(c, p, self.rng.choice(livres))):
                    self.lados[p].mortas.append(c)
            elif c.efeito == "d_deadpool":
                c.bonus += c.base + c.bonus
                if not self.add_to_hand(c, p):
                    self.lados[p].mortas.append(c)
            else:
                self.lados[p].mortas.append(c)
        f.nome, f.tipo, f.texto = "DESTROYED", "destruida", "This lane no longer exists."
        f.revelada = True

    # ---------- turn handling ----------
    def revelar_frente(self, i: int) -> None:
        """Reveal location `i` and apply its on-reveal effect."""
        f = self.frentes[i]
        f.revelada = True
        # Flooding: this turn is the last turn cards can be played here
        if f.tipo == "last_turn":
            f.bloq_ate = self.turno
        if f.tipo == "cripta":
            for p in (0, 1):
                self.criar("Spirit", 1, p, i)
        elif f.tipo == "biblio":
            for lado in self.lados:
                lado.comprar(2)

        elif f.tipo == "centralpk":
            for j in range(3):
                for pp in (0, 1):
                    if self.cabe(j, pp):
                        self.criar("Squirrel", 1, pp, j)
        elif f.tipo == "camplehi":
            # random 3-cost to hand - simplified draw
            for lado in self.lados:
                lado.comprar()
        elif f.tipo == "hellskit":
            for p, lado in enumerate(self.lados):
                ones = [x for x in lado.deck if x.custo == 1]
                if ones:
                    x = ones[0]
                    lado.deck.remove(x)
                    if len(lado.mao) < 7:
                        lado.mao.append(x)
        elif f.tipo == "novaroma" or f.tipo == "olympia":
            for lado in self.lados:
                lado.comprar(2 if f.tipo == "olympia" else 1)
        elif f.tipo == "savageland":
            for p in (0, 1):
                for _ in range(2):
                    if self.cabe(i, p):
                        self.criar("Raptor", 1, p, i)
        elif f.tipo == "monsterisle":
            for p in (0, 1):
                if self.cabe(i, p):
                    self.criar("Monster", 10, p, i)
        elif f.tipo == "shadowland":
            for p in (0, 1):
                if self.cabe(i, p):
                    self.criar("Ninja", -2, p, i)
        elif f.tipo == "subterran":
            # Shuffle 5 Rocks into each deck
            for lado in self.lados:
                for _ in range(5):
                    lado.deck.append(Carta("Rock", dict(nome="Rock", custo=1, forca=0, efeito="", texto="Token.")))
                self.rng.shuffle(lado.deck)
        elif f.tipo == "icebox":
            for lado in self.lados:
                if lado.mao:
                    self.rng.choice(lado.mao).custo += 1
        elif f.tipo == "sokovia":
            for p in (0, 1):
                if self.lados[p].mao:
                    x = self.rng.choice(self.lados[p].mao)
                    self.lados[p].mao.remove(x)
                    self.lados[p].banidas.append(x)
        elif f.tipo == "districtx":
            nomes = list(CATALOGO.keys())
            for lado in self.lados:
                lado.deck = []
                for _ in range(10):
                    n = self.rng.choice(nomes)
                    lado.deck.append(Carta(n))
                self.rng.shuffle(lado.deck)
        elif f.tipo == "lamentis":
            for lado in self.lados:
                lado.comprar(3)
                lado.deck.clear()
        elif f.tipo == "sakaar":
            # Put a random card from each player's hand onto this location (and reveal it)
            for p in (0, 1):
                if self.lados[p].mao and self.cabe(i, p):
                    x = self.rng.choice(self.lados[p].mao)
                    self.lados[p].mao.remove(x)
                    if not self.colocar(x, p, i):
                        self.lados[p].mao.append(x)
                    else:
                        self.log_turnos.append(
                            f"T{self.turno}: Sakaar pulled {x.nome} for {'YOU' if p == 0 else 'BOT'} @ lane{i}"
                        )
                        # Cards put by Sakaar still reveal (Snap rules)
                        cosmo = any(
                            y.efeito == "c_cosmo" and not y.silenciado
                            for y in self.frentes[i].cartas[0] + self.frentes[i].cartas[1]
                        )
                        is_activate = (getattr(x, "texto", "") or "").startswith("Activate:")
                        if (x.efeito or "").startswith("r_") and not is_activate and self.tipo(i) != "silencio" and not cosmo:
                            self.revelar(x, i, p)
        elif f.tipo == "triskel":
            # Fill each player's hand with random cards
            nomes = list(CATALOGO.keys())
            for lado in self.lados:
                while len(lado.mao) < 7 and nomes:
                    n = self.rng.choice(nomes)
                    lado.mao.append(Carta(n))
        elif f.tipo == "wakembass":
            # Give all cards in players' hands +2 Power
            for p, lado in enumerate(self.lados):
                for c in list(lado.mao):
                    self._empoderar(c, 2, p)
        elif f.tipo == "dailybug":
            # Each player gets a copy of a random card in opponent's hand
            for p in (0, 1):
                riv = self.lados[1 - p]
                eu = self.lados[p]
                if riv.mao and len(eu.mao) < 7:
                    src = self.rng.choice(riv.mao)
                    eu.mao.append(Carta(src.nome))
        elif f.tipo == "whitepal":
            for p in (0, 1):
                riv = self.lados[1 - p]
                eu = self.lados[p]
                if riv.mao and len(eu.mao) < 7:
                    src = max(riv.mao, key=lambda x: x.custo)
                    eu.mao.append(Carta(src.nome, dict(nome=src.nome, custo=src.custo, forca=src.base, efeito=src.efeito, texto=src.texto, criada=True)))
        elif f.tipo == "peak":
            # Each card in hand swaps Power and Cost
            for lado in self.lados:
                for c in lado.mao:
                    old_custo = c.custo
                    c.custo = max(0, c.base + c.bonus)
                    c.base = old_custo
                    c.bonus = 0
        elif f.tipo == "worldship":
            # Destroy the other locations
            for j in range(3):
                if j != i:
                    self.frentes[j].tipo = "destruida"
                    self.frentes[j].cartas = [[], []]
                    self.frentes[j].texto = "Destroyed."
        elif f.tipo == "collmine":
            # Fill this location with Rocks for both sides
            for p in (0, 1):
                for _ in range(MAXIMO):
                    if not self.cabe(i, p):
                        break
                    if self.criar("Rock", 0, p, i) is None:
                        break
        elif f.tipo == "compra" and f.nome in ("Hub", "NovaRoma"):
            # Hub / NovaRoma style: draw on reveal
            for lado in self.lados:
                lado.comprar(1)
        elif f.tipo == "whitehot":
            pass  # handled when a side fills the location
        elif f.tipo == "ego":
            pass  # handled each turn via tem_ego / auto_plano

    def tem_ego(self) -> bool:
        """True if Ego location is revealed."""
        return any(f.tipo == "ego" and f.revelada for f in self.frentes)

    def ego_lanes(self) -> list[int]:
        """Indexes of the revealed Ego locations."""
        return [i for i,f in enumerate(self.frentes) if f.tipo == "ego" and f.revelada]

    def _local_apos_jogar(self, c: Carta, i: int, p: int) -> None:
        """Apply the location effects that fire after a card is played."""
        # Location after-play triggers
        t = self.tipo(i)
        if t == "cloning":
            self.criar(c.nome, c.base, p, i)  # rough copy in hand better
            eu = self.lados[p]
            copia = type(c)(c.nome, dict(nome=c.nome, custo=c.custo, forca=c.base, efeito="", texto="Token copy."))
            if len(eu.mao) < 7:
                eu.mao.append(copia)
        if t == "lukesbar":
            if c in self.frentes[i].cartas[p] and len(self.lados[p].mao) < 7:
                self.frentes[i].cartas[p].remove(c)
                self.lados[p].mao.append(c)
        if t == "machine":
            if len(self.lados[1-p].mao) < 7:
                copia = type(c)(c.nome, dict(nome=c.nome, custo=c.custo, forca=c.base, efeito="", texto="Token copy."))
                self.lados[1-p].mao.append(copia)
        if t == "sinlondon":
            livres = [j for j in range(3) if j != i and self.cabe(j, p)]
            if livres:
                self.criar(c.nome, c.base + c.bonus, p, self.rng.choice(livres))
        if t == "shurilab":
            c.bonus += c.base + c.bonus  # double
        if t == "barsinister":
            for _ in range(MAXIMO):
                if not self.cabe(i, p):
                    break
                if self.criar(c.nome, c.base, p, i) is None:
                    break
        if t == "castlezemo" and c in self.frentes[i].cartas[p] and len(self.frentes[i].cartas[p]) == 1:
            if self.cabe(i, 1-p):
                self.frentes[i].cartas[p].remove(c)
                if not self.colocar(c, 1-p, i):
                    if not self.colocar(c, p, i):
                        self.lados[p].mortas.append(c)
        if t == "vormir" and not self.frentes[i].vormir_usado[p]:
            # Vormir: the NEXT card each player plays here is destroyed right away (once per player).
            self.frentes[i].vormir_usado[p] = True
            self.destruir(c, i, p)
        if t == "dangerroom" and self.rng.random() < 0.25:
            self.destruir(c, i, p)
        if t == "hotelinf":
            if self.lados[1-p].deck:
                self.lados[1-p].deck.pop()
        if t == "quantreal":
            c.base = 2
            c.bonus = 0
        if t == "tarnaxiv" and c in self.frentes[i].cartas[p]:
            opts = [n for n, d in CATALOGO.items() if d["custo"] == c.custo and n != c.nome]
            if opts:
                d = CATALOGO[self.rng.choice(opts)]
                c.nome, c.custo, c.base = d["nome"], d["custo"], d["forca"]
                c.efeito, c.texto, c.bonus, c.silenciado = d["efeito"], d["texto"], 0, False
        if t == "raft" and not getattr(self.frentes[i], "_raft_usado", False) and len(self.frentes[i].cartas[p]) >= self.limite(i):
            self.frentes[i]._raft_usado = True
            sixes = [n for n, d in CATALOGO.items() if d["custo"] == 6]
            if sixes:
                d = CATALOGO[self.rng.choice(sixes)]
                self.add_to_hand(Carta(d["nome"], dict(d, custo=0, criada=True)), p)

        if t == "asteroidm" and c.custo in (3, 4):
            # already here
            pass
        if t == "orchis":
            if len(self.lados[p].mao) < 7:
                self.lados[p].mao.append(type(c)("Sentinel", dict(nome="Sentinel", custo=3, forca=3, efeito="r_compra", texto="Token.")))
        if t == "vibmines":
            for _ in range(3):
                self.lados[p].deck.append(type(c)("Vibranium", dict(nome="Vibranium", custo=0, forca=0, efeito="", texto="Token.")))
            self.rng.shuffle(self.lados[p].deck)
        if t == "krakoa" and len(self.frentes[i].cartas[p]) == 1 and self.lados[p].deck:
            self._empoderar(self.lados[p].deck[-1], c.base + c.bonus, p)
        if t == "fisktower":
            c.bonus -= 4
        if t == "quanttun" and self.lados[p].deck:
            y = self.lados[p].deck.pop()
            if c in self.frentes[i].cartas[p]:
                self.frentes[i].cartas[p].remove(c)
                self.lados[p].deck.append(c)
                self.rng.shuffle(self.lados[p].deck)
                if not self.colocar(y, p, i):
                    # put y back on top of deck if can't place
                    self.lados[p].deck.append(y)
        # Sakaar is on-reveal only (handled in revelar_frente), not on-play
        if t == "deathdom":
            # Death's Domain: after you play a card here, destroy it
            self.destruir(c, i, p)
        if t == "altardth":
            # Altar of Death: destroy the card and gain +2 Energy next turn
            if self.destruir(c, i, p):
                self.lados[p].extra += 2

    def _local_inicio_turno(self) -> None:
        """Apply the location effects tied to the start of a specific turn."""
        # delayed location triggers
        if self.turno == 6:
            if any(self.tipo(i) == "mindscape" for i in range(3)):
                self.lados[0].mao, self.lados[1].mao = self.lados[1].mao, self.lados[0].mao
                self.log_turnos.append("T6: Mindscape swapped hands")
        if self.turno == 4:
            for i, f in enumerate(self.frentes):
                if f.tipo == "mirrordim" and f.revelada:
                    outras_l = [self.frentes[j] for j in range(3) if j != i and self.frentes[j].tipo != "destruida"]
                    if outras_l:
                        src = self.rng.choice(outras_l)
                        self.reescrever(i, src.nome, src.tipo, src.texto)
                elif f.tipo in ("westview", "whitehot") and f.revelada:
                    usados = {ff.nome for ff in self.frentes}
                    opts = [n for n in FRENTES if n not in usados]
                    if opts:
                        nome = self.rng.choice(opts)
                        self.reescrever(i, nome, *FRENTES[nome])
                if f.tipo == "asgard":
                    for p in (0, 1):
                        if self.total(i, p) > self.total(i, 1 - p):
                            self.lados[p].comprar(2)
                if f.tipo == "hala":
                    loser = 0 if self.total(i, 0) < self.total(i, 1) else 1
                    if self.total(i, 0) != self.total(i, 1):
                        for c in list(f.cartas[loser]):
                            self.destruir(c, i, loser)
                if f.tipo == "gammalab":
                    for p in (0, 1):
                        for c in list(f.cartas[p]):
                            c.nome, c.base, c.bonus, c.efeito = "Hulk", 12, 0, ""
                if f.tipo == "murderwd" or f.tipo == "abismo":
                    pass  # handled in fim_turno
        if self.turno == 5:
            for i, f in enumerate(self.frentes):
                if f.tipo == "grandcent":
                    for p in (0, 1):
                        if self.lados[p].mao and self.cabe(i, p):
                            x = self.rng.choice(self.lados[p].mao)
                            self.lados[p].mao.remove(x)
                            if not self.colocar(x, p, i):
                                self.lados[p].mao.append(x)
        if self.turno == 3:
            for i, f in enumerate(self.frentes):
                if f.tipo == "eternity":
                    loser = 0 if self.total(i, 0) <= self.total(i, 1) else 1
                    if self.cabe(i, loser):
                        self.criar("Rock", 0, loser, i)
                if f.tipo == "attilan":
                    for p in (0, 1):
                        lado = self.lados[p]
                        lado.deck.extend(lado.mao)
                        lado.mao.clear()
                        self.rng.shuffle(lado.deck)
                        lado.comprar(3)
                if f.tipo == "oscorp":
                    f.cartas[0], f.cartas[1] = f.cartas[1], f.cartas[0]
                if f.tipo == "xmansion":
                    nomes_cat = list(CATALOGO)
                    for p in (0, 1):
                        if self.cabe(i, p):
                            n = self.rng.choice(nomes_cat)
                            self.colocar(Carta(n), p, i)

    def _local_fim_turno(self) -> None:
        """Apply the location effects tied to the end of a specific turn."""
        # Turn-specific location end-of-turn triggers
        if self.turno == 3:
            for i, f in enumerate(self.frentes):
                if self.tipo(i) == "murderwd":
                    for p2 in (0, 1):
                        for c2 in list(f.cartas[p2]):
                            self.destruir(c2, i, p2)
                elif self.tipo(i) == "losdiabl":
                    alvos = [j for j in range(3) if j != i and self.frentes[j].tipo != "destruida"]
                    if alvos:
                        self.reescrever(self.rng.choice(alvos), "Ruins", "nada", "(No effect)")
        if self.turno == 5:
            for i, f in enumerate(self.frentes):
                if self.tipo(i) == "starktwr":
                    for p2 in (0, 1):
                        for c2 in f.cartas[p2]:
                            c2.bonus += 2
                elif self.tipo(i) == "valleyhnd":
                    for p2 in (0, 1):
                        candidatas = [x for x in list(self.lados[p2].mortas) if x.morreu_em == i]
                        for x in candidatas:
                            if not self.cabe(i, p2):
                                break
                            self.lados[p2].mortas.remove(x)
                            x.silenciado = False
                            x.morreu_em = None
                            self.colocar(x, p2, i)
                elif self.tipo(i) == "strangeac":
                    for p2 in (0, 1):
                        for c2 in list(f.cartas[p2]):
                            livres = [j for j in range(3) if j != i and self.frentes[j].tipo != "destruida" and self.cabe(j, p2)]
                            if livres:
                                self.mover(c2, i, self.rng.choice(livres), p2)


def _ex_lanes(jogo, tipo):
    return [i for i in range(3) if jogo.tipo(i) == tipo]


def _ex_reveal(self, i, f):
    t = f.tipo
    rng = self.rng
    if t == "ebonshire":
        for lado in self.lados:
            if lado.deck and len(lado.mao) < 7:
                lado.mao.append(lado.deck.pop(0))
    elif t == "fracturedoutpost":
        for lado in self.lados:
            _ex_draw_cost(lado, 3)
    elif t == "niamhslake":
        for lado in self.lados:
            _ex_draw_cost(lado, 4)
    elif t == "greatportal":
        grandes = [n for n, d in CATALOGO.items() if d["forca"] >= 10]
        for lado in self.lados:
            if grandes:
                lado.add_to_hand(Carta(rng.choice(grandes)))
    elif t == "pizzaplace":
        for lado in self.lados:
            for _ in range(2):
                lado.add_to_hand(_tok("Pizza Slice", 1, 2))
    elif t == "tacotruck":
        for lado in self.lados:
            lado.add_to_hand(_tok("Chimichanga", 1, 2))
    elif t == "sanctuaryii":
        for lado in self.lados:
            lado.add_to_hand(_tok("Infinity Stone", 2, 3))
    elif t == "astralplane":
        for p in (0, 1):
            if self.lados[p].mao and self.cabe(i, p):
                x = rng.choice(self.lados[p].mao)
                cp = Carta(x.nome, dict(nome=x.nome, custo=x.custo, forca=0, efeito=x.efeito,
                                        texto=x.texto, criada=True))
                self.colocar(cp, p, i)
    elif t == "chronospheresphinx":
        for lado in self.lados:
            if lado.deck:
                top = max(lado.deck, key=lambda x: x.custo)
                lado.add_to_hand(Carta(top.nome))
    elif t == "zennla":
        for p, lado in enumerate(self.lados):
            x = _ex_draw_cost(lado, 3)
            if x is not None:
                lado.mao.remove(x)
                if not self.colocar(x, p, i):
                    lado.mao.append(x)
    elif t == "destroyedmansion":
        for p in (0, 1):
            if self.cabe(i, p):
                self.colocar(_tok("Rock", 1, 0), p, i)
            self.lados[p].add_to_hand(_tok("Vibranium", 1, 2))
    elif t == "kvch":
        ativas = [n for n, d in CATALOGO.items() if (d.get("texto") or "").startswith("Activate:")]
        for p in (0, 1):
            if ativas and self.cabe(i, p):
                self.colocar(Carta(rng.choice(ativas)), p, i)


def _ex_pode_jogar(self, carta, i, p):
    t = self.tipo(i)
    if t == "pitofexile" and carta.base + carta.bonus >= 10:
        return False
    if t == "brooklynbridge" and getattr(self, "_bb_ultimo", {}).get((i, p)) == self.turno - 1:
        return False
    return True


def _ex_after_play(self, c, i, p):
    t = self.tipo(i)
    f = self.frentes[i]
    if t == "brooklynbridge":
        if not hasattr(self, "_bb_ultimo"):
            self._bb_ultimo = {}
        self._bb_ultimo[(i, p)] = self.turno
    if c not in f.cartas[p]:
        return
    if t == "auntmays":
        c.bonus += 3
    elif t == "crimsoncitadel":
        inim = [x for x in f.cartas[1 - p] if x.base + x.bonus > 0]
        if inim:
            x = self.rng.choice(inim)
            x.bonus -= 2
            c.bonus += 2
    elif t == "blackvortex":
        seis = [n for n, d in CATALOGO.items() if d["custo"] == 6]
        if seis:
            d = CATALOGO[self.rng.choice(seis)]
            c.nome, c.base, c.bonus, c.efeito, c.texto = d["nome"], d["forca"], 0, d["efeito"], d["texto"]
    elif t == "lechuguilla":
        for _ in range(3):
            self.lados[p].deck.insert(self.rng.randrange(len(self.lados[p].deck) + 1), _tok("Rock", 1, 0))
    elif t == "noordimension":
        self.lados[p].add_to_hand(_tok("Djinn", 2, 3))
    elif t == "spiderisland":
        livres = [j for j in range(3) if j != i and self.frentes[j].tipo != "destruida" and self.cabe(j, p)]
        if livres:
            self.mover(c, i, self.rng.choice(livres), p)


def _ex_end_turn(self):
    n = self.turno
    rng = self.rng
    for i, f in enumerate(self.frentes):
        t = self.tipo(i)
        if not t:
            continue
        if t == "moshpit":
            for p in (0, 1):
                for c in f.cartas[p]:
                    if self.is_front(c, i, p):
                        c.bonus += 1
        elif t == "boardwalk":
            for p in (0, 1):
                if f.cartas[p]:
                    m = min(x.base + x.bonus for x in f.cartas[p])
                    for x in f.cartas[p]:
                        if x.base + x.bonus == m:
                            x.bonus += 1
        elif t == "castleblackstone":
            a, b = self.total(i, 0), self.total(i, 1)
            if a != b:
                self.lados[0 if a > b else 1].extra += 1
        elif t == "reedslab":
            for p in (0, 1):
                if len(f.cartas[p]) >= self.limite(i):
                    self.lados[p].extra += 1
        elif t == "starbrandcrater":
            for p in (0, 1):
                if self.total(i, p) >= 10:
                    self.lados[p].extra += 1
        elif t == "starkisland":
            for lado in self.lados:
                if lado.mao:
                    x = rng.choice(lado.mao)
                    x.custo = max(0, x.custo - 1)
        elif t == "talo":
            for lado in self.lados:
                if lado.mao:
                    rng.choice(lado.mao).bonus += 1
        elif t == "pyramidoframatut":
            for lado in self.lados:
                if not any(x.nome == "Rock" for x in lado.mao):
                    lado.add_to_hand(_tok("Rock", 1, 3))
        elif t == "yggdrasil":
            outras = [j for j in range(3) if j != i and self.frentes[j].tipo != "destruida"]
            if outras:
                j = rng.choice(outras)
                for p in (0, 1):
                    for c in self.frentes[j].cartas[p]:
                        c.bonus += 1
        elif t == "worldforge":
            outras = [j for j in range(3) if j != i and self.frentes[j].tipo != "destruida"]
            nomes = [k for k in FRENTES if all(k != g.nome for g in self.frentes)]
            if outras and nomes:
                k = rng.choice(nomes)
                self.reescrever(rng.choice(outras), k, *FRENTES[k])
        if n == 4:
            if t == "rocketpad":
                a, b = self.total(i, 0), self.total(i, 1)
                if a != b:
                    for c in f.cartas[0 if a > b else 1]:
                        c.bonus += 1
            elif t == "starkindustries":
                todas = [(p, c) for p in (0, 1) for c in f.cartas[p]]
                for _ in range(8):
                    if todas:
                        rng.choice(todas)[1].bonus += 1
            elif t == "cavedragon" or t == "caveofthedragon":
                grandes = [k for k, d in CATALOGO.items() if d["custo"] >= 5]
                for lado in self.lados:
                    if grandes:
                        lado.add_to_hand(Carta(rng.choice(grandes)))
            elif t == "survivorscamp":
                a, b = self.total(i, 0), self.total(i, 1)
                if a != b:
                    self.lados[0 if a > b else 1].comprar()
            elif t == "essexslab":
                todas = [(p, c) for p in (0, 1) for c in f.cartas[p]]
                if todas:
                    p, c = rng.choice(todas)
                    v = max(0, c.base + c.bonus)
                    self.destruir(c, i, p)
                    vivos = f.cartas[p]
                    for x in vivos:
                        x.bonus += v // max(1, len(vivos))
            elif t == "bifrost":
                for j in (1, 0):
                    for p in (0, 1):
                        for c in list(self.frentes[j].cartas[p]):
                            if self.cabe(j + 1, p) and self.frentes[j + 1].tipo != "destruida":
                                self.mover(c, j, j + 1, p)
        if n == 5:
            if t == "thunderboltstower":
                for p in (0, 1):
                    for c in f.cartas[p]:
                        c.bonus -= 2
            elif t == "camelot":
                for p in (0, 1):
                    for c in f.cartas[p]:
                        c.bonus = 5 - c.base
            elif t == "genosha":
                for p in (0, 1):
                    if len(f.cartas[p]) > 1:
                        keep = max(f.cartas[p], key=lambda x: x.custo)
                        for c in list(f.cartas[p]):
                            if c is not keep:
                                self.destruir(c, i, p)


def _ex_forca(self, c, i, p, v):
    t = self.tipo(i)
    if t == "throneofdoom":
        todas = self.frentes[i].cartas[0] + self.frentes[i].cartas[1]
        if todas and c.custo == max(x.custo for x in todas):
            v += 5
    elif t == "proscenium":
        v += 2
    elif t == "panoptichron" and c.criada:
        v += 2
    elif t == "smithsonianmuseum":
        v += sum(1 for x in self.frentes[i].cartas[p] if (x.efeito or "").startswith("c_"))
    return v


_EXTRA_IMPLEMENTADAS = {
    "ebonshire", "fracturedoutpost", "niamhslake", "greatportal", "pizzaplace", "tacotruck",
    "sanctuaryii", "astralplane", "chronospheresphinx", "zennla", "destroyedmansion", "kvch",
    "pitofexile", "brooklynbridge", "islandprison", "auntmays", "crimsoncitadel", "blackvortex",
    "lechuguilla", "noordimension", "spiderisland", "moshpit", "boardwalk", "castleblackstone",
    "reedslab", "starbrandcrater", "starkisland", "talo", "pyramidoframatut", "yggdrasil",
    "worldforge", "rocketpad", "starkindustries", "caveofthedragon", "survivorscamp",
    "essexslab", "bifrost", "thunderboltstower", "camelot", "genosha", "throneofdoom",
    "proscenium", "panoptichron", "smithsonianmuseum", "roundtable", "utopia",
}


def instalar_extras(Jogo: type) -> None:
    """Wrap Jogo with the hooks for the extra locations."""
    o_rev, o_pj, o_jog, o_fim = Jogo.revelar_frente, Jogo.pode_jogar, Jogo.jogar, Jogo.fim_turno
    o_for, o_cus, o_mov = Jogo.forca, Jogo.custo_efetivo, Jogo.pode_mover_para

    def revelar_frente(self, i):
        r = o_rev(self, i)
        _ex_reveal(self, i, self.frentes[i])
        return r

    def pode_jogar(self, carta, i, p):
        return o_pj(self, carta, i, p) and _ex_pode_jogar(self, carta, i, p)

    def jogar(self, c, i, p):
        r = o_jog(self, c, i, p)
        _ex_after_play(self, c, i, p)
        return r

    def fim_turno(self, sobra):
        r = o_fim(self, sobra)
        _ex_end_turn(self)
        return r

    def forca(self, c, i, p):
        return _ex_forca(self, c, i, p, o_for(self, c, i, p))

    def custo_efetivo(self, c, p):
        custo = o_cus(self, c, p)
        for j in range(3):
            t = self.tipo(j)
            if t == "roundtable" and custo >= 4:
                custo -= 1
            elif t == "utopia" and custo in (3, 4):
                custo -= 1
        return max(0, custo)

    def pode_mover_para(self, c, origem, destino, p):
        if self.tipo(origem) == "islandprison":
            return False
        return o_mov(self, c, origem, destino, p)

    Jogo.revelar_frente, Jogo.pode_jogar, Jogo.jogar, Jogo.fim_turno = revelar_frente, pode_jogar, jogar, fim_turno
    Jogo.forca, Jogo.custo_efetivo, Jogo.pode_mover_para = forca, custo_efetivo, pode_mover_para


# ---------------- location helpers ----------------
def _nv_estado(f, chave, padrao=None):
    st = getattr(f, "_nv", None)
    if st is None:
        st = {}
        f._nv = st
    if chave not in st:
        st[chave] = padrao() if callable(padrao) else padrao
    return st[chave]


def _nv_horde(self, p, n):
    for x, j, s in _nv_todas(self):
        if s == p and "horde" in (x.texto or "").lower() and not getattr(x, "silenciado", False):
            self._empoderar(x, n, s)


def _nv_symbiote(self, i, p):
    lista = self.frentes[i].cartas[p]
    if len(lista) < 2:
        return
    cartas = list(lista)
    alvo = cartas[0]
    soma = sum(max(0, self.forca(x, i, p)) for x in cartas)
    for x in cartas[1:]:
        if x in lista:
            lista.remove(x)
    alvo.nome, alvo.base, alvo.bonus = "Symbiote", soma, 0
    alvo.efeito, alvo.texto, alvo.criada = "", "Merged.", True


def _nv_descarta_para_nova(self, p, igual_custo=True):
    lado = self.lados[p]
    if not lado.mao:
        return
    x = self.rng.choice(lado.mao)
    lado.mao.remove(x)
    self._aplicar_descarte(x, p)
    if not igual_custo:
        return
    novo = _ex_draw_cost(lado, x.custo)
    if novo is None:
        pool = [k for k, d in CATALOGO.items() if d["custo"] == x.custo]
        if pool:
            lado.add_to_hand(Carta(self.rng.choice(pool)), )


def _nv_loc_reveal(self, i, f):
    t = self.tipo(i)
    f._rev_turno = self.turno
    rng = self.rng
    if t == "celestialburialground":
        for p in (0, 1):
            _nv_descarta_para_nova(self, p)
    elif t == "weaponxfacility":
        for p in (0, 1):
            lado = self.lados[p]
            if lado.mao:
                x = rng.choice(lado.mao)
                lado.mao.remove(x)
                self._aplicar_descarte(x, p)
                lado.comprar()
    elif t == "sanctuminfinitum":
        guard = _nv_estado(f, "inf", lambda: [None, None])
        for p in (0, 1):
            lado = self.lados[p]
            if lado.mao:
                x = rng.choice(lado.mao)
                lado.mao.remove(x)
                self._aplicar_descarte(x, p)
                guard[p] = x
    elif t == "seventhcosmos":
        usados = {g.nome for g in self.frentes}
        opts = [k for k, v in FRENTES.items() if k not in usados and v[0] != "seventhcosmos"]
        rng.shuffle(opts)
        for j in range(3):
            if not opts:
                break
            k = opts.pop()
            fj = self.frentes[j]
            if fj.tipo == "destruida":
                continue
            if fj.revelada:
                self.reescrever(j, k, *FRENTES[k])
            else:
                fj.nome, fj.tipo, fj.texto = k, FRENTES[k][0], FRENTES[k][1]
    elif t == "parkerindustries":
        for lado in self.lados:
            lado.extra += 2
    elif t == "timetheater":
        g = _nv_estado(f, "tt", lambda: [True, True])
    elif t == "ebonshire":
        pass


def _nv_after_play(self, c, i, p):
    t = self.tipo(i)
    f = self.frentes[i]
    q = 1 - p
    if c not in f.cartas[p]:
        return
    if t == "abbey":
        feito = _nv_estado(f, "abbey", lambda: [False, False])
        if not any(feito) and len(f.cartas[p]) == 2:
            feito[p] = True
            self.lados[p].comprar()
    elif t == "clubhouse":
        feito = _nv_estado(f, "club", lambda: [False, False])
        if not feito[p] and len(f.cartas[p]) >= self.limite(i):
            feito[p] = True
            for x, j, s in _nv_todas(self):
                if s == p and j != i:
                    self._empoderar(x, 1, s)
    elif t == "feast":
        for lado in self.lados:
            lado.extra += 1
    elif t == "josies":
        reg = _nv_estado(f, "josie", dict)
        k = (self.turno, p)
        reg.setdefault(k, []).append(c)
        if len(reg[k]) == 2:
            for x in reg[k]:
                if x in f.cartas[p]:
                    self._empoderar(x, 2, p)
    elif t == "ottoslab":
        feito = _nv_estado(f, "otto", lambda: [False, False])
        if not feito[p]:
            feito[p] = True
            mao = self.lados[q].mao
            if mao and self.cabe(i, q):
                x = self.rng.choice(mao)
                mao.remove(x)
                if not self.colocar(x, q, i):
                    mao.append(x)
    elif t == "ourladyofsaints":
        feito = _nv_estado(f, "saints", lambda: [False, False])
        if not feito[p] and len(f.cartas[p]) >= self.limite(i):
            feito[p] = True
            _nv_symbiote(self, i, p)
    elif t == "undeadmetropolis":
        _nv_horde(self, p, 1)
    elif t == "sanctuminfinitum":
        guard = _nv_estado(f, "inf", lambda: [None, None])
        if guard[p] is not None and len(f.cartas[p]) >= self.limite(i):
            x = guard[p]
            guard[p] = None
            x.bonus += 5
            self.add_to_hand(x, p)


def _nv_end_turn(self):
    n = self.turno
    rng = self.rng
    for i, f in enumerate(self.frentes):
        t = self.tipo(i)
        if not t or t == "destruida":
            continue
        if t == "deadlands":
            for p in (0, 1):
                _nv_horde(self, p, 1)
        if n == 3 and t == "asgardbesieged":
            a, b = self.total(i, 0), self.total(i, 1)
            if a != b:
                w = 0 if a > b else 1
                self.criar("The Destroyer", 8, w, i, custo=6)
        if n == 4:
            if t == "sakaargrandprix":
                a, b = self.total(i, 0), self.total(i, 1)
                if a != b:
                    self.lados[0 if a > b else 1].max_bonus += 1
            elif t == "klyntar":
                for p in (0, 1):
                    _nv_symbiote(self, i, p)
            elif t == "celestialcircuit":
                for p in (0, 1):
                    if self.total(i, p) >= 12:
                        for x in self.lados[p].mao:
                            x.custo = max(0, x.custo - 1)
            elif t == "valhalla":
                for p in (0, 1):
                    for x in list(f.cartas[p]):
                        if (x.efeito or "").startswith("r_") and not x.silenciado and x in f.cartas[p]:
                            self.revelar(x, i, p)
        if n == 5 and t == "eternalsark":
            for j in range(3):
                if j != i and self.frentes[j].tipo != "destruida":
                    self.reescrever(j, "Flooded", "bloqueado", "Cards can't be played here.")
