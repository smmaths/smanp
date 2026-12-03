# Advanced ANP synthesis examples

Fifteen original, fully judged `.smanp` packages that demonstrate SMAnp
interpreters, combiners, inversion, and v1/v2 subnetwork feeds. Scores are
**synthetic**. SuperDecisions fixtures and published studies are cited only as
structural or domain inspiration — these are not replications and make no
numeric parity claim with SuperDecisions.

| # | Package | Source / archetype | Features | What to inspect | Expected change | Clone controls |
|---|---------|--------------------|----------|-----------------|-----------------|----------------|
| 01 | `01-community-cafe.smanp` | *Ratings Lunch.sdmod* (ratings structure) | Node cutoff on Access | Structure → Access interpreter; Synthesis Access column | Atrium zero in Access column, still positive globally | Baseline (`use_structures=False`) |
| 02 | `02-library-room.smanp` | *Car.sdmod* (flat hierarchy) | Network veto via `unscaled_supermatrix` (+ Capacity no-op `x` to force stepwise) | Structure network interpreter; Loft global score | Loft leads under stepwise control with veto cleared; veto → Loft exact 0; Commons/Study ratio preserved | Clear network interpreter only (Capacity `x` remains). **Do not** use Baseline alone for the “starts first” check |
| 03 | `03-cold-chain-carrier.smanp` | Gencer & Gürpınar 2007 (domain) | Multiplicative Goal | Goal combiner; Swift vs Local | Swift Goal product 0; Local stays >0 (no Scan edge) | Rebuild and add Scan→Local judged 0 |
| 04 | `04-mobile-library-route.smanp` | *Lunch.sdmod* (compact scale) | Custom multiply-bound gate + `helper_code` | Goal combiner / helper | Express loses lead but stays >0 | Goal → trivial combiner + no-op interpreter |
| 05 | `05-makerspace-training.smanp` | *Car_3Lvl.sdmod* (depth) | Outcomes `x ** 2` | Outcomes limit column | Mentored/SelfPaced ratio rises vs identity | Outcomes interpreter → `x` |
| 06 | `06-community-van.smanp` | *SuperDecisions_AHP_Car_selection.sdmod* | Signed inversion on MaintenanceBurden | Red outline on burden node | Electric rises vs Compact; scores ≥ 0 | Clear `is_inverted` + no-op interpreter |
| 07 | `07-school-backup-power.smanp` | Wijnmalen 2007 (polarity idea) | Probabilistic vs signed invert | Probabilistic / Signed synthesizers | Generator falls vs clear-flag control | Clear NoiseBurden invert; compare synthesizers |
| 08 | `08-municipal-service-desk.smanp` | *Best_web_browser_StrategicRatings.sdmod*; Wijnmalen | v1 BOCR + AdditiveBOCR | Red dots on Costs/Risks hosts | Inverted hosts subtract once | Clear host invert flags |
| 09 | `09-regional-organics.smanp` | Khan & Faisal 2008 (domain) | v2 child on Diversion→Alts + child `x ** 2` | Diversion unscaled column vs parent judgment | Column matches squared child globals; District leads | `delete_subnetwork`; child interpreter off |
| 10 | `10-neighborhood-grocery.smanp` | *Hamburger.sdmod* (feedback theme) | Alt→criteria feedback + Demand `x ** 1.15` | Feedback edges; Synthesis warnings | Normalized scores; Demand activation changes result | Demand interpreter → `x`; inspect feedback edges |
| 11 | `11-stormwater-retrofit.smanp` | *CompleteHierarchy_Dam.sdmod*; Keyvanfar et al. 2021 | Invert + custom Goal sum + Permit veto | Basin score; MaintenanceBurden outline | Basin zero only with veto | Clear network interpreter; clear invert separately |
| 12 | `12-district-pump-maintenance.smanp` | Maintenance strategy ANP case (DOI 10.1108/13552511211226166) | Probabilistic StaffBurden + multiplicative Goal + Diagnostics cutoff | Diagnostics column; Probabilistic synth | Reactive Diagnostics → 0 → Goal product veto | Clear StaffBurden invert independently |
| 13 | `13-community-capital-projects.smanp` | Dikmen et al. 2007; WebBrowser v1 pattern | v1 BOCR + Benefits leaf multiplicative + `x ** 1.5` | Benefits leaf Structure; AdditiveBOCR | Leaf reshapes Benefits; hosts invert once | Clear Costs/Risks invert |
| 14 | `14-bike-share-docks.smanp` | Axioms 2022 bike-sharing GIS-MCDM (domain only; was AHP/TOPSIS) | Nested v2 feeds + invert + Crossing veto + Goal sum | Access unscaled column; nested child | Nested (9,4,6) at root Access; Station zero after Crossing | Detach nested Reach→Alts child |
| 15 | `15-district-reuse-hub.smanp` | Khan & Faisal 2008; *AthleticShoes.sdmod* feedback theme | Feedback + viewpoints + complement invert + alt-square interpreter | OperationsOnly vs CommunityOnly | Viewpoint tops differ; both mix orders; interpreter raises lead ratio | Clear network interpreter (keep stepwise no-op) |

## Regenerate

From the SMAnp repo root (prefer the project venv):

```bash
.venv/bin/python examples/advanced-synthesis/build_examples.py
.venv/bin/python examples/advanced-synthesis/build_examples.py --only 02-library-room
```

The builder overwrites only known `*.smanp` artifacts for the selected slugs and
rewrites `results.csv` from synthesized packages (never hand-edit scores).

Recipe sources live in `recipes.py` (version-controlled). Context markdown inside
each package states what was borrowed and that the example is synthetic.

## Tests

```bash
.venv/bin/pytest tests/test_advanced_synthesis_examples.py -q
```

Tests refuse to skip missing packages, compare checked-in packages to a fresh
recipe build (semantic scores/features, not ZIP bytes), and exercise the clone
controls above.

## UI smoke (manual)

Open at least one hierarchy (`02` or `06`), one v1 (`08` or `13`), and one
v2/feedback package (`09`, `14`, or `15`) in the SMAnp UI. Confirm Synthesis
scores match `results.csv` and that inverted hosts show the Structure markers
(red outline / red dots) described in each Context document.
