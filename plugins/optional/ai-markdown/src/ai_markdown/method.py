"""Return stored scores for a markdown prompt. SMAnp never calls a model."""

import hashlib

from dataclasses import asdict
from smanp.plugin import AgentWorkflow, Invalid, Prioritizer, inputs, operation


def markdown_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class MarkdownInput:
    def parse(self, value, option_ids):
        if isinstance(value, str):
            return {"markdown": value}
        if not isinstance(value, dict) or not isinstance(value.get("markdown"), str):
            raise Invalid("Expected a markdown document")
        payload = {"markdown": value["markdown"]}
        scores = value.get("scores")
        if isinstance(scores, dict) and set(scores) == set(option_ids):
            payload["scores"] = {
                key: float(scores[key]) for key in option_ids if key in scores
            }
            payload["scores_for"] = value.get("scores_for")
            payload["generated_at"] = value.get("generated_at")
        return payload


class MarkdownPrioritizer(Prioritizer):
    name = "AI Markdown Prioritizer"
    payload = MarkdownInput()
    editor = "ui:MarkdownEditor"

    agent_workflow = AgentWorkflow(
        "get-markdown",
        "set-scores",
        "Evaluate the alternatives against the markdown. Use nonnegative scores with a positive total.",
    )

    @operation("get-markdown", readonly=True)
    def get_markdown(self, ctx):
        """Read participant text, options, stored scores and input revisions."""
        raw = ctx.payload or {}
        payload = {"markdown": raw} if isinstance(raw, str) else raw
        text = payload.get("markdown", "")
        return {
            "markdown": text,
            "options": [asdict(o) for o in ctx.options],
            "scores": payload.get("scores"),
            "markdown_hash": markdown_hash(text),
            "option_revision": ctx.option_revision,
        }

    def edit_input(self, previous, value):
        if not isinstance(value, dict) or set(value) != {"markdown"}:
            raise Invalid(
                "Supply only markdown or use the guarded set-scores operation."
            )
        return {**(previous if isinstance(previous, dict) else {}), **value}

    def needs_update(self, ctx):
        row = self.get_markdown(ctx)
        payload = ctx.payload if isinstance(ctx.payload, dict) else {}
        return bool(row["markdown"].strip()) and (
            payload.get("scores_for") != row["markdown_hash"]
            or payload.get("option_revision") != ctx.option_revision
            or set(row["scores"] or {}) != set(ctx.option_ids)
        )

    @operation(
        "set-scores",
        schema={
            "type": "object",
            "additionalProperties": {"type": "number", "minimum": 0},
        },
        example={"option-a": 2, "option-b": 1},
    )
    def set_scores(self, ctx, scores):
        """Replace only the scores for the current text and exact options."""
        row = self.get_markdown(ctx)
        if not row["markdown"].strip():
            raise Invalid("Enter markdown before scoring.")
        checked = dict(inputs.Numbers(minimum=0).parse(scores, ctx.option_ids))
        if not 0 < sum(checked.values()) < float("inf"):
            raise Invalid("Expected a positive finite total.")
        return {
            "markdown": row["markdown"],
            "scores": checked,
            "scores_for": row["markdown_hash"],
            "option_revision": ctx.option_revision,
            "generated_at": ctx.generated_at,
        }

    def prioritize(self, payload, ctx):
        scores = payload.get("scores")
        if isinstance(scores, dict) and set(scores) == set(ctx.option_ids):
            return {key: float(scores[key]) for key in ctx.option_ids}
        return {key: 1.0 for key in ctx.option_ids}

    def elicitation(self, ctx=None, **kwargs):
        return {
            "type": "module",
            "module": "survey",
            "instructions": "Write the markdown this view point wants evaluated. Scores are filled later by an agent.",
        }
