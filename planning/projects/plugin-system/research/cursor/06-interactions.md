# 6. Interactions with the rest of SMAnp

## Data and structure

| Interaction | Today | Proposed |
|---|---|---|
| Changing a comparison's method | Old payloads stay in place under the new method. | When a plugin is involved on either side, check existing payloads. If any are invalid, ask before discarding them. |
| Adding or removing an option | Payloads are left as they were. | Call the plugin's `repair()` hook. Without one, keep the payload and mark it "needs attention" if it no longer validates. |
| Removing a comparison or view point | `_cleanup_judgments` and `remove_view_point` drop the data. | Also drop settings. Unused lock entries go on save. |
| Unanswered comparison | Equal weights. | Same. SMAnp handles it before calling the plugin. |
| Errors in the editor | Calculation errors blank the priority bars. Validation errors from `set_judgment` aren't caught. | Show the message inline and keep the last valid payload. |
| Model clock | `set_comparison_method`, `connect`, and `remove_node` don't advance it. | Advance it for these, since reports and caches depend on it. |
| Rating scales | All scales are merged into one global map. | Expose read-only to plugins. Per-comparison settings cover new needs. |

## Synthesis

- All synthesis paths call `DecisionAPI.local_priority`, so routing that one method through the per-decision registry covers v1, v2, and both combine orders.
- SMAnp validates and normalizes plugin output. `_build_unscaled` writes values into the matrix as given, so an unnormalized vector would distort results.
- Add the resolved plugin digests and statuses to `_prepared_session_key`. Approving a plugin doesn't change the model clock, and cached results must still refresh. The clock has one-second resolution, so a revision counter is safer.
- Cache plugin priorities per comparison, view point, and input hash, so a slower method such as an optimizer isn't rerun on every repaint or scenario.
- The Synthesis stage already catches errors. It should show which plugin is blocking and link to the review screen.
- **Custom group aggregation** is deferred. `prepare_network_synthesis` stores one matrix per view point and blends them linearly, which is what makes weight sliders fast. `geometric_mean_pairwise_matrices` exists in `smanp/methods/aggregation.py` but synthesis doesn't use it.
- **v2 subnetworks.** A comparison fed by a child ignores its own judgments. The Data stage should say so for plugin methods.
- **Inverted nodes.** Pass an `inverted` hint in the context so a method can warn when a higher score is being treated as better on a cost criterion.

## Existing code inside models

Interpreters, combiners, and `helper_code` already execute arbitrary Python from a `.smanp` file without asking. On 2026-12-31 the project owner decided that this code uses the same closed-until-approved gate as plugins, keyed by a hash of the code, and the same AI review folder. Existing decisions that contain this code will ask for approval the first time they are opened after the change. Changing the code later produces a new hash and asks again.

Today that code still runs with the full Python builtins. Sandboxing those calculations is separate from this plugin work and is tracked in [issue #3](https://github.com/smmaths/smanp/issues/3). Until that issue is done, the approval gate above is what keeps unreviewed model code from running.

## Analysis

- Built-in analyses use `api.local_priority` and keep working with plugin prioritizers.
- `smanp/analysis/context.py` reads only the root network and skips v2 feeds. The public context should be built on `_prepared_for_network` and `_synthesize_with` so plugin analyses agree with the Synthesis stage.
- Synthesis results are keyed by alternative name. The public context should include IDs.
- Analyses run synchronously on the UI thread and start automatically on selection. Add an `auto_run = False` flag and a progress and cancellation callback. Running in a worker thread is worthwhile but can follow.
- Selecting an analysis of an unknown type raises in `_refresh_editor`. It needs an "unavailable" state that still allows removal.
- `add_analysis` doesn't merge partial options with defaults. The adapter for plugins should.

## Surveys and response import

The participant workflow in `docs/participant-surveys.md` covers `smanp export-survey`, the offline HTML survey, and `smanp import-responses`. Every plugin prioritizer has to take part in it, the same way the built-in methods do.

### Why this needs design work

- The survey renders five fixed input types, hard-coded in `smanp/resources/survey/survey.html`: `pairwise`, `numbers`, `categories`, `order`, and `levels`. Progress, resuming, and response building all branch on those types.
- The page can't run Python, so a plugin's calculation and Qt editor can't be reused there.
- `build_survey` writes the input description but not the comparison's settings.
- Import checks answers with the method's `validate` and `local_priority`. `responses.py` adds checks that are tied to built-in method IDs.

### Two ways for a plugin to join

**Declare a built-in input.** A plugin whose payload matches one of the five types declares it, together with its limits or choices. The survey then asks the question with the existing controls and nothing more is needed from the plugin. Rank-Order Centroid works this way, with the built-in `order` question.

**Supply a survey question.** Any other plugin supplies a small browser module that asks its question and returns its payload. Revised Simos, MACBETH, and AI Markdown Prioritizer need this, because their payloads do not fit a built-in type.

### What the survey module must do

- Draw the question inside the page SMAnp provides, using the options, settings, and wording for that comparison.
- Report progress as answers are made, so the outline and "Next unanswered" keep working.
- Produce a completed payload, or `null` while the answer is incomplete.
- Restore itself from a saved payload or a partial draft.
- Optionally show a read-only summary for review, and a form for the separate HTML input page.

The module must not use network access, and its markup goes in through safe text APIs. Calculation in the browser is optional. The progress bar only needs counts, and SMAnp computes the priorities after import.

### Trust

Participants open the HTML file on a computer that may not have SMAnp installed. The file has to be self-contained: SMAnp cannot fetch a plugin, show a review screen, or ask the participant to approve anything. Today's survey already works this way, as one offline file with no network and no install.

Embedding a plugin's browser code therefore means the sender vouches for it. The export dialog should list which plugins' code goes into the file.

A decision with unapproved plugins or unapproved model code does not open, so the sender cannot export a survey from it. Export happens only after that code is approved. That is the review moment the participant cannot have.

### Importing responses

- Answers for plugin comparisons are validated with the plugin's own `validate` and `prioritize`, not the built-in checks.
- Import needs the plugin to be available and approved, the same as synthesis. Otherwise the response is rejected with the reason.
- AI Markdown Prioritizer survey answers contain that participant's markdown only. Import stores it on the new view point with equal scores. Those judgments are out of date until an agent updates them.
- The response records the plugin version and digest for each plugin comparison. If the decision now uses a different version, import follows the usual changed-model handling.
- The desktop import screen from issue #2 should treat plugin answers the same way as built-in ones.

### Format and versioning

- Include plugin IDs, versions, digests, and per-comparison settings in the survey fingerprint, only for models that use plugins, so outstanding responses for other models stay valid.
- When a plugin's data version changes, the importer runs the plugin's `migrate` on answers collected by an older survey, then validates them.
- Export should stop with a clear message if a needed plugin is unavailable.

### Keeping the survey current

- Subnetwork support from issue #1 will restructure item keys and answers. Plugin support should be built on that result, whether through built-in inputs or survey modules.
- Issue #2 adds the desktop export and import screens, which should list plugin comparisons like any other.

### Decided

On 2026-12-31 the project owner decided that every plugin prioritizer must work in surveys. None may declare itself desktop-only. Rank-Order Centroid uses the built-in order question. Revised Simos, MACBETH, and AI Markdown Prioritizer each supply a survey module.

## Reports

- Upgrading a plugin advances the model clock.
- Report templates should ask for plugin names, versions, and references.
- The generated view description lets a reporting agent chart results it has never seen.
- If a plugin is unavailable, the report should say which results are missing.

## CLI and the open window

Only the five report commands are routed to an open window. `set-judgment`, `run-analysis`, and the rest read and write the file directly, and I found no file watcher in the UI despite README decision 39. With plugins this gets more visible: an agent sets up a plugin and the window doesn't show it, or a later save in the window overwrites it.

Because locks live in the file and approvals live in user configuration, the CLI and the window resolve the same code independently. I recommend storing all approvals on disk, including per-decision ones, so that holds. Routing more commands to the window is a separate improvement. At minimum, `plugin upgrade --apply` should refuse while a window has the file open.

## Design plans

Both copies of `plan.schema.json` restrict methods to the six built-ins. `smanp/plans/apply.py` doesn't apply methods at all, although `judgment-methods.md` says it does. Accept plugin IDs in the schema and validate them against installed plugins. `analysis-map.md` also lists `rank_stability` and `cohorts`, while the real IDs are `rank_stability_alt` and `cohort_perspectives`.

## Imports and migration

- `backfill-from-supermatrix` overwrites methods with `pairwise` or `direct`. Warn before replacing plugin judgments.
- SuperDecisions import only produces built-in methods.
- The legacy migration in `smanp/model/migrate.py` runs while loading and drops judgments it can't compute. Plugin data never has that legacy shape, but the migration should leave unknown methods alone.

## Storage and packaging

- `save_package` and `load_package` must carry embedded artifacts. Save As copies them.
- The `.deb` build strips `pip` and `setuptools`, and pytest isn't bundled. Building and checking plugins must work with the standard library and SMAnp alone.
- Installed plugins and extracted code go in per-user directories, since install locations may be read-only.
- Compute those directories without Qt. `user_templates_dir` uses `QStandardPaths.AppConfigLocation`, which depends on the application name that only the UI sets, so the CLI and UI can disagree.
- Add the guide, templates, and examples to `package-data`.
- Double-click install for `.smanpplugin` needs file associations on three platforms and can wait.
- The repository has no license file. Choose one before inviting outside plugins, and have the scaffold ask for a license.

## Desktop UI

- The Data stage builds a new editor whenever the comparison, view point, or method changes. Unsaved drafts inside an editor would be lost on that switch, so editors should commit as they go or hand the draft to SMAnp.
- Custom widgets get theme colors from the API and a notification when the theme changes.
- Wrap widget construction and callbacks so a plugin error shows an error card with details.
- Editors sit inside the Data stage's scroll area, so they should size to their content and avoid their own outer scroll area. Drag interactions must not conflict with scrolling.
- Reusable controls and generated views should follow the existing look and the scroll gutter rules.
- A decision with unapproved plugins does not open. The Data stage never shows an editor for code this user has not approved.
- When an approved plugin is later missing or cannot run, the Data stage shows the stored payload read-only in place of its editor.

## Possible later requests

Worth keeping in mind so the API doesn't block them: one payload shared by all view points, uncertainty ranges alongside priorities, converting judgments between methods, importers and exporters, reusable interpreters and combiners, and custom limit or aggregation methods.
