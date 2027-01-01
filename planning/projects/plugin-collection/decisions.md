## 0001 — Separate optional packages from the application

**Superseded** by [host decision 0004](../plugin-system/decisions.md#0004--keep-optional-source-in-smanp). The original collection repository recorded the following rationale.

The owner selected the hybrid repository model for the [collection](README.md). Researchers need independent release schedules and a way to test the public SDK without relying on a source checkout.

SMAnp owns the SDK, distribution-required releases, host tests and a small teaching example. This repository owns ROC, Simos, MACBETH, Leave-One-Out, AI Markdown and Adams AI Discussion. Other maintainers can host independent packages elsewhere. One Python project can supply multiple capabilities.

A repository move changes neither the package identity nor its trust. Redistributable independent code travels with a model under its exact lock. Bundled releases remain references. Promotion to a bundled release follows the [host resolution rules](https://github.com/smmaths/smanp/blob/main/planning/projects/plugin-system/01-resolution.md) and never silently upgrades older models.

Verify that the host installs without this checkout, optional archives build independently and the original release digests survive the move. Keep project decisions local, including future cross-cutting decisions.
