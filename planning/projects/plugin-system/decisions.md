# Plugin system decisions

## 0001 — Keep exact plugin releases across decision opens

**Accepted** in the [owner decisions on versioning and promotion](research/cursor/README.md#decisions-needed). Applies to the [plugin system](README.md).

### Context

A patch or adoption into the application can change a researcher's results even when the stored judgments still validate. Selecting the newest compatible release on open would conceal that change.

### Decision

Keep the exact release and content digest used by each decision. Never upgrade on open, even for patches. Promoted plugins retain their identity. ~~Promoted plugins remain embedded.~~ The [official release policy](#0002--one-plugin-architecture-with-official-releases-supplied-by-smanp) supersedes this embedding rule. Changing releases requires an explicit upgrade with a preview.

### Consequences and verification

Different decisions may need different releases simultaneously. Preserve the original when migration fails. An unavailable release cannot be silently replaced. Exact code alone cannot reproduce every numerical runtime. See [resolution rules](01-resolution.md) and the [Awesome acceptance trial](03-delivery.md#awesome-acceptance-trial).

## 0002 — One plugin architecture with official releases supplied by SMAnp

**Accepted by the project owner.** Supersedes only the embedding clause of 0001 and the earlier [research recommendation](research/cursor/README.md#decisions-needed). Exact version pinning remains in force.

### Context

Researchers should be able to study any existing method as a working example of the public API. Maintaining a privileged implementation path would let the SDK omit features researchers need. Shipping the same code inside every model would also duplicate the application distribution.

### Decision

Implement every existing prioritizer and analysis as a first-party plugin through the same public architecture available to third parties. Official releases ship with SMAnp. Store their exact references in decisions and never embed their code. When an older installation lacks a required official release, tell the user to update SMAnp to use the model.

### Consequences and verification

Distribution determines where code comes from and how its digest is trusted. It grants no additional programming interfaces. Preserve the distinction between an earlier independent release and a later official release of the same plugin. See [resolution](01-resolution.md#official-releases) and [acceptance tests](03-delivery.md#first-party-plugin-acceptance).

## 0003 — Maintain optional plugins separately

**Superseded** by [0004](#0004--keep-optional-source-in-smanp). The following describes the original split.

SMAnp supplies the SDK, required first-party packages and a self-contained inverse-cost and shortlist tutorial. [smmaths/smanp-plugins](https://github.com/smmaths/smanp-plugins) maintains ROC, Simos, MACBETH, Leave-One-Out, AI Markdown and Adams AI Discussion as individually versioned packages. Independent authors can also maintain their own repositories.

This boundary lets researchers test against an installed host and publish on their own schedules. Repository ownership gives no approval or embedding privileges. Decisions 0001 and 0002 still apply. Preserve existing IDs, archive contents and lock semantics. Test the host wheel without a collection checkout and verify optional package digests and integration tests in the collection. See the [collection decision](https://github.com/smmaths/smanp-plugins/blob/main/planning/projects/plugin-collection/decisions.md).

## 0004 — Keep optional source in SMAnp

**Accepted** by owner direction. Supersedes 0003 and [collection decision 0001](../plugin-collection/decisions.md).

Keep the six maintained projects, catalog and integration tests in [plugins/optional](../../../plugins/optional/). A single checkout lets researchers review SDK changes alongside working examples and use one planning and issue process. Independent authors may still publish elsewhere.

Only the source location changes. Preserve IDs, versions, release bytes and model locks. Optional code requires explicit installation or approval of embedded redistributable code. It receives no implicit trust or automatic discovery. Decisions 0001 and 0002 still govern resolution and promotion.

Check the wheel and source distribution for leaks. Run the collection outside the checkout against an installed wheel, rebuilding each archive and comparing its digest with the catalog. The standalone tutorial must still work without the collection.
