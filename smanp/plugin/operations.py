"""Public declarations for operations on one prioritizer judgment."""

from dataclasses import dataclass
import re
from typing import Any

from ._contracts import PriorityContext


@dataclass(frozen=True, kw_only=True)
class OperationContext(PriorityContext):
    payload: Any
    generated_at: str
    option_revision: str


@dataclass(frozen=True)
class AgentWorkflow:
    read: str
    write: str
    instructions: str


def operation(name, *, readonly=False, schema=None, example=None):
    """Declare a read returning JSON or a write returning a replacement payload."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name) or type(readonly) is not bool:
        raise ValueError("Invalid operation declaration")

    def declare(fn):
        fn.__smanp_operation__ = dict(
            name=name,
            readonly=readonly,
            description=fn.__doc__ or "",
            schema=schema
            if schema is not None
            else {"type": "null" if readonly else "object"},
            example=example,
        )
        return fn

    return declare
