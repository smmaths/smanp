# Saint Martin ANP

*Agentic Analytic Network Process*

**Saint Martin ANP** is the Analytic Network Process desktop app, library, and CLI from Saint Martin Mathematics — built so AI agents can create, edit, analyze, and report on models through the `smanp` CLI alongside the desktop UI.

| | |
|---|---|
| Product name | Saint Martin ANP |
| Tagline | Agentic Analytic Network Process |
| Python package | `smanp` |
| CLI | `smanp` |
| Desktop entry point | `smanp-ui` |
| Decision package extension | `.smanp` |
| App icon | `smanp/resources/app-icon.png` → symlink into `icons-research/` (currently `option-chrome-arrows-wave-center.png`) |

Install editable with `pip install -e ".[dev]"`. Older names (`smmanp`, `.smmanp`, “ANP Prioritizer”) are retired; this tree does not read legacy `.smmanp` files.

See the [planning index](planning/README.md) for project designs, research and architecture decisions.

## Install

Release builds (GitHub Actions on tag `v*`) ship a **private bundled Python** with the `smanp` CLI, `smanp-ui`, and sample models. Builds are **unsigned**.

| Platform | Artifact | Notes |
|---|---|---|
| Linux | `smanp_<ver>_<arch>.deb` | Examples at `/usr/share/smanp/examples/` |
| macOS Apple Silicon | `smanp-<ver>-macos-arm64.dmg` | App + `examples/` + `bin/` |
| Windows | `smanp-<ver>-windows-x64.msi` | Recommended: Start Menu, system `PATH`, Apps & features uninstall |
| Windows | `smanp-<ver>-windows-x64.zip` | Portable folder (no installer) |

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

### Windows (`.msi`, recommended)

1. Run `smanp-<ver>-windows-x64.msi` (per-machine install under `Program Files\Saint Martin ANP`).
2. Open **Saint Martin ANP** from the Start Menu, or run `smanp-ui` / `smanp --help` in a new terminal (`bin` is on the system `PATH`).
3. Uninstall from **Settings → Apps**.

This build is **unsigned** — SmartScreen may warn once; choose **More info → Run anyway** if prompted.

Examples install under `Program Files\Saint Martin ANP\examples\`.

### Windows (portable zip)

1. Unzip `smanp-<ver>-windows-x64.zip`.
2. Double-click `Saint Martin ANP.bat` for the UI (SmartScreen may warn once on unsigned builds).
3. Optional PATH for agents: add the folder’s `bin\` directory, then `smanp --help`.

Examples are under `examples\` beside `runtime\`.

Local rebuild (zip + MSI; requires [WiX Toolset v5](https://wixtoolset.org/) on `PATH`):

```powershell
dotnet tool install --global wix --version 5.0.2
wix extension add WixToolset.UI.wixext/5.0.2
powershell -File packaging\build-windows.ps1
```

Set `SMANP_KEEP_STAGE=1` to leave `dist\stage\` for debugging the MSI payload.

CI workflow: [`.github/workflows/release.yml`](.github/workflows/release.yml) (`workflow_dispatch` or push tag `v*`). Push the GitHub remote when ready; the workflow is already in-tree.

## Goals
1. Give a user interface to the pyanp.org library
2. Be written in Python so it can be extensible
3. Use the Qt Widgets library for the GUI. The structure canvas is a graphics scene inside that same widget interface.
4. Have local prioritizers be extensible, so researchers can define their own.
5. Be AI first, so that AI agents can create, edit, analyze, and report on our ANPv2 models easily (i.e. a user could use claude/chatgpt/cursor locally  to do those things). Agents do that through a command-line tool. The tool, the desktop app, and a Jupyter notebook all call the same Python library. **Design guidance** (suggest → confirm → build) lives under [`agent-instructions/design/`](agent-instructions/design/); decisions in [`docs/agent-modeling-guidance-decisions.md`](docs/agent-modeling-guidance-decisions.md); full write-up in [`docs/agentic-anp-design-guidance.md`](docs/agentic-anp-design-guidance.md). Install agent skills with `smanp list-agent-skills` / `smanp install-agent-skill … --target cursor|claude|chatgpt|generic`.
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
6. Reports: each report is a name, markdown instructions for an outside agent, and the files that agent generated. Templates seed those instructions. The app shows HTML, PDF, and Markdown results and marks a report out of date when the model has changed since the file was generated.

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
* Choose v1 (nodes) or v2 (connections) in Structure. With subnetworks, changing modes offers to [save a converted copy](docs/subnetwork-conversion.md). Each child has one parent, and subnetwork links cannot form cycles.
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
  * Ranking: drag-drop best-first. With N items the raw score for position i (0-based) is `(N - i) / N`, then normalize.
  * Ranking with ties: level 1 is top; with N distinct levels the raw score is `(N - rank + 1) / N`, then normalize (ties share a level).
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
* The user runs Cursor, Claude, ChatGPT, or another agent outside Saint Martin ANP. That agent reads the model through the command-line tool, follows the report's instructions, and writes the finished files back into the package. The app stores the instructions and the finished files. It does not launch the agent and it does not generate the report.
* Agent instructions are markdown stored in the model, on the report.
* A report is a name, that instruction markdown, and zero or more generated attachments.
* A template is a name plus markdown text. Starting a report from a template copies that text into the report's instructions. **New report** picks Blank or a template from a **searchable list** that matches name or instruction markdown (system templates show a System chip). The user can also start from blank instructions and write them, and an agent can be asked to write or revise them.
* The command-line tool can create a report and can replace the instructions of an existing report. A separate `add-report-attachment` command attaches a finished file to a report.
* Templates are either system or user. System templates ship with the app and are read-only. Editing a system template asks the user to save a copy of their own. User templates are editable. User templates live in the operating system's standard application-configuration directory. The user creates and edits them inside the app. The Templates list is a flat searchable list (name or markdown body); system templates show a System chip.
* A generated attachment has a name and may be any file type. HTML, PDF, and Markdown open in the app, view-only, and also offer **Open with system application**. **Expand** covers the report list, the instructions, and the file column. **Collapse** restores them. Any other type is extracted and opened with the system application. Instruction markdown is the editable document; a generated Markdown file is a finished attachment.
* Attaching a file under a name already on that report replaces that file. A different name is a separate file on the same report. Older generations are not kept.
* Each generated attachment stores the UTC date and time it was generated. `add-report-attachment` stamps that time in the library and leaves the model clock where it is. The ordinary `add-attachment` pathway advances the model clock.
* Two clocks decide whether a report is out of date. The model clock is the time of the latest change to the decision: Setup, Structure, Data, Synthesis, Analysis configuration, and ordinary attachments. Editing a report's instructions leaves the model clock where it is and advances that report's instruction clock. Creating, renaming, or deleting a report, and removing a generated file, move neither clock. A report is out of date when any of its generated files is earlier than the model clock or earlier than that report's instruction clock. A report with no generated files is not generated yet. The screen says which clock made it out of date.
* Copying a command copies a prompt the user pastes into their agent. The prompt tells the agent to read the instructions from the package. The app fills in the package path, the report name, both clocks, and the current file names, and it quotes paths and names. Clicking copies the text and the control briefly reads **Copied**.
* An out-of-date report has **Copy regenerate command**. A report with no files yet has **Copy generate command**. A report whose files are current has neither control. The Reports list header has **+ New** on the left and a right-justified **Update** button. **Update** copies the stage-wide agent prompt to the clipboard and shows a dialog: “Copied: paste into your AI agent to update all reports”.
* The prompt uses `smanp report-instructions "<package>" --report "<report>"` and `smanp add-report-attachment "<package>" --report "<report>" --name "<name>" --file "<path>"`. The reason line names only the clocks that are newer than the files. Both times are always included. Regenerating a report replaces every listed file name, including a file that is still current.
* The stage prompt covers every report that is out of date or not yet generated, and it names current reports as ones to leave alone. When every report is current, the stage prompt says there is nothing to generate.

An out-of-date report copies:

```
Regenerate the report "<report>" in "<package>".

This report is out of date because the model changed after its files were generated.
Model changed: <model-clock>
Instructions changed: <instruction-clock>

Read the instructions:
smanp report-instructions "<package>" --report "<report>"

Follow those instructions. Attach each finished file under the same name so it replaces the current file:
smanp add-report-attachment "<package>" --report "<report>" --name "<name>" --file "<path>"

Current files:
- <name>   generated <generated-at>
```

When both clocks are newer, the reason line is "the model changed and its instructions changed after its files were generated." When only the instructions are newer, the reason line names the instructions.

A report with no files copies:

```
Generate the report "<report>" in "<package>".

This report has no generated files yet.
Instructions changed: <instruction-clock>

Read the instructions:
smanp report-instructions "<package>" --report "<report>"

Follow those instructions. Attach each finished file under a stable name:
smanp add-report-attachment "<package>" --report "<report>" --name "<name>" --file "<path>"
```

The stage copies one prompt. Reports are grouped under "Out of date, because the model changed", "Out of date, because the instructions changed", "Out of date, because the model changed and its instructions changed", "Not yet generated", and "Current, leave as they are":

```
Update the reports in "<package>" that are out of date or not yet generated. Leave the current reports as they are.

Model changed: <model-clock>

For each report below, read its instructions:
smanp report-instructions "<package>" --report "<report>"

Follow those instructions. When a report already lists files, attach each finished file under the same name so it replaces the current file. When a report has no files, choose a stable name for each finished file.
smanp add-report-attachment "<package>" --report "<report>" --name "<name>" --file "<path>"
```

When `smanp` runs against a package that a window has open, the command-line tool delivers that command to the window instead of writing the file itself. The window applies it with the same library, saves, and updates in place. A regenerated report shows its new file, generation time, and out-of-date state without **Refresh**. The pasted prompt stays the package path and the `smanp` commands. The agent is not given a second way to reach the app. That save updates the file the app remembers, so the listener stays quiet for it. If the window has the path and does not answer, the command stops and says the app has the file open. When no window has the path, the same command writes the file.

The listener is for a writer that changes the package without that `smanp` command, such as a notebook calling the library. While a decision file is open, the app listens for changes to that file through the operating system. Qt's file watcher is the listener. The package is saved by replacing the file, so after each notice the app rearms the watch on the path and on its parent directory. The app remembers the file it last loaded or saved. Its own Save updates that memory, so that write leaves the refresh hidden. A write from outside `smanp` is different from that memory. After a short quiet period, so a burst of saves becomes one notice, the window shows a bar on every stage: the decision was updated on disk, with a **Refresh** button. Refresh reloads the package and stays on the same stage and the same report when that report still exists. When the window has unsaved edits, Refresh asks the same discard question as Open. When the path is gone, the bar says the file is missing. An untitled decision has no file to listen to.

See [docs/mocks/reports.html](docs/mocks/reports.html).

# Decisions
Recorded from the first design pass.

1. New application. No compatibility with ANP-app files.
2. First usable build is Setup, Structure, and Data.
3. Primary audience is ANP researchers and the author. Secondary audience is students and well-trained practitioners.
4. The product name is **Saint Martin ANP**. The Python package and CLI are `smanp`; the desktop launcher is `smanp-ui`. One decision is a single zip package with the extension `.smanp`. A person shares and opens that one file. `model.json` holds the network, the judgments, and a manifest of every document and attachment. Each manifest entry has a stable id, a title, a role, and an owner. Markdown bodies are `documents/{id}.md`. Attachment bytes are `attachments/{id}/{original-filename}`. On save, every listed file must exist, and a file that nothing lists is not part of the model. The app saves by writing a new package and replacing the old one. The command-line tool reads and writes that same file.
5. Alternatives are nodes of the alternatives cluster.
6. Models without subnetworks can change mode in place. Convert models with subnetworks into a separate file.
7. A perspective is a unique name. The name may be a person or a label for that view.
8. All perspectives use the same judgment method for a given comparison.
9. A comparison a perspective has not entered defaults to all options equal.
10. Simplified pairwise maps to traditional pairwise. Prefer defaults to 3 and Strongly Prefer defaults to 7. App Configuration sets the defaults for new models; each decision stores its own values. Ranking and ranking-with-ties use N levels with top (level 1 / best-first) scoring highest via `(N - rank + 1) / N` before normalize.
11. The default synthesis combines perspectives by averaging priorities. Other combination options will exist.
12. Limit-matrix options match pyanp.
13. A synthesizer may average locals then limit, or limit per perspective then average scores.
14. v1 synthesizers support additive / multiplicative / custom formulas over host subnet scores with explicit `is_inverted` polarity and synthesizer invert mode; see `docs/v1-formula-synthesis.md`. v2 ignores formulas.
15. AI agents control the model through a command-line tool. Each command performs one checked change and saves a valid model. The tool calls the same Python library as the desktop app. Jupyter uses that library directly. The library imports without starting the Qt window.
16. The user runs the AI agent outside the app. The app stores each report's instructions and generated files and does not generate the report.
17. Report instructions are markdown stored on the report, in the model, in Reports.
18. A report is a name, its instruction markdown, and its generated attachments. Attachments may be any file type. HTML, PDF, and Markdown open in the app, view-only, and can also be opened with the system application. Expand fills the Reports work area with that file; Collapse restores the list and instructions. Other types are extracted and opened in a system application. Each generated attachment records a UTC generation time.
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
34. Report templates are a name plus markdown. System templates ship with the app and are read-only; editing one asks the user to save their own copy. User templates are editable and live in the operating system's standard application-configuration directory, created and edited inside the app. Starting a report from a template copies that text into the report's instructions. The Templates tab and the New report dialog both use a searchable list (name or markdown body); system rows carry a System chip.
35. The CLI can create a report, edit an existing report's instructions, and attach a finished file with `add-report-attachment`. That command stamps the UTC generation time and leaves the model-change clock still. Ordinary `add-attachment` advances the clock.
36. Two clocks. The model clock advances when the decision changes (Setup, Structure, Data, Synthesis, Analysis configuration, and ordinary attachments). A report's instruction clock advances when that report's instructions change, and that edit leaves the model clock still. Creating, renaming, or deleting a report, attaching a generated file, and removing a generated file move neither clock except that `add-report-attachment` stamps the file's generation time. A report is out of date when any generated file is earlier than the model clock or earlier than its instruction clock. The screen says which clock made it out of date. The out-of-date report copies one agent command to regenerate that report, and Reports **Update** copies a command that regenerates all reports that need it. The label on the copy control says that it copies a command. Instruction markdown is editable. Generated HTML, PDF, and Markdown open view-only.
37. A generated report file has a name. Attaching the same name on the same report replaces that file and its generation time. A different name is a separate file. Older generations are not kept.
38. Copy commands are prompts. An out-of-date report copies **Copy regenerate command**. A report with no files copies **Copy generate command**. Reports **Update** copies the stage-wide prompt (out-of-date and not-yet-generated reports; current reports named as leave-alone) to the clipboard, then shows a dialog: “Copied: paste into your AI agent to update all reports”. The prompt reads instructions with `smanp report-instructions` and writes files with `smanp add-report-attachment`, reusing existing file names. The reason line names only the clocks that are newer than the files. Both clocks are included. Wording can be adjusted later.
39. While a decision file is open, the app listens for operating-system notices that the file changed. The app remembers the file it last loaded or saved, and its own Save updates that memory. A write from outside `smanp`, after a short quiet period, shows a window-level **Refresh**. Refresh reloads the package and keeps the current stage and report when the report still exists. Unsaved edits get the same discard question as Open. A missing path is reported as missing. The watch is rearmed after each notice because the package is saved by replacing the file.
40. When `smanp` runs against a package that a window has open, the CLI delivers the command to that window. The window applies it with the same library, saves, and updates in place, so the listener stays quiet. The pasted prompt still names the package path and the `smanp` commands. If the window has the path and does not answer, the command stops and says the app has the file open. When no window has the path, the command writes the file.
41. Configuration (bottom of the rail, product mark) uses a left category list and a right detail pane (General, New models). General shows the product lockup and Appearance (Light / Dark / System). Appearance applies Fusion, `QStyleHints.setColorScheme`, a matching `QPalette`, and the shared chrome stylesheet built from the tokens in `mocks/theme-explorer.html` (`smanp/ui/theme.py`). System follows the OS and updates live; Light and Dark stay pinned. New models holds Prefer / Strongly Prefer and default subnetwork mode (v1 vs v2) with a short explanation. Those values are copied into File → New; they do not rewrite the open `.smanp`. Prefer / Strongly Prefer on a decision remain model fields.
42. The menubar is File · Edit · View · Help. View jumps to stages (and Setup substeps); Edit includes Preferences… which opens Configuration. Stage-local create actions stay on each panel, not in a changing top-level menu.
