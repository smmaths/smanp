# Adams AI Discussion Prioritizer

A researcher sets the context and open questions once for a comparison. Each viewpoint can explain its own needs without knowing the alternatives. An external AI proposes scores. The researcher reviews them before applying.

## Try the example

Open a copy of `Morning commute.smanp` in SMAnp. Inspect the embedded Python before approving it. In Prioritization Data, choose the comparison from Fit for daily life to Alternatives. Try the five viewpoints. All five have worked scores. Change one answer to see how the request and priorities change.

1. Select **Edit shared prompt and questions**. Use one question per line. Save the configuration for all viewpoints of this comparison. Reordering preserves answers. Renaming a question starts a new answer. Old text remains stored and is excluded from the AI request. Remove confidential data before sharing a decision.
2. Answer each question for the selected viewpoint. Save the model to persist your edits.
3. With the 0.2.0 release, select **Update this viewpoint** or **Update all outdated**. Give the copied instructions to an AI harness with CLI access on the same computer. It reads the discussion and submits the scores directly. Save the model if it has unsaved changes.
4. For a manual exchange instead, select **Copy AI request**. Inspect the text privately before pasting it into an approved external AI harness. It includes the criterion, alternatives, shared prompt, and current answers. No API key, network call or automatic AI execution is involved.
5. Copy just the JSON reply into **Review AI reply**. Review the proposed percentages and select **Apply scores**. Save the decision. Repeat for each viewpoint.

For a new model, inspect the archive with `smanp plugin inspect ARCHIVE` and review its source. If trusted, run `smanp plugin install ARCHIVE --digest DIGEST` with the reported digest. Restart SMAnp and select **Adams AI Discussion Prioritizer** from the comparison's method menu. Use a new comparison or a copy to avoid discarding existing judgments.

## Trace the calculation

Open [method.py](src/adams_discussion/method.py). Discussion.validate checks completeness and freshness. Discussion.prioritize returns raw scores. SMAnp divides each by the total. For example, scores of 90 and 30 yield 75% and 25%. These illustrative scores are a judgment, not a mathematical consequence of the answers.

[The handoff](src/adams_discussion/harness.py) shows the exact request. Use one numeric score from 0 through 100 per option ID with a positive total. The revision binds the reply to the network, comparison, viewpoint, prompt, active questions, answers and alternatives. It checks freshness, not who produced a reply. Missing or outdated results give provisional equal weights. Check the editor status before interpreting synthesis. Returning to identical inputs can restore a matching saved result.

[The desktop editor](src/adams_discussion/ui.py) uses the public SDK. The CLI operations get-discussion and set-scores accept one viewpoint at a time. The manual JSON workflow also remains available. There is no browser questionnaire.

The original trial folder retains release 0.1.0. To build a new model with 0.2.0, run `python -B demo.py OUTPUT` and then `python -B score_demo.py OUTPUT` in a fresh output directory using the updated host. These scripts use the local example source and temporary profiles. Use only the unmodified demo inputs for this replay.

## Reproduce

From this directory with SMAnp installed, run `python -B verify.py`, `smanp plugin check --static .` and `smanp plugin build .`. The capability ID is `local.adams-discussion:discussion`.
