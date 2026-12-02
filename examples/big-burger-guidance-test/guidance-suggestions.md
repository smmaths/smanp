# Suggested guidance / tooling changes

General improvements to agentic design guidance and related CLI behavior.

How to **run** an exercise of the workflow: [`docs/agentic-anp-guidance-testing.md`](../../docs/agentic-anp-guidance-testing.md). Do not put test-procedure steps in Core playbooks or agent skills.

## Do now (guidance)

1. **Read Setup documents before a package exists** — **complete**  
   Playbook and skill protocol: read every context document and attachment before a package exists; ask if none; cite sources.

2. **Say whether the link list is complete** — **complete**  
   Playbook plus dense-network and influence-network cards: state complete, sample, or supplied later. Apply builds only listed connections. No densify step in the script.

3. **Confirm loop is chat, then a new plan** — **complete**  
   Playbook and skill: brief is for reading; toggles are view points and attachments; structure edits are chat → updated plan → re-render.

4. **Mode when there are no subnets yet** — **complete**  
   Playbook and subnet-modes: mode is stored for later subnets; keep `v1` without arguing when there are none yet. `apply-plan` now defaults to `v1` when `subnetwork_mode` is missing.

## Do later (separate from suggest → confirm → build)

5. **Data stage after a confirmed build**  
   Suggest → confirm → build still stops before judgment values. When the user asks for synthesis, point at the existing Data CLI (`set-judgment`, `set-method`, `backfill-from-supermatrix`) per view point. Do not put numeric payloads in the plan schema. Do not make elicitation part of the design skill’s default path.

6. **Do not read synthesis as elicited preference until judgments exist**  
   Equal alternative scores (1/N, which is 1/3 only when there are three alternatives) can be a real symmetric result. Call a ranking uninformative when scores are uniform **and** the comparisons are missing or still at defaults. The converse is also true: a partial link list with empty judgments can produce **unequal** scores (the default local priorities follow whichever edges were drawn). Do not report that as a market-share finding. Do not hard-code an equal-thirds warning.

## Tooling (not guidance text)

7. **Keep the apply/render fixes**  
   Already in code; don’t regress: reuse an existing Default view point instead of failing; create alternatives before connections that name them; `render-plan` must accept a missing synthesizer block.

8. **Resolve attachment paths from the plan file**  
   `apply-plan` currently treats `source.path` as cwd-relative, so a valid plan fails unless the shell is the repo root. Resolve relative paths against the plan file’s directory, and keep a checklist line when the file is still missing.
