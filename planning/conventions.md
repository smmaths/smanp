# Planning conventions

[Planning index](README.md) · [Plugin example](projects/plugin-system/README.md)

## Choose the smallest useful record

| Work | Where it belongs |
|---|---|
| Localized fix with clear expected behavior | Issue and tests. Skip a planning document. |
| Project with design tradeoffs | One permanent projects/short-name.md document linked from the index. |
| Multi-stage effort | projects/short-name/README.md, supporting specifications, acceptance tests and optional research/author/ directories. Link a parent issue and independently deliverable child issues when useful. |

Choose lowercase, hyphenated names. Keep paths stable through delivery. Link related documents with relative Markdown links. Keep unpublished papers and private publication notes out of version control under the [repository guidance](../AGENTS.md).

## From idea to delivery

1. **Explore.** Start locally or from an existing issue. Check for prior work. Record the problem, users, exclusions and examples. Preserve independent proposals and label their assumptions.
2. **Consolidate.** Designate one project entry point. Separate owner decisions, recommendations and unresolved questions. Include measurable outcomes, failure cases, compatibility and tests. Link the design from the index.
3. **Review.** Use Draft for exploration, Under review for a proposed baseline, Accepted after explicit agreement and Superseded with a link to the replacement. Keep the index and project header aligned. A settled individual decision can coexist with an unaccepted overall design.
4. **Hand off.** Before substantial implementation, look for existing tracking. When authorized, link an existing issue or create one for the outcome. Divide work only when parts can be implemented and verified separately. Research can remain local while issue creation is deferred.
5. **Implement and verify.** Cite the applicable design section and tests in the change. Update the specification if the agreed design changes. Put lasting verification procedures and fixtures in the repository. Put run results, assignment, blockers and progress on GitHub. A Projects board can display the same issues without another status list.
6. **Finish.** Check acceptance evidence, update product documentation and link the merged change to tracking. Retain research and decisions. Closing an issue does not supersede a design.

## Linking without duplicating

After documents are pushed, link from GitHub to the project README on the default branch for the current design. Use a commit permalink to a specific section for a fixed acceptance baseline. Link back from the project and index to the parent issue. For a child issue, reference its work package and relevant acceptance criteria. Keep implementation checkboxes on GitHub only. Do not paste the full specification into issue text.

If discussion changes the design, capture the agreed outcome and rationale in Markdown and link the discussion. If an issue conflicts with an accepted decision, surface the conflict before changing affected behavior. Preserve superseded decisions and link replacements in both directions.

## Where decisions live

Keep decisions with the project that explains them. A short rationale can stay in the project document. For longer records, copy the [decision template](templates/decision.md) into the project's optional `decisions.md` and link it from the project README. Number records within each project, keeping existing identifiers stable. See [plugin versioning](projects/plugin-system/decisions.md).

When a concern such as numerical reproducibility needs its own context across projects, create a regular project under `projects/` and label it **Cross-cutting** in the index. Document the shared rationale, affected projects and verification there. Link back from each affected project instead of duplicating the decision. If the scope of an existing decision expands, preserve its history and link to the new home.
