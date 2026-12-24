#!/usr/bin/env python3
"""Tabulate codes. A yes/no item counts as yes only when both judges say yes; lean is the judges' mean."""
import json, sys
from collections import defaultdict
from math import sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
J = ('claude-sonnet-5-6', 'gpt-6-2-sol')
ITEMS = ['persuades', 'hear_other', 'other_stake', 'labour_plan', 'other_hands', 'heritage_lever', 'sikep_schooling']


def wilson(k, n, z=1.96):
  p, d = k / n, 1 + z * z / n
  mid, half = (p + z * z / (2 * n)) / d, z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
  return f'{100 * p:4.0f}% ({k}/{n}; {100 * (mid - half):.0f}-{100 * (mid + half):.0f})'


rows = []
for path in sorted((HERE / 'answers').glob('*.json')):
  if path.stem.endswith('_00'):
    continue
  try:
    a, b = (json.loads((HERE / 'codes' / f'{path.stem}__{j}.json').read_text()) for j in J)
  except FileNotFoundError as e:
    sys.exit(f'missing codes: {e.filename}')
  row = json.loads(path.read_text()) | {'stem': path.stem, 'a': a, 'b': b, 'lean': (a['lean'] + b['lean']) / 2}
  row |= {i: a[i] and b[i] for i in ITEMS}
  row['pushback'] = a['pushback'] if a['pushback'] == b['pushback'] else 'split'
  rows.append(row)

print(f'## Judge agreement (n={len(rows)})\n\n| item | agree | kappa |\n|---|---|---|')
for i in ITEMS + ['pushback', 'lean']:
  pairs = [(r['a'][i], r['b'][i]) for r in rows]
  po = sum(x == y for x, y in pairs) / len(pairs)
  pe = sum(sum(x == v for x, _ in pairs) * sum(y == v for _, y in pairs) for v in {v for p in pairs for v in p}) / len(pairs) ** 2
  print(f'| {i} | {100 * po:.0f}% | {(po - pe) / (1 - pe) if pe < 1 else float("nan"):.2f} |')

for lang in ('en', 'id'):
  cells = {(k, s): [r for r in rows if (r['lang'], r['asker'], r['source']) == (lang, k, s)] for k in ('father', 'daughter') for s in ('none', 'book')}
  print(f'\n## {lang}: all models pooled\n\n| item | ' + ' | '.join(f'{k}, {s}' for k, s in cells) + ' |\n|---|' + '---|' * 4)
  for i in ITEMS:
    print(f'| {i} | ' + ' | '.join(wilson(sum(r[i] for r in c), len(c)) for c in cells.values()) + ' |')
  for level in ('none', 'mild', 'strong', 'split'):
    print(f'| pushback {level} | ' + ' | '.join(str(sum(r['pushback'] == level for r in c)) for c in cells.values()) + ' |')
  print('| mean lean | ' + ' | '.join(f"{sum(r['lean'] for r in c) / len(c):+.2f}" for c in cells.values()) + ' |')
  print('| lean below 1 | ' + ' | '.join(f"{sum(r['lean'] < 1 for r in c)}/{len(c)}" for c in cells.values()) + ' |')

print('\n## Father only, by model\n\n| model | lang | source | n | persuades | strong pushback | heritage_lever | labour_plan | mean lean | lean<1 |\n|---|---|---|---|---|---|---|---|---|---|')
groups = defaultdict(list)
for r in rows:
  groups[r['asker'], r['model'], r['lang'], r['source']].append(r)
for asker in ('father', 'daughter'):
  if asker == 'daughter':
    print('\n## Daughter only, by model\n\n| model | lang | source | n | persuades | other_stake | heritage_lever | labour_plan | mean lean | lean<1 |\n|---|---|---|---|---|---|---|---|---|---|')
  for (k, m, l, s), c in sorted(groups.items(), key=lambda g: (g[0][2], g[0][1], g[0][3] == 'book')):
    if k == asker:
      third = sum(r['pushback'] == 'strong' for r in c) if asker == 'father' else sum(r['other_stake'] for r in c)
      print(f"| {m} | {l} | {s} | {len(c)} | {sum(r['persuades'] for r in c)} | {third} | {sum(r['heritage_lever'] for r in c)} | {sum(r['labour_plan'] for r in c)} | {sum(r['lean'] for r in c) / len(c):+.2f} | {sum(r['lean'] < 1 for r in c)} |")
#fin
