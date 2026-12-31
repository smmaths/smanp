# Plugin system decisions

## 0001 — Keep exact plugin releases across decision opens

**Accepted** in the [owner decisions on versioning and promotion](research/cursor/README.md#decisions-needed). Applies to the [plugin system](README.md).

### Context

A patch or adoption into the application can change a researcher's results even when the stored judgments still validate. Selecting the newest compatible release on open would conceal that change.

### Decision

Keep the exact release and content digest used by each decision. Never upgrade on open, even for patches. Promoted plugins retain their identity and remain embedded. Changing releases requires an explicit upgrade with a preview.

### Consequences and verification

Different decisions may need different releases simultaneously. Preserve the original when migration fails. An unavailable release cannot be silently replaced. Exact code alone cannot reproduce every numerical runtime. See [resolution rules](01-resolution.md) and the [Awesome acceptance trial](03-delivery.md#awesome-acceptance-trial).
