"""Score one person's answers against a shared set of questions."""

from dataclasses import asdict, dataclass
import hashlib
import json

from smanp.plugin import (
    AgentWorkflow,
    operation,
    Incomplete,
    Invalid,
    Prioritizer,
    inputs,
)


@dataclass(frozen=True)
class Settings:
    prompt: str = "Infer what matters to the respondent. Score how well each option meets those needs. Give greater weight to explicitly stated constraints."
    questions: str = (
        "What would a good outcome look like in your daily life?\n"
        "What constraints or frustrations would you most like to avoid?\n"
        "What trade-offs would you be willing to make?"
    )

    def __post_init__(self):
        if not self.prompt.strip() or not self.items:
            raise Invalid("Enter a shared prompt and at least one question.")
        if len(self.items) != len(set(self.items)):
            raise Invalid("Each question must be distinct.")

    @property
    def items(self):
        return [line.strip() for line in self.questions.splitlines() if line.strip()]


def discussion(ctx, answers):
    """Use question text as the key so reordering cannot swap two answers."""
    return {
        "context": ctx.settings.prompt,
        "criterion": asdict(ctx.source) if ctx.source else None,
        "discussion": [
            {"question": q, "answer": answers.get(q, "")} for q in ctx.settings.items
        ],
        "alternatives": [asdict(option) for option in ctx.options],
    }


def revision(ctx, answers):
    # Include the scope without sending participant identifiers to the harness.
    data = [
        ctx.network_id,
        ctx.key,
        ctx.view_point_id,
        ctx.inverted,
        discussion(ctx, answers),
    ]
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def require_answers(ctx, answers):
    if any(not answers.get(q, "").strip() for q in ctx.settings.items):
        raise Incomplete("Answer each question before requesting scores.")


def checked_scores(scores, ids):
    checked = dict(inputs.Numbers(minimum=0, maximum=100).parse(scores, ids))
    if not any(checked.values()):
        raise Invalid("At least one alternative must have a positive score.")
    return checked


class Answers:
    def parse(self, value, option_ids):
        if not isinstance(value, dict) or set(value) - {"answers", "result"}:
            raise Invalid("Expected answers and an optional AI result.")
        answers = value.get("answers")
        if not isinstance(answers, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in answers.items()
        ):
            raise Invalid("Each question needs a text answer.")
        if "result" in value:
            result = value["result"]
            if not isinstance(result, dict) or set(result) != {"revision", "scores"}:
                raise Invalid("Expected revision and scores.")
            if not isinstance(result["revision"], str) or not isinstance(
                result["scores"], dict
            ):
                raise Invalid("Invalid revision or score mapping.")
        return value


class Discussion(Prioritizer):
    name = "Adams AI Discussion Prioritizer"
    Settings = Settings
    editor = "ui:DiscussionEditor"
    payload = Answers()

    agent_workflow = AgentWorkflow(
        "get-discussion",
        "set-scores",
        "Infer preferences from the indirect discussion. Score each alternative's fit "
        "from 0 to 100. Give equally supported options equal scores. Use a positive total.",
    )

    @operation("get-discussion", readonly=True)
    def get_discussion(self, ctx):
        """Read the shared context, active questions, answers, alternatives and prior scores."""
        payload = ctx.payload or {}
        answers = payload.get("answers", {})
        return {
            **discussion(ctx, answers),
            "scores": payload.get("result", {}).get("scores"),
            "needs_update": self.needs_update(ctx),
        }

    def edit_input(self, previous, value):
        if not isinstance(value, dict) or set(value) != {"answers"}:
            raise Invalid(
                "Supply only answers or use the guarded set-scores operation."
            )
        return {**(previous or {}), **value}

    def needs_update(self, ctx):
        payload = ctx.payload or {}
        answers = payload.get("answers", {})
        try:
            require_answers(ctx, answers)
        except Incomplete:
            return False
        return payload.get("result", {}).get("revision") != revision(ctx, answers)

    @operation(
        "set-scores",
        schema={
            "type": "object",
            "additionalProperties": {"type": "number", "minimum": 0, "maximum": 100},
        },
        example={"option-a": 90, "option-b": 30},
    )
    def set_scores(self, ctx, scores):
        """Score one complete discussion, preserving the participant's answers."""
        answers = (ctx.payload or {}).get("answers", {})
        require_answers(ctx, answers)
        return {
            "answers": answers,
            "result": {
                "revision": revision(ctx, answers),
                "scores": checked_scores(scores, ctx.option_ids),
            },
        }

    def validate(self, payload, ctx):
        answers = payload["answers"]
        require_answers(ctx, answers)
        result = payload.get("result")
        if result is None:
            raise Incomplete("Waiting for AI scores.")
        if result["revision"] != revision(ctx, answers):
            raise Incomplete(
                "Discussion or alternatives changed. Request fresh scores."
            )
        checked_scores(result["scores"], ctx.option_ids)

    def prioritize(self, payload, ctx):
        # SMAnp divides each reviewed score by the sum of all scores.
        return payload["result"]["scores"]
