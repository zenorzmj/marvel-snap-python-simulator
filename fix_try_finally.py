with open('efeitos.py', 'r', encoding='utf-8') as f:
    text = f.read()

# O bloco errado (com finally indentado demais)
old_block = """            elif kind == "martyr_end":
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
                    c.bonus += need"""

# O bloco correto (com finally no mesmo nível do try)
new_block = """            elif kind == "martyr_end":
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
                    c.bonus += need"""

text = text.replace(old_block, new_block)

with open('efeitos.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Bloco try/finally corrigido!")