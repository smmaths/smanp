# Saint Martin ANP

**Saint Martin ANP** is the Analytic Network Process desktop app, library, and CLI from Saint Martin Mathematics.

| | |
|---|---|
| Product name | Saint Martin ANP |
| Python package | `smanp` |
| CLI | `smanp` |
| Desktop entry point | `smanp-ui` |
| Decision package extension | `.smanp` |
| App icon | `smanp/resources/app-icon.png` → symlink into `icons-research/` (currently `option-chrome-arrows-wave-center.png`) |

Install editable with `pip install -e ".[dev]"`. Older names (`smmanp`, `.smmanp`, “ANP Prioritizer”) are retired; this tree does not read legacy `.smmanp` files.

## Install

Release builds (GitHub Actions on tag `v*`) ship a **private bundled Python** with the `smanp` CLI, `smanp-ui`, and sample models. Builds are **unsigned**.

| Platform | Artifact | Notes |
|---|---|---|
| Linux | `smanp_<ver>_<arch>.deb` | Examples at `/usr/share/smanp/examples/` |
| macOS Apple Silicon | `smanp-<ver>-macos-arm64.dmg` | App + `examples/` + `bin/` |
| Windows | `smanp-<ver>-windows-x64.zip` | Portable folder (no MSI) |

macOS Intel CI is temporarily disabled (GitHub `macos-13` runners stay queued). On an Intel Mac: `./packaging/build-macos-app.sh`.

### Linux (`.deb`)

```bash
sudo dpkg -i smanp_*.deb
sudo apt-get install -f    # if shared library deps are missing
which smanp && smanp --help
smanp-ui
```

Examples: `/usr/share/smanp/examples/`. Remove with `sudo apt remove smanp`.

Local rebuild:

```bash
conda deactivate 2>/dev/null || true
./packaging/build-deb.sh
```

### macOS (`.dmg`)

1. Open the arm64 DMG from the release (Apple Silicon).
2. Copy **Saint Martin ANP.app**, `examples/`, and `bin/` somewhere permanent (e.g. Applications + a sibling folder, or keep the whole volume tree).
3. Double-click the app. This build is **not notarized** — if Gatekeeper blocks it, right-click → **Open**, or run `xattr -dr com.apple.quarantine "/path/to/Saint Martin ANP.app"`.
4. For agents / Terminal: `export PATH="/path/to/that/folder/bin:$PATH"` then `smanp --help`.

Examples sit **next to** the `.app`, not inside the bundle. Local rebuild on a Mac: `./packaging/build-macos-app.sh`.

### Windows (portable zip)

1. Unzip `smanp-<ver>-windows-x64.zip`.
2. Double-click `Saint Martin ANP.bat` for the UI (SmartScreen may warn once on unsigned builds).
3. Optional PATH for agents: add the folder’s `bin\` directory, then `smanp --help`.

Examples are under `examples\` beside `runtime\`. Local rebuild: `powershell -File packaging\build-windows.ps1`.

CI workflow: [`.github/workflows/release.yml`](.github/workflows/release.yml) (`workflow_dispatch` or push tag `v*`). Push the GitHub remote when ready; the workflow is already in-tree.

## Goals
1. Give a user interface to the pyanp.org library
2. Be written in Python so it can be extensible
3. Use the Qt Widgets library for the GUI. The structure canvas is a graphics scene inside that same widget interface.
4. Have local prioritizers be extensible, so researchers can define their own.
5. Be AI first, so that AI agents can create, edit, analyze, and report on our ANPv2 models easily (i.e. a user could use claude/chatgpt/cursor locally  to do those things). Agents do that through a command-line tool. The tool, the desktop app, and a Jupyter notebook all call the same Python library.
6. Look like a modern cross-platform desktop app.  Examples of this are slack, chatgpt, etc.
7. Attachments of word, excel, and other documents should be possible across the app in various natural places.

This is a new application. It does not need to open or stay compatible with ANP-app files.

Primary audience is ANP researchers and the author. Students and well-trained practitioners are the secondary audience.

The six stages below can be entered in any order. The first usable build is stages 1–3 (Setup, Structure, Data). Synthesis, Analysis, and Reports are specified now and built later.

One decision is stored as a single zip package with the extension `.smanp` (Saint Martin ANP), in the style of a Word file. `model.json` holds the network, the judgments, and a manifest of every document and attachment. Each manifest entry has a stable id, a title, a role, and an owner. Markdown bodies are `documents/{id}.md`. Attachment bytes are `attachments/{id}/{original-filename}`. On save, every listed file must exist, and a file that nothing lists is not part of the model. The app saves by writing a new package and replacing the old one. The command-line tool reads and writes that same file.

# The steps of the application
1. Setup: where we define the alternatives, and add markdown documents and attachments to provide context for the decision.  These context documents are important for any AI agents that will be interacting with that decision.
2. Structure: where we define the clusters, nodes, node to node connections and subnetworks for the ANP model.  In ANPv2 subnetworks are attached to node->cluster connections in order to prioritize the nodes in the destination cluster relative to the parent node.  For compatibility we should have a mode where subnetworks are underneath a node the way traditional ANP subnetworks are done.
3. Data: where numeric and comparison data comes in.  There is pairwise, ratings, direct data (the traditional methods).  But there will be others as well, drag/drop ranking, simplified pairwise, etc.
4. Synthesis: this is where all of the structure and data come together to give us our resulting alternative scores and rankings.  However, we want to be able to define multiple syntheses.  For instance for different groups of perspectives (users), or different ways of combining those perspectives and taking the limit matrix.
5. Analysis: this is where we would have many different analyses available.  Node sensitivity graphs, influence analyses, monte carlo analyses, amongst others.
6. Reports: this is where we would define the steps an AI agent would use to generate reports as well as possibly storing those reports as attachments there (or markdown/rtf files).

# Details about sections

## 1. Setup
* The goal is to define the alternatives and context for the decision.
* Alternatives are the nodes of the alternatives cluster. They have a name (unique in the model), a description text, and the ability to add attachments that would provide context for a human or ai agent about the alternative.
* Setup has one context markdown file. A toggle switches that file between Edit and View. Both modes show the same document, not two panes.
* The user should be able to attach 1 or more documents to the model that provides context and information for a human or ai agent.
* The Setup substeps are Context, Alternatives, View Points, then Attachments. A view point is a unique name. It may be a person's name or just a label. Each name is unique.

## 2. Structure
* The goal of this panel is to define the nodes, clusters, node->node connections and subnetworks for the problem at hand.
* The general appearance should be a canvas UI.  Clusters have rows of nodes in them.  See SuperDecisions.com application or https://github.com/wjladams/anp-studio for the general look and feel of this.
* The chosen window is the rail with substeps across the top: [mocks/rail-top.html](mocks/rail-top.html). The structure canvas there is the visual reference. The app canvas should mimic that look and feel as closely as possible: paper background, cluster cards with a tinted header, and nodes as rows inside the card.
* Structure has no substeps. Connections and subnetworks are created on the canvas, and a subnetwork opens on that same canvas. A breadcrumb at the top of the canvas shows where you are.
* Connections: idle canvas shows cluster-level links. Left-click a node (or a cluster body/title) to select source(s); node-level links appear and unrelated ones fade. Right-click a destination node or cluster to toggle links. Esc clears the selection. Drag clusters only by the left handle (body click selects for connecting, it does not move).
* Node to node connections should be visualized as follows.  For each node->cluster (i.e. for node to all of the nodes in a destination cluster it connects to) there is a single line going from the source node that goes about 1/2 way to the destination cluster.  Then that line splits into one line for each node to connect to in the destination cluster.
* For v1 versus v2 subnetworks, the Structure toolbar has a mode toggle. Switching is non-destructive: both the v1 (node→network) and v2 (connection→network) indexes are kept. Only the selected mode drives Structure gestures and synthesis.
* **v2:** subnetwork indicator on the node→cluster connection split circle. Empty circle = no subnet; filled = has subnet. Double-click the circle to open/create the child network.
* **v1:** subnetwork indicator on the host node. Context menu Add/Remove subnetwork; double-click the node badge to open/create. Control networks (parents with v1 children) do not use Alternatives for synthesis—alternatives live only in leaf subnetworks. Setup → Alternatives edits the shared leaf set and syncs every leaf.
* Breadcrumb at the top of Structure shows Root → host → …; click a crumb to jump to that network.

## 3. Data
* The point of this section is to input the data or judgment information.
* Data has no substeps. It lists the comparisons for the current network. Clicking a comparison opens the judgment input for that comparison.
* Each comparison shows its judgment method as a pill on the right. Clicking the pill changes the method. Every view point uses that same method.
* For each node->cluster comparison and for each cluster in a network, you need to be able to input the data that will decide the local priorities for the nodes in the destination cluster, or for the destination clusters respectively.
* Choose a view point defined in Setup, then enter the judgments for it.
* Every perspective uses the same judgment method for a given comparison. Perspectives do not pick different methods for the same comparison.
* If a perspective has not entered a comparison, treat every option in that comparison as equal.
* There are several ways to do this
  * Traditional pairwise (1-9 scale on each side):  There is a matrix view and questionnaire view of this.
  * Simplified pairwise: a likert like scale. Strongly Prefer, Prefer, Neutral, Prefer other, Strongly prefer the other one.  See https://github.com/wjladams/patient-decisions for a way to show this. This maps onto a traditional pairwise comparison. Prefer and Strongly Prefer are settings, defaulting to 3 and 7.
  * Direct data: just put in the scores for each item directly.
  * Ratings: define either a verbal rating scale with scores, or a numeric scale (numeric inputs get converted into scores).
  * Ranking: simply drag-drop the items in sort order. If there are N levels, the score for a level is Level_number/N.
  * Ranking with ties: same, except some items are allowed to be tied, that is, on the same level. Scoring is the same as ranking: N levels, score = Level_number/N.
  * Allow for other methods to be defined.
  * For systems that require definition (ratings is the only one currently) those definitions (of rating words and values) are universal across all perspectives.
* In summary, there are many ways of inputting the preferences/judgments.  There are many perspectives that will do this.

# 4. Synthesis
* The goal is to get the actual alternative scores synthesized here.
* There should be many synthesizers allowed.
* There is always the standard one: synthesize across all perspectives. The default way to combine perspectives is to average their priorities. Other combination options will exist.
* Each synthesizer chooses how to combine perspectives. At least two orders are supported: average local priorities across the selected perspectives then take one limit matrix, or take a limit matrix per perspective then average the alternative scores.
* The limit-matrix calculation options are the same options pyanp exposes.
* You can configure a new synthesizer by choosing the perspectives to restrict to, the combine order, and the limit-matrix method.
* In **v1** mode, non-Standard synthesizers may set a subnet formula: `none` (additive default when hosts exist), `additive`, `multiplicative`, or `custom` with an expression over **host node names** (e.g. `Benefits + Costs + Risks` with Costs/Risks marked inverted). Leaf subnets are scored first; host weights come from the control network. Polarity is **`Network.is_inverted`** (Structure red vs green badge), not host names. Synthesizer **Invert mode** is `normal` or `probabilistic`; **Weight binding** is `multiply` / `power` / `raw` for custom. See [docs/v1-formula-synthesis.md](docs/v1-formula-synthesis.md).
* Manual verification example: `examples/CarPurchase-BCR.smanp` (see `agent-instructions/create-car-purchase-bcr.md`).
* Once you have defined the syntheses here, there should be a tab/section/place to quickly compare and contrast the results.
* You can compare in several ways:
  * Looking at scoring differences
  * Looking at ranking differences
  * Looking at differences in the Top X of the items

# 5. Analysis
* The goal here is to offer access to all of the possible analysis options.
* Analysis is organized like Synthesis: the user creates **named analysis instances**, not a one-shot tool menu. See [mocks/analysis.html](mocks/analysis.html).
* Creating an analysis starts with picking an **analysis type** from a dialog that includes a **search** field (for a growing builtin + plugin catalog). The type is fixed after create. Each type supplies its own options UI, run logic, and results UI.
* Analysis types are pluggable (same spirit as judgment methods): **shipped analyses are plugins on the same registry** as third-party types (dogfood). Each type supplies options UI, `run()`, and compact/expanded results screens. Named analysis instances (not result blobs) are stored in the `.smanp` package.
* Whether a synthesizer from step 4 is required is a property of the type. Types that need one show a synthesizer picker (e.g. node sensitivity, influence, Monte Carlo, Structure). Types that do not omit it (e.g. perspective cohorts).
* When an analysis uses a supermatrix, it uses the **group-average supermatrix** for the chosen synthesizer: average local priorities across only the perspectives that synthesizer includes, then one matrix. This holds even if that synthesizer’s combine order is limit-per-perspective then average scores.
* Results can expand in place: Expand collapses the analysis list and options so results fill the Analysis work area; Collapse (or Esc) restores the three columns.
* Compact and expanded results may be **different views**, not the same UI scaled up. The compact pane may be a synopsis; the expanded pane may be a fuller, markedly different layout owned by the analysis type. A type may still use one view at both sizes when a synopsis is unnecessary.
* Some of the synthesizer-based analysis types are:
  * Node sensitivity (graphs, etc)
  * Influence analyses (see below)
  * Rank stability of an alternative (see below)
  * Supermatrix Monte Carlo (see below); other Monte Carlo variants may be added later as separate types
  * Structure (see below)
  * Expandable/pluggable by others that researchers can define.

### Influence analyses
* Use the **pyanp names** for the standard influence analyses (see `pyanp.rowsens`):
  1. **Fixed influence** — `influence_fixed`
  2. **Rank influence** — `influence_rank` (helper `rank_change`)
  3. **Marginal influence** — `influence_marginal`
  4. **Limit influence** — `influence_limit` (approximates the limit as \(p \to 1\))
* That module is the source of truth for formulas and parameters when wiring SMAnp.
* Related intellectual property: patents by William Adams, DeLand, Florida, on ANP influence / row-sensitivity subjects.

### Rank stability of an alternative
* Choose the **alternative** being analyzed (and a synthesizer).
* For each non-alternative node, use node sensitivity in \(p_0 = 0.5\) mode to find how much \(p\) must change before that alternative’s **rank** meets a chosen target. The target is one of:
  1. **Any change** — the alternative’s rank changes at all
  2. **Change for the better** — the alternative reaches rank \(N\) or better (optional parameter \(N\); omit / default means any improvement)
  3. **Change for the worse** — the alternative reaches rank \(M\) or worse (optional parameter \(M\); omit / default means any worsening)
* Among nodes, take the one that requires the **smallest** \(|p - 0.5|\). Call that distance \(\delta\). If a node never produces the target rank event even at \(p \to 0\) or \(p \to 1\), treat its required distance as \(0.5\).
* **Stability score:** \(100\%\) when the event never happens for any node, or when the critical \(\delta = 0.5\) (i.e. only at \(p = 0\) or \(p = 1\)). \(0\%\) in the limit as the required \(|\Delta p|\) from \(p_0 = 0.5\) goes to \(0\) (infinitesimal change flips the rank). Linear map: \(\mathrm{stability\%} = 100 \times (\delta / 0.5)\).
* Compact results show the stability % (and critical node); expanded results list per-node required \(|\Delta p|\).

### Supermatrix Monte Carlo
* Perturbs the **supermatrix** used by the chosen synthesizer, then recomputes the limit and alternative scores for many trials.
* The **noise** parameter is the **maximum percentage change** applied to each entry of the supermatrix. Each nonzero entry is multiplied by \(1+u\) with \(u\) drawn independently and uniformly from \([-\text{noise}, +\text{noise}]\). Structural zeros stay zero.
* After each trial’s perturbation, **renormalize every column** of the supermatrix so columns remain valid priority columns, then take the limit matrix.
* Other Monte Carlo analyses (e.g. judgment-level noise) are deferred; for now this one type suffices.

### Structure analysis
* Classifies the model as a **network** or a **hierarchy** from the weighted/scaled supermatrix \(W\): let \(n\) be the number of nodes; if \(W^n\) is the zero matrix the model is a hierarchy, otherwise it is a network.
* If it is a **hierarchy**, report the **nilpotency index**: the smallest positive integer \(k\) such that \(W^k = 0\).
* If it is a **network**, report **connectivity %**: \(100 \times\) (count of nonzero entries in \(W\)) / \(n^2\). Diagonal self-loops count as connections when nonzero.
* **Insensitive nodes:** using raw change sensitivity in the \(p_0 = 0.5\) mode (node priority taken down to 0.25 and up to 0.75), a node is insensitive when the resulting change in alternative scores is below a cutoff (default **1%**). Compact results show the count; expanded results list the nodes. The cutoff is an analysis parameter.
* **Sensitive nodes:** the opposite end — nodes with high raw change sensitivity. Default: at least a **20%** change in at least one alternative score. Compact results show the count; expanded results list the nodes. The cutoff is an analysis parameter.
* Insensitive/sensitive classification uses alternative scores from the chosen synthesizer. Hierarchy vs network classification is structural (from \(W\)).
* Do not report an “alternatives cluster present” check; alternatives are part of the application model structure.

# 6. Report
* This area is relatively sparse, since AI agents will fill in the information.
* Report briefs live here, not in Setup. For each report there is a markdown document where the user defines the steps, context, and anything else an AI agent should use to generate the report.
* The app stores that brief. It does not launch an agent. The user runs Claude, ChatGPT, Cursor, or another agent outside the app. That agent uses the command-line tool to read the model and run calculations.
* A finished report can be attached here as any file type. The app previews PDF attachments.
* General guidance documentation for reporting also lives with these report briefs.

# Decisions
Recorded from the first design pass.

1. New application. No compatibility with ANP-app files.
2. First usable build is Setup, Structure, and Data.
3. Primary audience is ANP researchers and the author. Secondary audience is students and well-trained practitioners.
4. The product name is **Saint Martin ANP**. The Python package and CLI are `smanp`; the desktop launcher is `smanp-ui`. One decision is a single zip package with the extension `.smanp`. A person shares and opens that one file. `model.json` holds the network, the judgments, and a manifest of every document and attachment. Each manifest entry has a stable id, a title, a role, and an owner. Markdown bodies are `documents/{id}.md`. Attachment bytes are `attachments/{id}/{original-filename}`. On save, every listed file must exist, and a file that nothing lists is not part of the model. The app saves by writing a new package and replacing the old one. The command-line tool reads and writes that same file.
5. Alternatives are nodes of the alternatives cluster.
6. The v1/v2 subnetwork mode can be changed after data exists. Both representations are kept and kept up to date. Only the selected mode is used.
7. A perspective is a unique name. The name may be a person or a label for that view.
8. All perspectives use the same judgment method for a given comparison.
9. A comparison a perspective has not entered defaults to all options equal.
10. Simplified pairwise maps to traditional pairwise. Prefer defaults to 3 and Strongly Prefer defaults to 7, and both are settings. Ranking and ranking-with-ties use N levels and score each level as Level_number/N.
11. The default synthesis combines perspectives by averaging priorities. Other combination options will exist.
12. Limit-matrix options match pyanp.
13. A synthesizer may average locals then limit, or limit per perspective then average scores.
14. v1 synthesizers support additive / multiplicative / custom formulas over host subnet scores with explicit `is_inverted` polarity and synthesizer invert mode; see `docs/v1-formula-synthesis.md`. v2 ignores formulas.
15. AI agents control the model through a command-line tool. Each command performs one checked change and saves a valid model. The tool calls the same Python library as the desktop app. Jupyter uses that library directly. The library imports without starting the Qt window.
16. The app stores the report brief. The user runs the AI agent outside the app.
17. Report briefs live in Reports.
18. Attached reports may be any file type. The app previews PDFs.
19. The GUI is Qt Widgets. The structure canvas is a graphics scene in that interface. New judgment methods are added as Python widgets.
20. Open a subnetwork by double-clicking its circle. Change the gesture later if needed.
21. The six stages can be entered in any order.
22. The structure canvas should mimic the Structure stage of `mocks/rail-top.html` as closely as possible.
23. Structure has no substeps. Connections and subnetworks are created on the canvas and opened there. A breadcrumb at the top of the canvas shows where you are.
24. The chosen layout is `mocks/rail-top.html`: stage rail on the left, substeps in a bar across the top, Configuration at the bottom of the rail.
25. Setup context is one markdown file. A toggle switches it between Edit and View.
26. The Setup substeps are Context, Alternatives, View Points, then Attachments. Alternatives and View Points share a list + detail pane (reorderable cards with name, two-line description preview, paperclip if files; detail has name, markdown description with View|Edit, and per-item attachments).
27. Data has no substeps. Clicking a comparison opens the judgment input for that comparison. The method is a pill on the right of each comparison. Clicking the pill changes the method for every view point.
28. Analysis is instance-based like synthesizers: named analyses created from pluggable types; synthesizer required only when the type says so. Analyses that need a supermatrix use that synthesizer’s group-average supermatrix (perspectives in the synthesizer only), not one matrix per perspective.
29. Analysis results expand in place (hide list + options). Compact and expanded results may be different type-owned views (synopsis vs full); they need not be the same layout at two sizes.
30. Structure analysis: hierarchy if \(W^n = 0\) (\(n\) = node count), else network. Hierarchy reports the nilpotency index (smallest \(k\) with \(W^k = 0\)). Network reports connectivity % = \(100 \times\) (nonzero entries) / \(n^2\), diagonal included. Insensitive nodes = raw change sensitivity (\(p_0=0.5\), priorities 0.25 and 0.75) changing alternative scores by less than a parameter (default 1%); sensitive nodes = at least one alternative changing by at least a parameter (default 20%). Compact shows counts; expanded lists nodes. No “alternatives cluster present” check.
31. Supermatrix Monte Carlo: each nonzero entry is multiplied by \(1+u\), \(u\) uniform on \(\pm\)noise; structural zeros stay zero; then renormalize columns and take the limit. Other Monte Carlo types may come later as separate analysis types.
32. Standard influence analyses use pyanp names: fixed influence (`influence_fixed`), rank influence (`influence_rank`), marginal influence (`influence_marginal`), and limit influence (`influence_limit`, \(p \to 1\)). Patents by William Adams, DeLand, Florida, cover related influence methods.
33. Rank stability of an alternative: for a chosen alternative and target (any rank change, better to ≤N, or worse to ≥M), find over nodes the minimal \(|p-0.5|\) in \(p_0=0.5\) node sensitivity that achieves that rank event; stability% = \(100\times(\delta/0.5)\) with \(\delta=0.5\) if the event never occurs (including only at \(p\in\{0,1\}\)), and \(0\%\) as \(\delta\to 0\).
