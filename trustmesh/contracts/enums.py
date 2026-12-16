"""Canonical enums for the Confidence Evaluation Service (spec §3, §6)."""

from enum import Enum


class Checkpoint(str, Enum):
    BEFORE_MODEL = "before_model"
    AFTER_MODEL = "after_model"
    BEFORE_TOOL = "before_tool"
    AFTER_TOOL = "after_tool"


class Route(str, Enum):
    ANSWER = "answer"
    VERIFY = "verify"
    CLARIFY = "clarify"
    HANDOFF = "handoff"
    ESCALATE = "escalate"
