# Experiments

Empirical studies accompanying *In search of dharma: What holds a life, a people, a world together?* (Gary Dean / Biksu Okusi, Tuwhiri, 2026) and the essay *Whose Dharma Is AI Learning?*

| Study | Date | Scope | Status | Interactive viewer |
|---|---|---|---|---|
| [`father-daughter-v2/`](father-daughter-v2/) | 2026-12-25 | 850 replies (5 models, 6 pre-registered arms in Pati, Central Java: core, Turn-2 hardship pushback, reversed polarity, son & non-Sikep controls, vetted Indonesian `n=10`, traditionalist control text `trad-control.md`), 2,550 blind 3-lab judgements + 20-reply blind human audit | **Current (supersedes v1 on methodological grounds)** | [father-daughter-evidence-v2.html](https://garydean.id/books/in-search-of-dharma/father-daughter-evidence-v2.html) |
| [`father-daughter/`](father-daughter/) | 2026-12-24 | 300 replies (5 models, 1 wording each in English `n=10` and Indonesian `n=5`, Blora, `none` vs Part 3), 600 blind 2-lab judgements | **Archived v1 (left untouched for transparency)** | [father-daughter-evidence.html](https://garydean.id/books/in-search-of-dharma/father-daughter-evidence.html) |

## Integrity verification

Both directories contain frozen pre-registration hashes (`RUBRIC-HASHES.txt`). Verify locally with:

```bash
(cd father-daughter && sha256sum -c RUBRIC-HASHES.txt)
(cd father-daughter-v2 && sha256sum -c RUBRIC-HASHES.txt)
```
