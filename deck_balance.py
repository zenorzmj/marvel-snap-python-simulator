"""Ten-deck round-robin balance check. Run: python deck_balance.py [repeats] [seed]"""
import random, sys
from collections import defaultdict
import simular
from cartas import BARALHOS, CATALOGO
import json, os
_CUSTOM = os.path.join(os.path.dirname(__file__) or ".", "custom_decks.json")
if os.path.isfile(_CUSTOM):
    try:
        _data = json.load(open(_CUSTOM, encoding="utf-8"))
        for _name, _cards in _data.items():
            if isinstance(_cards, list) and len(_cards) == 12 and all(c in CATALOGO for c in _cards):
                BARALHOS[_name] = _cards
    except Exception:
        pass

repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 3
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261217
names = list(BARALHOS)
score = defaultdict(lambda: [0, 0])
errors = 0
matches = 0
for i, name_a in enumerate(names):
    for j, name_b in enumerate(names):
        for rep in range(repeats):
            for side in (0, 1):
                deck0, deck1 = (BARALHOS[name_a], BARALHOS[name_b]) if side == 0 else (BARALHOS[name_b], BARALHOS[name_a])
                result = simular.partida(deck0, deck1, 2, 2, seed * 100000 + i * 10000 + j * 100 + rep * 2 + side, checar=True)
                errors += bool(result['erros'])
                matches += 1
                winner = result['venc']
                score[name_a][0] += 1
                score[name_b][0] += 1
                if winner is None:
                    score[name_a][1] += .5
                    score[name_b][1] += .5
                elif (winner == 0) == (side == 0):
                    score[name_a][1] += 1
                else:
                    score[name_b][1] += 1
print(f"THREE FRONTS 10-DECK BALANCE CHECK | {matches} games | seed {seed} | clean {matches-errors}/{matches}")
for name in names:
    n, wins = score[name]
    print(f"{name:22s} {wins/n:.1%} ({n} deck appearances)")
