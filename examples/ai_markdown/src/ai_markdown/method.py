"""Return stored scores for a markdown prompt. SMAnp never calls a model."""

import hashlib

from smanp.plugin import Prioritizer


def markdown_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class MarkdownInput:
    def parse(self, value, option_ids):
        if isinstance(value, str):
            return {"markdown": value}
        if not isinstance(value, dict) or not isinstance(value.get("markdown"), str):
            from smanp.plugin import Invalid

            raise Invalid("Expected a markdown document")
        payload = {"markdown": value["markdown"]}
        scores = value.get("scores")
        if isinstance(scores, dict) and set(scores) == set(option_ids):
            payload["scores"] = {key: float(scores[key]) for key in option_ids if key in scores}
            payload["scores_for"] = value.get("scores_for")
            payload["generated_at"] = value.get("generated_at")
        return payload


class MarkdownPrioritizer(Prioritizer):
    name = "AI Markdown Prioritizer"
    payload = MarkdownInput()
    editor = "ui:MarkdownEditor"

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
