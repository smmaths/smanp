# Agent brief: create the Big Burger ANP model

Use **Saint Martin ANP** tooling: Python package / CLI `smanp`, desktop `smanp-ui`, packages ending in `.smanp`.

## Goal

Create a valid `.smanp` package for the classic **Big Burger** (hamburger industry market-share) Analytic Network Process model: predict relative market share among the big three hamburger chains using Saaty’s simple influence network.

This brief covers **Setup + Structure only** (context, alternatives, clusters, nodes, connections). Do **not** enter pairwise judgments or compute priorities unless the user asks in a follow-up.

Reference structure (local): `Documents/github/pyanp/examples/models/BigBurger.xlsx`. Companion edge list (same folder as this file): `big-burger-connections.json`.

## Preconditions

- Working directory: the `SMAnp` repo (or any directory where `smanp` is on `PATH` after `pip install -e .`).
- Tooling: `smanp` CLI. For the large connection set, a short Python script that calls `smanp.library.DecisionAPI` is preferred (same library the CLI uses); do not invent a second file format.
- Output path (unless the user specifies another): `examples/BigBurger.smanp`.

## Model facts (use these exact names)

**Decision name:** `Big Burger`

**Control question / goal (context):** Estimate market share of McDonald’s, Burger King, and Wendy’s from influence among customer segments, marketing mix, contemporary issues, public health, service traits, indirect competitors, and time horizon.

**Alternatives** (nodes of the built-in `Alternatives` cluster — use `smanp add-alt`, do not create a second Alternatives cluster):

1. `McDonald's`
2. `Burger King`
3. `Wendy's`

**Other clusters and nodes** (create with `add-cluster` / `add-node`):

| Cluster | Nodes |
| --- | --- |
| Customer Group | White Collar, Blue Collar, Student, Family |
| Marketing Mix | Price, Product, Location, Deals |
| Contemporary Issues | Nutrition, Recycling, Waste Disposal, Over Packaging |
| Public Health | Personnel, Food, Site |
| Traits | Speed of Service, Seating, Parking, Delivery, Drive Through |
| Indirect Competitors | Subs, Chicken, Pizza, Mexican, Chinese, Steak, Diners |
| Time Horizon | Short Term, Medium Term |

**Structural notes**

- Single root network. No subnetworks. Mode may stay default `v1`.
- Customer Group has **no** inner dependence. Other clusters may.
- Connections are directed: `source` is the parent node; each `dest` is a child node compared with respect to that parent. Machine-readable list: `big-burger-connections.json` → `connections` as `[source_name, dest_name]` pairs (self-loops omitted).

## Procedure

### 1. Create the package and context

```bash
mkdir -p examples
smanp init examples/BigBurger.smanp --name "Big Burger" --force
```

Write context with `smanp set-context` (use `--text` or `--file`). Include at least:

- Purpose: market-share prediction for the big three hamburger chains.
- That Alternatives are McDonald’s, Burger King, and Wendy’s.
- That the network follows the classic Saaty Big Burger / hamburger industry ANP example.
- That judgments are intentionally empty in this package.

### 2. Add a default view point

```bash
smanp add-view-point examples/BigBurger.smanp "Default"
```

Keep the printed `id` if needed later; not required for structure.

### 3. Add alternatives

For each alternative name, run `smanp add-alt` and **record the returned node `id` keyed by name**.

```bash
smanp add-alt examples/BigBurger.smanp "McDonald's"
smanp add-alt examples/BigBurger.smanp "Burger King"
smanp add-alt examples/BigBurger.smanp "Wendy's"
```

### 4. Add clusters and nodes

For each non-Alternatives cluster:

1. `smanp add-cluster examples/BigBurger.smanp "<Cluster Name>"` → save cluster `id`.
2. For each node in that cluster: `smanp add-node examples/BigBurger.smanp <cluster_id> "<Node Name>"` → save node `id` by name.

`add-node` and `connect` require **ids**, not display names.

Suggested canvas layout (optional, via library `move_cluster` if you use a script): place Alternatives left-center; arrange the other seven clusters around it so the structure is readable. Layout is cosmetic; correctness does not depend on coordinates.

### 5. Wire connections

Load `big-burger-connections.json`. For every `[source_name, dest_name]`:

- Resolve both names to node ids from your map.
- Connect source → dest.

**Preferred (fast, same library):** one Python script that opens the package, builds the name→id map from the in-memory model, calls `DecisionAPI.connect` for every edge, then `save()` once.

**CLI alternative:** `smanp connect examples/BigBurger.smanp <source_id> <dest_id>` per edge (hundreds of saves; only use if scripting the library is blocked).

Do not invent extra edges. Do not drop edges from the JSON file.

### 6. Verify

```bash
smanp info examples/BigBurger.smanp
```

Checklist:

- [ ] Name is `Big Burger`.
- [ ] Context markdown is present and non-empty.
- [ ] Alternatives: exactly the three chain names above.
- [ ] The seven other clusters exist with the exact node sets in the table.
- [ ] Connection count matches `len(connections)` in `big-burger-connections.json` (currently **682**).
- [ ] `smanp list-comparisons examples/BigBurger.smanp` runs without error.
- [ ] Package opens in `smanp-ui`.

## Out of scope (stop here unless asked)

- Pairwise / ratings / ranking judgments from published Big Burger tables.
- Limit matrix / market-share synthesis numbers.
- Subnetworks, BOCR, or extra clusters not listed above.

## If something fails

- Duplicate names: stop and fix; node names must be unique in the model.
- Unknown id on `connect`: rebuild the name→id map from the latest package (re-open and walk clusters) before retrying.
- Do not hand-edit the zip; always mutate through `smanp` or `DecisionAPI`.
