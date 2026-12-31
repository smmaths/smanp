# Resolution, trust and persistence

Use the [Cursor lock example, review prompt and Awesome walkthrough](research/cursor/02-embedding-versioning-trust.md) with the following rules.

## Open protocol

1. Read bounded metadata and bytes once, without importing or compiling contributed code. Check both ZIP layers for duplicate or ambiguous paths, traversal, links, unsupported binaries and excessive expansion. Reject malformed manifests, duplicate JSON keys, missing locks for qualified IDs and inconsistent references. Inventory every network including inactive subnetworks, node and network interpreters, custom combiner expressions and decision helper code. Include legacy files. See [network fields](../../../smanp/model/network.py) and [execution sites](../../../smanp/synthesis/stepwise.py).
2. Match the lock to verified content. Use SHA-256 over a versioned canonical sequence of sorted UTF-8 paths and file bytes, each length-prefixed. Include the manifest, browser modules and resources. Exclude ZIP metadata. Keep the digest outside the hashed manifest. Verify embedded bytes even if an installed copy exists. A corrupt embedded member blocks opening. A different installed digest never substitutes for the requested one.
3. Keep approval in a shared, Qt-independent per-user store. Recommend a canonical file path plus digest for decision-only approval, with separate code-kind tags for model sources. Save As or moving the file may prompt again. Hash exact model source text with its role. Trust bundled code by explicit shipped digest, never by publisher label. Verify the same immutable bytes are loaded after approval. Recheck changes before execution, including live edits, reloads and IPC.
4. If any present executable content lacks approval, keep the entire workspace closed. List every item, use site, claimed author, digest and survey module. Offer Review with an AI agent, Approve and open, or Cancel. Review exports inert source and a summary to a fresh local folder. Warn about private model data before handing it to an agent. Review never grants trust. CLI returns structured errors. Collect all approvals before the first import.
5. Only then construct the decision, migrate supported data and load compatible capabilities. Apply this boundary to the public library, CLI, startup, refresh, imports, previews and desktop. Revoke access on untrust before the next operation. For an edited code block, stage changes outside the active calculation, require approval before applying and allow cancellation without losing the previous version.

| Condition after inspection | Result |
|---|---|
| Exact approved compatible copy | Ready. A conflicting installed release remains visible as a warning. |
| Reference-only plugin absent | Open with unavailable controls. Never approve unseen bytes. Recheck when located. |
| Same ID/version but only a different digest available | Report conflict. Keep the wrong copy unloaded. |
| Approved but incompatible or failed | Preserve raw data and show the error. Disable dependent operations unless eligible for saved priorities. |
| Present but unapproved, even if incompatible | Closed. No editor, synthesis, export or fallback. |
| Expected embedded member absent or altered | Invalid package. Offer static diagnostics only. |

Installation with explicit confirmation grants user-wide approval for that artifact. A CLI agent must obtain separate user direction before granting trust, including via install. A generic yes flag must not silently authorize unfamiliar code. For source projects, distinguish static inspection from build, link, preview and dynamic tests that execute author code. Require an intentional local development action before executing a source tree. Downloaded or extracted code does not become trusted by being local.

## Storage and reproduction

- Keep the lock in model.json and immutable source ZIPs under plugins/. Use a distinct schema for plugin decisions. [A1 found schema 3 already in use](A1-baseline.md#storage-and-intentional-differences). Preserve v1 reads and existing v2 and v3 writes without plugins. Old readers cannot enforce the new approval policy on code-only v2 files. Never promise compatibility merely because a promoted plugin is embedded.
- Resolve one version per package per decision. Preserve bare built-in IDs. Scan comparisons in every network and analysis instances before pruning unused locks. Preserve missing references and opaque data on Save As. Retain upgrade history independently of active locks. For nonredistributable packages, store acquisition metadata only.
- Separate release version, minimum compatible API minor within a major, capability data version and content digest. Record host, Python and numerical library versions. Run trusted known-answer cases once per digest and runtime combination. Surface drift with expected and actual results and provenance. Never silently rewrite historical results on inspection.
- Save normalized local priorities in plugins/saved-priorities.json by network, comparison and view point. Fingerprint the capability, digest, data version, payload and entire calculation context, including ordered IDs, names, settings, rating scales and inversion. Use canonical finite JSON. Preserve matching records during unavailable saves. Validate vector shape and values before reuse.
- Require explicit opt-in for synthesis using matching saved values. Report every substituted row in results, CLI and reports. A changed input invalidates that row. A scenario that changes it must stop. Saved values cannot validate new answers, run missing analyses or stand in for the implementation. Distinguish them from AI Markdown scores, which are ordinary persisted input. Analysis results remain transient.

## Upgrade transaction

For Awesome 1.4 embedded alongside bundled 2.0, bind existing and new comparisons in that decision to 1.4. A fresh decision may select 2.0. Mount both versions under separate import namespaces for preview.

Approve the target first. Freeze the original revision, clone the decision and migrate settings once per comparison, payloads once per view point and analysis options once per instance through successive data versions. Include inactive networks. Validate every conversion. Compare local and final scores, ranks and diagnostics even when schemas match. Clearly identify unavailable baselines and require acknowledgement. Allow downgrade only with matching data versions and successful validation.

Preview is read-only. Apply only if the source revision and target digest still match. Save to a copy or atomically replace the original, update history, lock, caches and model clock, then refresh the window. Failure or cancellation leaves the original unchanged. Refuse in-place CLI upgrade while a window owns the file.
