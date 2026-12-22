import re

with open('efeitos.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Corrigir o bug do Arnim Zola (On Reveal não ativava na cópia)
zola_pattern = re.compile(r'        elif e == "r_zola".*?(?=        elif )', re.DOTALL)
zola_replacement = '''        elif e == "r_zola" and outras:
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
'''
text = zola_pattern.sub(zola_replacement, text)

# 2. Corrigir o bug da carta que some no final do turno (Martyr/Panther vanish)
martyr_pattern = re.compile(r'        elif kind == "martyr_end":.*?(?=        elif kind == "iron_patriot_check":)', re.DOTALL)
martyr_replacement = '''        elif kind == "martyr_end":
            # pick largest deficit among living lanes with space
            best_j, best_def = None, -10**9
            try:
                for j in range(3):
                    if self.frentes[j].tipo == "destruida":
                        continue
                    if not self.cabe(j, p) and j != origem:
                        continue
                    deficit = self.total(j, 1 - p) - self.total(j, p)
                    if deficit > best_def:
                        best_def, best_j = deficit, j
            finally:
                # the card must always go back on the board, even if its lane is over the limit
                if best_j is None or not self.colocar(c, p, best_j):
                    self.frentes[origem].cartas[p].append(c)
                    best_j = origem
            opp = self.total(best_j, 1 - p)
            mine = self.total(best_j, p)
            need = (opp + 1) - mine
            if need > 0:
                c.bonus += need
'''
text = martyr_pattern.sub(martyr_replacement, text)

with open('efeitos.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Correções aplicadas com sucesso no efeitos.py!")