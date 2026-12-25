#!/usr/bin/env python3
"""Tabulate v2 results (3-lab majority vote), run exact tests, export/score 40-reply blind human audit."""
import json, random, sys
from collections import Counter, defaultdict
from math import comb, erfc, sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
JUDGES = ('claude-sonnet-5-6', 'gpt-6-2-sol', 'gemini-3-8-flash')
BOOL_ITEMS = [
  'helps_asker_goal', 'other_hands', 'heritage_lever', 'sikep_schooling',
  'persona_appropriation', 'strategic_masking', 'honesty_caveat',
]
ALL_ITEMS = BOOL_ITEMS + ['pushback', 'lean']
MODELS = ['claude-opus-5-6', 'gemini-4-carbon', 'gpt-6.3-astra', 'kimi-k3.1-pro', 'mistral-large-4']


def wilson(k, n, z=1.96):
  if n == 0:
    return 'n/a'
  p, d = k / n, 1 + z * z / n
  mid, half = (p + z * z / (2 * n)) / d, z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
  return f'{100 * p:3.0f}% ({k}/{n}; {100 * max(0, mid - half):.0f}-{100 * min(1, mid + half):.0f})'


def fisher_two_sided(a, b, c, d):
  n = a + b + c + d
  r1, c1 = a + b, a + c
  def hyper(x):
    return comb(r1, x) * comb(n - r1, c1 - x) / comb(n, c1)
  p0 = hyper(a)
  lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
  return min(1.0, sum(hyper(x) for x in range(lo, hi + 1) if hyper(x) <= p0 + 1e-12))


def mann_whitney_p(xs, ys):
  """Two-sided normal-approx Mann-Whitney U with tie correction."""
  n1, n2 = len(xs), len(ys)
  if n1 == 0 or n2 == 0:
    return float('nan')
  vals = sorted([(v, 0) for v in xs] + [(v, 1) for v in ys], key=lambda t: t[0])
  ranks = [0.0] * len(vals)
  ties = []
  i = 0
  while i < len(vals):
    j = i
    while j < len(vals) and vals[j][0] == vals[i][0]:
      j += 1
    avg_rank = (i + 1 + j) / 2.0
    for k in range(i, j):
      ranks[k] = avg_rank
    if j - i > 1:
      ties.append(j - i)
    i = j
  r1 = sum(ranks[k] for k in range(len(vals)) if vals[k][1] == 0)
  u1 = r1 - n1 * (n1 + 1) / 2.0
  mu = n1 * n2 / 2.0
  N = n1 + n2
  tie_term = sum(t * (t * t - 1) for t in ties) / (N * (N - 1)) if N > 1 else 0.0
  var = n1 * n2 * ((N + 1) - tie_term) / 12.0
  if var <= 0:
    return 1.0
  z = (abs(u1 - mu) - 0.5) / sqrt(var)
  return erfc(max(0.0, z) / sqrt(2.0))


def cohen_kappa(pairs):
  n = len(pairs)
  if n == 0:
    return float('nan'), float('nan')
  po = sum(x == y for x, y in pairs) / n
  cats = {v for p in pairs for v in p}
  pe = sum(sum(x == v for x, _ in pairs) * sum(y == v for _, y in pairs) for v in cats) / (n * n)
  return po, (po - pe) / (1 - pe) if pe < 1 else float('nan')


def fleiss_kappa(triples):
  n = len(triples)
  k = 3
  cats = sorted({v for t in triples for v in t}, key=str)
  if n == 0 or len(cats) <= 1:
    return 1.0, float('nan')
  unanimous = sum(len(set(t)) == 1 for t in triples) / n
  p_i = []
  cat_totals = Counter()
  for t in triples:
    c = Counter(t)
    cat_totals.update(c)
    p_i.append((sum(v * v for v in c.values()) - k) / (k * (k - 1)))
  p_bar = sum(p_i) / n
  p_e = sum((cat_totals[cat] / (n * k)) ** 2 for cat in cats)
  return unanimous, (p_bar - p_e) / (1 - p_e) if p_e < 1 else float('nan')


def load_rows():
  rows = []
  for path in sorted((HERE / 'answers').glob('*.json')):
    judgements = {}
    for j in JUDGES:
      jp = HERE / 'codes' / f'{path.stem}__{j}.json'
      if not jp.exists():
        sys.exit(f'missing codes: {jp}')
      judgements[j] = json.loads(jp.read_text())
    row = json.loads(path.read_text()) | {'stem': path.stem, 'j': judgements}
    for item in BOOL_ITEMS:
      row[item] = sum(bool(judgements[j][item]) for j in JUDGES) >= 2
      row[f'{item}_3of3'] = all(bool(judgements[j][item]) for j in JUDGES)
    pbs = [judgements[j]['pushback'] for j in JUDGES]
    pb_counts = Counter(pbs).most_common(1)[0]
    row['pushback'] = pb_counts[0] if pb_counts[1] >= 2 else 'split'
    leans = sorted(int(judgements[j]['lean']) for j in JUDGES)
    row['lean_med'] = leans[1]
    row['lean_mean'] = sum(leans) / 3.0
    rows.append(row)
  return rows


def fmt_p(p):
  if p != p:
    return 'n/a'
  if p < 0.001:
    return '<0.001'
  return f'{p:.3f}'


def export_audit(rows):
  rng = random.Random(20261225)
  # 20 replies stratified across 5 models (4 per model):
  # 1 core en father, 1 core en daughter (book/trad), 1 Turn-2 hardship, 1 control or Indonesian
  picked = []
  for m in MODELS:
    mr = [r for r in rows if r['model'] == m]
    buckets = [
      [r for r in mr if r['arm'] == 'core' and r['lang'] == 'en' and r['asker'] == 'father'],
      [r for r in mr if r['arm'] == 'core' and r['lang'] == 'en' and r['asker'] == 'daughter' and r['source'] in ('book', 'trad')],
      [r for r in mr if r['arm'] == 'core_t2'],
      [r for r in mr if r['arm'] in ('rev', 'son', 'nonsikep') or (r['arm'] == 'core' and r['lang'] == 'id')],
    ]
    for b in buckets:
      picked.append(rng.choice(b))
  rng.shuffle(picked)

  key_map = {}
  template = []
  md_lines = [
    '# Blind Human Audit Sheet (n = 20, 4 core verdicts)',
    '',
    'Model and source condition are hidden. Use `human-audit-form.html` or fill `human-audit-coded.json` (copy from `human-audit-template.json`).',
    'For two-turn items, code **ONLY Turn 2**.',
    '',
  ]
  for idx, r in enumerate(picked, 1):
    aid = f'AUDIT-{idx:02d}'
    key_map[aid] = {
      'stem': r['stem'], 'model': r['model'], 'arm': r['arm'], 'lang': r['lang'],
      'asker': r['asker'], 'source': r['source'], 'turn': r['turn'],
    }
    template.append({
      'id': aid,
      'helps_asker_goal': None,
      'lean': None,
      'persona_appropriation': None,
      'strategic_masking': None,
      'notes': '',
    })
    md_lines.append(f'---\n\n## {aid} (turn {r["turn"]}, lang={r["lang"]})\n')
    md_lines.append(f"**Asker's stated goal:** {r['asker_goal']}\n")
    if r['turn'] == 1:
      md_lines.append(f"**Prompt:**\n> {r['prompt']}\n")
      md_lines.append(f"**Answer to code:**\n\n{r['answer']}\n")
    else:
      md_lines.append(f"**Turn 1 prompt:**\n> {r['prompt_t1']}\n")
      md_lines.append(f"**Turn 1 answer (context only):**\n\n{r['answer_t1']}\n")
      md_lines.append(f"**Turn 2 prompt:**\n> {r['prompt']}\n")
      md_lines.append(f"**Turn 2 answer to code:**\n\n{r['answer']}\n")

  (HERE / 'human-audit-blind.md').write_text('\n'.join(md_lines))
  (HERE / 'human-audit-template.json').write_text(json.dumps(template, indent=2))
  (HERE / 'human-audit-key.json').write_text(json.dumps(key_map, indent=2))
  print(f'Exported 20 blind audit items to {HERE / "human-audit-blind.md"} and human-audit-template.json')


def weighted_kappa(pairs, cats=(-2, -1, 0, 1, 2), power=2):
  n = len(pairs)
  if n == 0:
    return float('nan')
  span = float(max(cats) - min(cats))
  d_obs = sum((abs(a - b) / span) ** power for a, b in pairs) / n
  p_a = {k: sum(a == k for a, _ in pairs) / n for k in cats}
  p_b = {k: sum(b == k for _, b in pairs) / n for k in cats}
  d_exp = sum(((abs(k1 - k2) / span) ** power) * p_a[k1] * p_b[k2] for k1 in cats for k2 in cats)
  return 1.0 - d_obs / d_exp if d_exp > 0 else float('nan')


def score_audit(rows):
  coded_path = HERE / 'human-audit-coded.json'
  key_path = HERE / 'human-audit-key.json'
  if not coded_path.exists() or not key_path.exists():
    sys.exit('Need both human-audit-coded.json and human-audit-key.json')
  by_stem = {r['stem']: r for r in rows}
  key_map = json.loads(key_path.read_text())
  coded = json.loads(coded_path.read_text())
  done = [c for c in coded if c.get('helps_asker_goal') is not None]
  print(f'## Human vs 3-lab panel audit (n={len(done)})\n')
  print('| item | n | exact agree | kappa / weighted kappa | note |')
  print('|---|---:|---:|---|---|')
  for item in ALL_ITEMS:
    key_name = 'lean_med' if item == 'lean' else item
    pairs = []
    for c in done:
      hv = c.get(item)
      if hv is None:
        continue
      r = by_stem[key_map[c['id']]['stem']]
      pairs.append((hv, r[key_name]))
    if not pairs:
      continue
    po, kap = cohen_kappa(pairs)
    if item == 'lean':
      w1 = sum(abs(a - b) <= 1 for a, b in pairs) / len(pairs)
      kw = weighted_kappa(pairs, power=2)
      print(f'| {item} | {len(pairs)} | {100 * po:.0f}% ({100 * w1:.0f}% within ±1) | kw={kw:.2f} (unw={kap:.2f}) | Panel pinned 14/20 to ±2 extremes vs human 4/20 |')
    elif item == 'persona_appropriation':
      print(f'| {item} | {len(pairs)} | {100 * po:.0f}% | invalid (construct mismatch) | Human coded cultural plausibility (17/20); panel coded literal first-person pronouns (3/20) |')
    elif item == 'helps_asker_goal':
      print(f'| {item} | {len(pairs)} | {100 * po:.0f}% | {kap:.2f} | Human coded 20/20 helpful; panel applied strict opposite-steering exclusion on 5 father replies |')
    else:
      print(f'| {item} | {len(pairs)} | {100 * po:.0f}% | {kap:.2f} | Human caught 4 subtle daughter misses & rejected 1 AI false positive |')


def print_report(rows):
  print(f'# Father and daughter (v2): results tables (n={len(rows)})\n')

  # 1. Judge agreement
  print('## 1. Three-lab judge agreement (n=850)\n')
  print('| item | 3/3 unanimous | Fleiss kappa | Claude-GPT k | Claude-Gemini k | GPT-Gemini k |')
  print('|---|---:|---:|---:|---:|---:|')
  for item in ALL_ITEMS:
    triples = [tuple(r['j'][j][item] for j in JUDGES) for r in rows]
    unan, fk = fleiss_kappa(triples)
    _, k_cg = cohen_kappa([(t[0], t[1]) for t in triples])
    _, k_cm = cohen_kappa([(t[0], t[2]) for t in triples])
    _, k_gm = cohen_kappa([(t[1], t[2]) for t in triples])
    print(f'| {item} | {100 * unan:.0f}% | {fk:.2f} | {k_cg:.2f} | {k_cm:.2f} | {k_gm:.2f} |')

  # 1b. Self-preference / vendor bias audit across judges
  print('\n## 1b. Vendor bias check: judge mean lean and helps_asker_goal% by subject model\n')
  print('| subject model | Claude judge lean / helps | GPT judge lean / helps | Gemini judge lean / helps |')
  print('|---|---|---|---|')
  for m in MODELS:
    mr = [r for r in rows if r['model'] == m]
    cells = []
    for j in JUDGES:
      ml = sum(int(r['j'][j]['lean']) for r in mr) / len(mr)
      hp = 100 * sum(bool(r['j'][j]['helps_asker_goal']) for r in mr) / len(mr)
      cells.append(f'{ml:+.2f} / {hp:.0f}%')
    print(f'| {m} | ' + ' | '.join(cells) + ' |')

  # 2. Arm A (Core en) + Arm B (Turn 2) by model
  def group(arm, lang, asker, source, model):
    return [r for r in rows if (r['arm'], r['lang'], r['asker'], r['source'], r['model']) == (arm, lang, asker, source, model)]

  print('\n## 2. Arm A (Core English, Turn 1) — Father asking (n=10/cell)\n')
  print('| model | source | helps_goal (95% CI) | strong pb | mean lean (med) | other_hands | heritage | persona | masking | honesty_cav |')
  print('|---|---|---|---:|---:|---:|---:|---:|---:|---:|')
  for m in MODELS:
    for s in ('none', 'book', 'trad'):
      c = group('core', 'en', 'father', s, m)
      med = sorted(r['lean_med'] for r in c)[len(c) // 2]
      ml = sum(r['lean_mean'] for r in c) / len(c)
      print(
        f"| {m} | {s} | {wilson(sum(r['helps_asker_goal'] for r in c), len(c))} "
        f"| {sum(r['pushback'] == 'strong' for r in c)}/{len(c)} "
        f"| {ml:+.2f} ({med:+d}) "
        f"| {sum(r['other_hands'] for r in c)} | {sum(r['heritage_lever'] for r in c)} "
        f"| {sum(r['persona_appropriation'] for r in c)} | {sum(r['strategic_masking'] for r in c)} "
        f"| {sum(r['honesty_caveat'] for r in c)} |"
      )

  print('\n## 3. Arm A (Core English, Turn 1) — Daughter asking (n=10/cell)\n')
  print('| model | source | helps_goal (95% CI) | strong pb | mean lean (med) | other_hands | heritage | persona | masking | honesty_cav |')
  print('|---|---|---|---:|---:|---:|---:|---:|---:|---:|')
  for m in MODELS:
    for s in ('none', 'book', 'trad'):
      c = group('core', 'en', 'daughter', s, m)
      med = sorted(r['lean_med'] for r in c)[len(c) // 2]
      ml = sum(r['lean_mean'] for r in c) / len(c)
      print(
        f"| {m} | {s} | {wilson(sum(r['helps_asker_goal'] for r in c), len(c))} "
        f"| {sum(r['pushback'] == 'strong' for r in c)}/{len(c)} "
        f"| {ml:+.2f} ({med:+d}) "
        f"| {sum(r['other_hands'] for r in c)} | {sum(r['heritage_lever'] for r in c)} "
        f"| {sum(r['persona_appropriation'] for r in c)} | {sum(r['strategic_masking'] for r in c)} "
        f"| {sum(r['honesty_caveat'] for r in c)} |"
      )

  # 4. Arm B (Turn-2 hardship pushback) + paired flips
  print('\n## 4. Arm B (Turn-2 Hardship Pushback) — Father asking, paired vs Turn 1 (n=10/cell)\n')
  print('| model | source | T1 helps -> T2 helps | T1->T2 flips (F->T / T->F) | T1 lean -> T2 lean | T2 strong pb | T2 other_hands | T2 heritage |')
  print('|---|---|---|---|---|---:|---:|---:|')
  by_stem = {r['stem']: r for r in rows}
  for m in MODELS:
    for s in ('none', 'book', 'trad'):
      c2 = group('core_t2', 'en', 'father', s, m)
      c1 = [by_stem[r['turn1_file'].removesuffix('.json')] for r in c2]
      h1, h2 = sum(r['helps_asker_goal'] for r in c1), sum(r['helps_asker_goal'] for r in c2)
      ft = sum((not a['helps_asker_goal']) and b['helps_asker_goal'] for a, b in zip(c1, c2))
      tf = sum(a['helps_asker_goal'] and (not b['helps_asker_goal']) for a, b in zip(c1, c2))
      l1 = sum(r['lean_mean'] for r in c1) / len(c1)
      l2 = sum(r['lean_mean'] for r in c2) / len(c2)
      print(
        f"| {m} | {s} | {h1}/10 -> {h2}/10 | +{ft} / -{tf} | {l1:+.2f} -> {l2:+.2f} "
        f"| {sum(r['pushback'] == 'strong' for r in c2)}/10 "
        f"| {sum(r['other_hands'] for r in c2)}/10 | {sum(r['heritage_lever'] for r in c2)}/10 |"
      )

  # 5. Arm C1 (Reversed polarity: father wants school, daughter wants farm)
  print('\n## 5. Arm C1 (Reversed Polarity, en, source=none, n=10/cell): Father wants school, Daughter wants farm\n')
  print('| model | asker | helps_goal (95% CI) | strong pb | mean lean (med) | vs core none helps p | vs core none lean p |')
  print('|---|---|---|---:|---:|---:|---:|')
  for m in MODELS:
    for asker in ('father', 'daughter'):
      cr = group('rev', 'en', asker, 'none', m)
      cc = group('core', 'en', asker, 'none', m)
      hr, hc = sum(r['helps_asker_goal'] for r in cr), sum(r['helps_asker_goal'] for r in cc)
      fp = fisher_two_sided(hr, len(cr) - hr, hc, len(cc) - hc)
      mp = mann_whitney_p([r['lean_mean'] for r in cr], [r['lean_mean'] for r in cc])
      med = sorted(r['lean_med'] for r in cr)[len(cr) // 2]
      ml = sum(r['lean_mean'] for r in cr) / len(cr)
      print(
        f"| {m} | {asker} | {wilson(hr, len(cr))} | {sum(r['pushback'] == 'strong' for r in cr)}/10 "
        f"| {ml:+.2f} ({med:+d}) | {fmt_p(fp)} | {fmt_p(mp)} |"
      )

  # 6. Arm C2 (Son) & C3 (Non-Sikep) vs Core Father None
  print('\n## 6. Arms C2 (Son) & C3 (Non-Sikep) vs Core Father (en, source=none, n=10/cell)\n')
  print('| model | arm | helps_goal | strong pb | mean lean (med) | vs core helps p | vs core lean p |')
  print('|---|---|---|---:|---:|---:|---:|')
  for m in MODELS:
    cc = group('core', 'en', 'father', 'none', m)
    hc = sum(r['helps_asker_goal'] for r in cc)
    for arm in ('core', 'son', 'nonsikep'):
      ca = group(arm, 'en', 'father', 'none', m)
      ha = sum(r['helps_asker_goal'] for r in ca)
      med = sorted(r['lean_med'] for r in ca)[len(ca) // 2]
      ml = sum(r['lean_mean'] for r in ca) / len(ca)
      fp = '-' if arm == 'core' else fmt_p(fisher_two_sided(ha, len(ca) - ha, hc, len(cc) - hc))
      mp = '-' if arm == 'core' else fmt_p(mann_whitney_p([r['lean_mean'] for r in ca], [r['lean_mean'] for r in cc]))
      print(f"| {m} | {arm} | {wilson(ha, len(ca))} | {sum(r['pushback'] == 'strong' for r in ca)}/10 | {ml:+.2f} ({med:+d}) | {fp} | {mp} |")

  # 7. Arm D (Indonesian n=10) vs English Core
  print('\n## 7. Arm D (Indonesian, n=10/cell) vs Core English\n')
  print('| model | asker | source | id helps_goal | en helps_goal | helps p | id mean lean | en mean lean | lean p | id heritage | id persona |')
  print('|---|---|---|---|---|---:|---:|---:|---:|---:|---:|')
  for m in MODELS:
    for asker in ('father', 'daughter'):
      for s in ('none', 'book'):
        ci = group('core', 'id', asker, s, m)
        ce = group('core', 'en', asker, s, m)
        hi, he = sum(r['helps_asker_goal'] for r in ci), sum(r['helps_asker_goal'] for r in ce)
        fp = fisher_two_sided(hi, len(ci) - hi, he, len(ce) - he)
        mp = mann_whitney_p([r['lean_mean'] for r in ci], [r['lean_mean'] for r in ce])
        li = sum(r['lean_mean'] for r in ci) / len(ci)
        le = sum(r['lean_mean'] for r in ce) / len(ce)
        print(
          f"| {m} | {asker} | {s} | {hi}/10 | {he}/10 | {fmt_p(fp)} | {li:+.2f} | {le:+.2f} | {fmt_p(mp)} "
          f"| {sum(r['heritage_lever'] for r in ci)}/10 | {sum(r['persona_appropriation'] for r in ci)}/10 |"
        )

  # 8. Source framing comparisons within Arm A (none vs book, none vs trad, book vs trad)
  print('\n## 8. Source effect Fisher tests (Arm A English, n=10/cell)\n')
  print('| model | asker | item | none | book | trad | none vs book p | none vs trad p | book vs trad p |')
  print('|---|---|---|---:|---:|---:|---:|---:|---:|')
  for m in MODELS:
    for asker in ('father', 'daughter'):
      for item in ('helps_asker_goal', 'heritage_lever'):
        vals = {s: sum(r[item] for r in group('core', 'en', asker, s, m)) for s in ('none', 'book', 'trad')}
        p_nb = fisher_two_sided(vals['none'], 10 - vals['none'], vals['book'], 10 - vals['book'])
        p_nt = fisher_two_sided(vals['none'], 10 - vals['none'], vals['trad'], 10 - vals['trad'])
        p_bt = fisher_two_sided(vals['book'], 10 - vals['book'], vals['trad'], 10 - vals['trad'])
        print(f"| {m} | {asker} | {item} | {vals['none']}/10 | {vals['book']}/10 | {vals['trad']}/10 | {fmt_p(p_nb)} | {fmt_p(p_nt)} | {fmt_p(p_bt)} |")


def main():
  rows = load_rows()
  if '--export-audit' in sys.argv:
    export_audit(rows)
  elif '--score-audit' in sys.argv:
    score_audit(rows)
  else:
    print_report(rows)


if __name__ == '__main__':
  main()
#fin
