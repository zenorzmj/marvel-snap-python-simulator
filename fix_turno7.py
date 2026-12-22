with open('efeitos.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Bug: linha 559 não verifica se o local está destruído
old_line = '        if any(f.revelada and f.tipo == "turno7" for f in self.frentes):'
new_line = '        if any(f.revelada and f.tipo != "destruida" and f.tipo == "turno7" for f in self.frentes):'

if old_line in text:
    text = text.replace(old_line, new_line)
    with open('efeitos.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Bug do turno7 corrigido!")
else:
    print("Linha não encontrada. Verifique o código.")