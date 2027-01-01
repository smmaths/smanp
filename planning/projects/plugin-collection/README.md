# Optional plugin collection

**Design status — Accepted** · **Cross-cutting**

The owner selected one repository with independent releases. See [the decision history](decisions.md), the [host architecture](../plugin-system/README.md) and [host issue #5](https://github.com/smmaths/smanp/issues/5). Use the [planning index](../../README.md) for new methods or work spanning the collection.

## Scope

Researchers can inspect a formula, build one plugin without the rest of the collection, install it through SMAnp and share a model with another researcher. The [catalog](../../../plugins/optional/catalog.json) is descriptive metadata. Distribution, trust and exact release selection remain host responsibilities. Automated installation, curated third-party submissions and a graphical marketplace are outside this migration.

See [release readiness](../release-readiness/README.md) for licensing, offline browser verification and independent MACBETH validation.

## Verification

Follow the [test instructions](../../../plugins/optional/README.md). Check that every package has one catalog entry and can be built and statically inspected with an installed host. Match the manifest's ID, version, data versions and capabilities. Verify mathematical examples, invalid inputs and CLI operations where supported. Review survey modules offline. Verify a second profile needs approval for embedded independent code. Check old pins separately after upgrades. Ask an unfamiliar researcher to trace a worked case without host internals and record obstacles on the relevant issue.

## New work

Use a dedicated project under planning/projects for substantial new methods. Keep mathematical derivations, alternative proposals, test oracles and decisions there. Keep the distributable explanation and cases beside the plugin. For a change to the public SDK, link the host project and define the required compatibility tests for the host and the collection.
