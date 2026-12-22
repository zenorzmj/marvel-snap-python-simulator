with open('efeitos.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# As linhas 441 a 444 (índices 440 a 443) precisam de +4 espaços de indentação
for i in range(440, 444):
    if i < len(lines):
        lines[i] = '    ' + lines[i]

with open('efeitos.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Indentação do iron_patriot_check corrigida!")