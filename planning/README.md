# Saint Martin ANP planning

Start here for proposed changes, their design rationale and how to verify them. See [product documentation](../docs/) for current behavior and [GitHub Issues](https://github.com/smmaths/smanp/issues) for work, discussion and delivery status.

## Project index

| Project | Design status | Scope and verification | Tracking |
|---|---|---|---|
| [Plugin system](projects/plugin-system/README.md) | Under review | [Work packages A–G and acceptance examples](projects/plugin-system/03-delivery.md) | [#5](https://github.com/smmaths/smanp/issues/5) |
| [Optional plugin collection](projects/plugin-collection/README.md) | Accepted | Cross-cutting · [Catalog and installed SDK tests](../plugins/optional/) | [#5](https://github.com/smmaths/smanp/issues/5) |
| [Release readiness](projects/release-readiness/README.md) | Under review | Cross-cutting · Native desktop verification and release decisions R1–R5 | [#18](https://github.com/smmaths/smanp/issues/18) |

## How to use this space

- **Planning a project?** Read the [conventions](conventions.md) and copy the [project template](templates/project.md). A single document is enough for most designs.
- **Implementing a change?** Read the project, its decisions and any linked cross-cutting projects and identify the acceptance tests for your scope.
- **Reviewing an alternative?** Keep independent proposals in the project's research directory. Record durable decisions using the [decision template](templates/decision.md).

Use the same index for features, infrastructure, research and architectural changes. Mark projects that span several areas as **Cross-cutting** and link them from affected projects.
