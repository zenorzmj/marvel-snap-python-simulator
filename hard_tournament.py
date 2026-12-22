"""Balanced 10-deck tournament vs Hard CPU; no bonus energy or hidden-plan peeking.
Run: python hard_tournament.py [games_per_pair_seat] [seed]
Default: one match each side/seat for every ordered deck matchup (450 total).
"""
import itertools, json, random, sys, time
from collections import defaultdict
import simular
from cartas import BARALHOS

reps = int(sys.argv[1]) if len(sys.argv) > 1 else 1
seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 20261216
names = list(BARALHOS)
rows = []
hard_stats = defaultdict(lambda: [0, 0.0])
medium_stats = defaultdict(lambda: [0, 0.0])
matchup = defaultdict(lambda: [0, 0.0])
seat = [0, 0]
errors = 0
start = time.time()

# For every deck pairing, test Hard with each deck in both seats.
for i, hard_name in enumerate(names):
    for j, medium_name in enumerate(names):
        for rep in range(reps):
            for hard_side in (0, 1):
                d0 = BARALHOS[hard_name] if hard_side == 0 else BARALHOS[medium_name]
                d1 = BARALHOS[medium_name] if hard_side == 0 else BARALHOS[hard_name]
                n0, n1 = (3, 2) if hard_side == 0 else (2, 3)
                seed = seed0 * 100000 + i * 10000 + j * 100 + rep * 2 + hard_side
                r = simular.partida(d0, d1, n0, n1, seed, checar=True)
                errors += bool(r['erros'])
                hard_win = (r['venc'] == hard_side) or (r['venc'] is None)
                # Ties count as half a win in the rates.
                score = 0.5 if r['venc'] is None else float(r['venc'] == hard_side)
                hard_stats[hard_name][0] += 1
                hard_stats[hard_name][1] += score
                medium_stats[medium_name][0] += 1
                medium_stats[medium_name][1] += 1 - score
                matchup[(hard_name, medium_name)][0] += 1
                matchup[(hard_name, medium_name)][1] += score
                seat[hard_side] += score
                rows.append(dict(hard_deck=hard_name, medium_deck=medium_name,
                                 hard_side=hard_side, winner=r['venc'], turns=r['turnos'],
                                 clean=not r['erros']))

total = len(rows)
report = []
report.append('THREE FRONTS — HARD BOT 10-DECK TOURNAMENT')
report.append('=' * 55)
report.append(f'Matches: {total} | reps per matchup/seat: {reps} | seed: {seed0}')
report.append('Hard rules: same energy as player; no hidden-plan peeking; Hard CPU beam-search plays.')
report.append(f'Clean games: {total-errors}/{total} | Runtime: {time.time()-start:.1f}s')
report.append(f'Hard overall win rate (ties half): {sum(v[1] for v in hard_stats.values())/total:.1%}')
report.append(f'Hard seat 1 win score: {seat[0]/(total/2):.1%} | Hard seat 2 win score: {seat[1]/(total/2):.1%}')
report.append('\nHARD BOT DECK WIN RATES (vs Medium):')
for name, (n,w) in sorted(hard_stats.items(), key=lambda x: x[1][1]/x[1][0], reverse=True):
    report.append(f'  {name:<22} {w/n:.1%} ({n} games)')
report.append('\nMEDIUM PLAYER DECK WIN RATES (vs Hard):')
for name, (n,w) in sorted(medium_stats.items(), key=lambda x: x[1][1]/x[1][0], reverse=True):
    report.append(f'  {name:<22} {w/n:.1%} ({n} games)')
report.append('\nHARD DECK MATCHUP MATRIX (Hard deck row vs Medium deck column):')
report.append('  ' + ' '.join(f'{n[:7]:>7}' for n in names))
for a in names:
    report.append(f'{a[:7]:<8}' + ' '.join(f'{matchup[(a,b)][1]/matchup[(a,b)][0]:7.0%}' for b in names))
report.append('\nNo card stat changes applied automatically: deck-level results require interpretation before altering individual cards.')
text='\n'.join(report)
with open(f'HARD_TOURNAMENT_REPORT_{seed0}.txt','w',encoding='utf-8') as f: f.write(text)
with open(f'HARD_TOURNAMENT_RAW_{seed0}.json','w',encoding='utf-8') as f: json.dump(rows,f,indent=2)
print(text)
