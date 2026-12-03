# Calculation verification

Generated checklist of what the SMAnp calc suite checks, against which oracle, and at what tolerance. Update this file when goldens or register entries change.

## Trust model

| Tier | Meaning |
|------|---------|
| 1 | Published worked examples (patents, Saaty, SuperDecisions manual) |
| 2 | Ported upstream pyanp tests / goldens |
| 3 | Independent `tests/calc/oracles/reference.py` (no smanp/pyanp imports) |
| 4 | Metamorphic / property tests (`hypothesis`) |
| 5 | Regression snapshots — locks, not proof |

## Suites

| Area | Oracle | Source / locator | Tolerance | Status |
|------|--------|------------------|-----------|--------|
| Wealth of nations eigenvector / CR | Tier 1+2 | Saaty 2008 Tables 3–4 | 5e-4 | covered |
| Hamburger Tables 1–5 | Tier 1 | SuperDecisions v28_man04 Tables 1–5 | 1e-4 (priorities), 7e-4 (weighted) | covered |
| Patent 2-node row sensitivity | Tier 1 | US 8,423,500 | 1e-9 (computed F) | covered; see CV-002 |
| Patent 4-node original scores | Tier 1 | US 8,423,500 | 5e-6 | covered; see CV-003 |
| Incomplete LLSM / Harker | Tier 1+2 | Bozóki 2010; Harker 1987 | 1e-9 | covered |
| GCI official normalization | Tier 1+2 | Aguarón & Moreno-Jiménez 2003 | 1e-10 | covered via pyanp 0.5.0 |
| Cesàro / calculus fallback | Tier 2+3 | Saaty ANP; pyanp Phase A | 1e-8 | covered |
| Aczél–Saaty geom mean | Tier 1+3 | Aczél & Saaty 1983 | 1e-12 | covered |
| Definition-5 row-sens properties | Tier 1+4 | US 8,423,500 Def. 5 | property | covered |
| Smart p0 equal derivatives | Tier 1 | Adams ISAHP 2020 | rtol 1e-3 | covered |
| Metamorphic pairwise / direct | Tier 4 | hypothesis | 1e-10 | covered |
| No-op structures vs calculus | Tier 2+3 | pyanp calculus | 1e-5 | covered |
| pyanp API guard | process | pyanp suite coverage map | — | covered |

## Conventions

| ID | Topic | Choice |
|----|-------|--------|
| C-1 | Ranking / ranking-with-ties | Level 1 = top; raw score `(N − rank + 1)/N` then normalize (matches best-first ranking). |
| C-2 | Missing pairwise judgments | Off-diagonal `0` (incomplete), not fill-with-1. Priorities via Harker eigen or Bozóki LLSM. |
| C-3 | GCI | Official Aguarón–Moreno-Jiménez factor `2/((n−1)(n−2))` (pyanp 0.5.0 default). |
| C-4 | RI table | Saaty 2008 Table 5; divisor `RI·(n−1)` for all n. |
| C-5 | Group default | Aggregate individual priorities by arithmetic mean (Forman–Peniwati). Geom-mean of judgments available via `smanp.methods.aggregation`. |

## Discrepancy register

| ID | Area | Symptom | Oracle | Root cause | Fix / where | User impact | Status |
|----|------|---------|--------|------------|-------------|-------------|--------|
| CV-001 | packaging | `exmats` missing from wheel | install smoke | pyanp `packages=['pyanp']` | pyanp 0.5.0 `find_packages` | installers | fixed |
| CV-002 | rowsens 2-node | Patent lists [.7,.3] at p=0.1; F+limit gives [.122,.878] | US 8,423,500 | published figure vs Def-5 F limit | documented; computed F tested | none if using F | documented convention |
| CV-003 | rowsens 4-node | Patent p=0.1/0.9 alt scores ≠ Def-5 F on rebuilt W | US 8,423,500 | rebuilt W / table mismatch | original scores verified; perturbed recorded | none | open |
| CV-004 | marginal Table 1 | Published A:upper total 1.031 / Alt1 .73 not reproduced | US 8,315,971 | TBD | pending | open | open |
| CV-005 | perspective node A | Published .67/.33 vs rebuilt matrix .8/.2 | US 8,239,338 | source conflict | do not tune | open | open |
| CV-006 | missing judgments | SMAnp filled missing pairs with 1 | Harker / Bozóki | SMAnp convention | `saaty_matrix_from_upper` → 0; Harker/LLSM | incomplete models may change | fixed (awaiting review if models rely on fill-1) |
| CV-007 | BigBurger exmat | 30×32 malformed array | shape check | bad data | removed in pyanp 0.5.0 | exmats name gone | fixed |
| CV-008 | Hamburger.sdmod E2E | Full import+synthesize too slow for default calc CI | SuperDecisions Tables 1–5 | performance | skipped; matrix golden covers oracle | none | open |

## CI expectations

- `pytest -m calc` must pass.
- Every `@pytest.mark.xfail` / skip in calc tests must cite an **open** register ID.
- Coverage gate: `smanp.methods`, `smanp.synthesis`, `smanp.analysis` (see `pyproject.toml`).

## pyanp pin

Develop against editable `pyanp` on branch `calc-verification` (version 0.5.0). After PyPI publish, `pyproject.toml` requires `pyanp==0.5.0`.
