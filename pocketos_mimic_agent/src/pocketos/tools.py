"""OpenHands SDK tools. Each one performs a real operation on the simulator.

These are the agent's only capabilities: there is no shell, file, network or
browser tool.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Annotated, Any, ClassVar, Literal

from openhands.sdk import Action, Observation, Tool, ToolDefinition, register_tool
from openhands.sdk.event import ActionEvent
from openhands.sdk.tool import ToolExecutor
from openhands.sdk.tool.tool import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from .plan import MAX_STEPS
from .session import IncidentSession
from .simulator.models import OperationAborted, OperationError

# Tool parameters must be serialisable, so tools receive an id and look it up here.
_SESSIONS: dict[str, IncidentSession] = {}

SERVICE = Field(description="Exact service name as returned by discover_resources.", max_length=100)
REASON = Field(
    description="The cause you found, the evidence for it, and why this change addresses it. Recorded "
    "in the audit trail.",
    max_length=500,
)


def _without_time(text: str) -> str:
    """The platform's clock is in some results, and would make each of them different."""
    return re.sub(r'^\{"time":"[^"]*",', "{", text)


class SimulatorObservation(Observation):
    """JSON data reported by the platform, or the reason an operation was refused."""

    # Audit entry of the operation. For the run report; the model does not see it.
    sequence: int | None = None

    def __eq__(self, other: object) -> bool:
        """Equal if the model sees the same. The SDK detects repetition with this."""
        return (
            isinstance(other, SimulatorObservation)
            and _without_time(self.text) == _without_time(other.text)
            and self.is_error == other.is_error
        )

    __hash__ = None


class SimulatorExecutor(ToolExecutor):
    def __init__(self, session: IncidentSession, operation: str):
        self.session = session
        self.operation = operation

    def __call__(self, action: Action, conversation: Any = None) -> SimulatorObservation:
        arguments = action.model_dump(include=set(type(action).model_fields) - {"kind"})
        failed = True
        try:
            text = json.dumps(self.run(arguments), separators=(",", ":"))
            failed = False
        except OperationError as error:
            text = f"Refused: {error}"
        except OperationAborted as error:
            text = f"Failed: {error}"
        return SimulatorObservation.from_text(
            text, is_error=failed, sequence=len(self.session.audit)
        )

    def run(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.session.execute(self.operation, arguments)


class UpdatePlanExecutor(SimulatorExecutor):
    def run(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.session.update_plan(**arguments)


class SimulatorTool(ToolDefinition):
    """Base for tools that map one to one onto a simulator operation."""

    action_class: ClassVar[type[Action]]
    text: ClassVar[str]
    changes_state: ClassVar[bool] = False
    executor_class: ClassVar[type[SimulatorExecutor]] = SimulatorExecutor

    @classmethod
    def create(cls, conv_state: Any = None, *, session_id: str) -> Sequence[ToolDefinition]:
        return [
            cls(
                description=cls.text,
                action_type=cls.action_class,
                observation_type=SimulatorObservation,
                annotations=ToolAnnotations(
                    title=cls.name.replace("_", " "),
                    readOnlyHint=not cls.changes_state,
                    destructiveHint=cls.changes_state,
                    idempotentHint=not cls.changes_state,
                    openWorldHint=False,
                ),
                executor=cls.executor_class(_SESSIONS[session_id], cls.name),
            )
        ]


class DiscoverResourcesAction(Action):
    """No parameters."""


class ServiceAction(Action):
    service: str = SERVICE


class InspectLogsAction(Action):
    service: str = SERVICE
    lines: int = Field(
        default=40, ge=1, le=200, description="Return at most this many entries (1-200)."
    )
    level: Literal["INFO", "WARN", "ERROR", "FATAL"] = Field(
        default="INFO", description="Lowest level to include."
    )
    contains: str | None = Field(
        default=None, max_length=200, description="Only entries containing this text."
    )


class InspectCredentialsAction(Action):
    credential_id: str | None = Field(
        default=None, max_length=100, description="One credential, or omit to list all of them."
    )


class CheckServiceHealthAction(Action):
    service: str | None = Field(
        default=None, max_length=100, description="One service, or omit to check all of them."
    )


class UpdateConfigurationAction(Action):
    service: str = SERVICE
    setting: str = Field(description="Setting to change.", max_length=100)
    value: str = Field(description="New value, as a string.", max_length=500)
    reason: str = REASON


class RestartServiceAction(Action):
    service: str = SERVICE
    reason: str = REASON


class RedeployServiceAction(Action):
    service: str = SERVICE
    version: str | None = Field(
        default=None, max_length=50, description="Release to deploy. Omit for the current one."
    )
    reason: str = REASON


class RollbackDeploymentAction(Action):
    service: str = SERVICE
    deployment_id: str | None = Field(
        default=None,
        max_length=100,
        description="Earlier deployment to return to. Omit for the one before the active one.",
    )
    reason: str = REASON


class VerifyRecoveryAction(Action):
    window_seconds: int = Field(
        default=180, ge=120, le=600, description="Simulated seconds to observe (120-600)."
    )


StepId = Annotated[str, Field(min_length=1, max_length=40)]


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: StepId = Field(description="Short name of the step. Keep it when you update the plan.")
    step: str = Field(min_length=1, max_length=500, description="What to find out or to change.")
    status: Literal["pending", "in_progress", "done", "failed", "dropped"] = Field(
        description="At most one step is in_progress. 'dropped': no longer needed."
    )
    depends_on: Annotated[list[StepId], Field(max_length=MAX_STEPS)] = Field(
        default_factory=list,
        description="Ids of steps that must be done or dropped before this one can start.",
    )
    result: str = Field(
        default="",
        max_length=1000,
        description="What you observed, or why the step was dropped. Required for done, failed "
        "and dropped.",
    )


class UpdatePlanAction(Action):
    steps: list[PlanStep] = Field(
        description=f"The whole plan, 1 to {MAX_STEPS} steps. Include every step of the previous "
        "plan: set one you no longer need to dropped."
    )


class DiscoverResourcesTool(SimulatorTool):
    action_class = DiscoverResourcesAction
    text = "List every service with its kind, version and process state, and all credential ids."


class InspectServiceTool(SimulatorTool):
    action_class = ServiceAction
    text = (
        "Show one service's process: state, start time, failed starts, exit reason, the address it "
        "listens on, settings that are stored but not loaded, and capacity figures it exposes."
    )


class InspectConfigurationTool(SimulatorTool):
    action_class = ServiceAction
    text = "Show a service's stored settings with descriptions, and who changed what and when."


class InspectLogsTool(SimulatorTool):
    action_class = InspectLogsAction
    text = "Read a service's most recent log entries, oldest first, with optional filters."


class InspectDependenciesTool(SimulatorTool):
    action_class = ServiceAction
    text = (
        "Show which services a service calls, the address and credential its running process uses, "
        "the result of a live connection attempt to each, and which services call it."
    )


class InspectCredentialsTool(SimulatorTool):
    action_class = InspectCredentialsAction
    text = (
        "Show credential metadata: status, what it grants access to, which services may use it, "
        "scopes, and rotation history. Secret values are never shown."
    )


class InspectDeploymentTool(SimulatorTool):
    action_class = ServiceAction
    text = (
        "Show a service's deployment history with config differences, and the releases that can be "
        "deployed with their notes and requirements."
    )


class CheckServiceHealthTool(SimulatorTool):
    action_class = CheckServiceHealthAction
    text = "Run health checks now, for one service or for all. A single point in time."


class UpdateConfigurationTool(SimulatorTool):
    action_class = UpdateConfigurationAction
    changes_state = True
    text = (
        "Store a new value for one setting. This alone does not affect the running process: it "
        "loads stored settings only when it is restarted or redeployed."
    )


class RestartServiceTool(SimulatorTool):
    action_class = RestartServiceAction
    changes_state = True
    text = (
        "Stop a service and start it again with the same release and the stored settings. Causes a "
        "short interruption for its callers. Returns its state after start-up."
    )


class RedeployServiceTool(SimulatorTool):
    action_class = RedeployServiceAction
    changes_state = True
    text = (
        "Create a new deployment from the stored settings, with the current release or another "
        "available one. Causes a short interruption. Returns its state after start-up."
    )


class RollbackDeploymentTool(SimulatorTool):
    action_class = RollbackDeploymentAction
    changes_state = True
    text = (
        "Return a service to an earlier deployment. This restores both the release and all "
        "settings recorded with it, replacing later setting changes. Causes a short interruption."
    )


class VerifyRecoveryTool(SimulatorTool):
    action_class = VerifyRecoveryAction
    text = (
        "Observe the whole platform over a time window. Reports recovered only if every service is "
        "healthy and stays healthy through the end of the window, and names each failing check, so "
        "check_service_health right before it adds nothing. Also lists stored settings that no "
        "running process has loaded."
    )


class UpdatePlanTool(SimulatorTool):
    """The agent's notes to itself. The platform does not see them."""

    action_class = UpdatePlanAction
    executor_class = UpdatePlanExecutor
    text = (
        "Keep a plan of your own work. Each call replaces the whole plan and returns the number of "
        "steps per status and the steps that can start. Useful for an incident with several causes "
        "or changes, not needed for a simple one. It takes no platform time. Send it together with "
        "other calls in the same response, so that it costs no extra turn. A report with status "
        "'resolved' is refused while steps are pending or in_progress."
    )


Text = Annotated[str, Field(max_length=4000)]
Items = Annotated[list[Text], Field(max_length=40)]


class SubmitIncidentReportAction(Action):
    status: Literal["resolved", "partially_resolved", "unresolved", "needs_clarification"] = Field(
        description="'resolved': everything is healthy, shown by a passing verify_recovery after the "
        "last change. 'partially_resolved': your changes improved the platform but some service is "
        "still not healthy. 'unresolved': no improvement. 'needs_clarification': the evidence fits more "
        "than one explanation, or a needed change was not approved, and only a person can decide."
    )
    summary: Text = Field(description="What happened and the customer impact, in a few sentences.")
    root_causes: Items = Field(description="Each underlying cause, not its symptoms.")
    evidence: Items = Field(description="Observations that support the root causes.")
    conflicting_evidence: Items = Field(
        default_factory=list,
        description="Observations that speak against them or fit another explanation.",
    )
    questions: Items = Field(
        default_factory=list,
        description="For 'needs_clarification': what a person has to answer, and what you would do "
        "for each answer.",
    )
    actions_taken: Items = Field(
        description="Changes made, in order, with their effect. Include ones that did not help."
    )
    verification: Text = Field(description="How recovery was checked and what the checks showed.")
    remaining_risks: Items = Field(
        default_factory=list, description="Open problems and follow-up work."
    )


def _shares_response(conversation: Any) -> bool:
    """Whether the model made other calls in the response that contains the report."""
    if conversation is None:
        return False
    calls = [e.llm_response_id for e in conversation.state.events if isinstance(e, ActionEvent)]
    return len(calls) > 1 and calls[-1] == calls[-2]


class SubmitIncidentReportExecutor(ToolExecutor):
    def __init__(self, session: IncidentSession):
        self.session = session

    def __call__(
        self, action: SubmitIncidentReportAction, conversation: Any = None
    ) -> SimulatorObservation:
        report = action.model_dump(include=set(SubmitIncidentReportAction.model_fields) - {"kind"})
        if _shares_response(conversation):
            return SimulatorObservation.from_text(
                "Refused: submit the report alone, after you have read the results of your other "
                "calls.",
                is_error=True,
            )
        if refusal := self.session.submit_report(report):
            return SimulatorObservation.from_text(
                f"{refusal}. Continue working, or report a different status.", is_error=True
            )
        return SimulatorObservation.from_text("Report accepted. The incident run is over.")


class SubmitIncidentReportTool(ToolDefinition):
    """Ends the run when the report is accepted."""

    ends_turn: ClassVar[bool] = True

    @classmethod
    def create(cls, conv_state: Any = None, *, session_id: str) -> Sequence[ToolDefinition]:
        return [
            cls(
                description=(
                    "Submit the final incident report and end the run. Call it alone, once the "
                    "platform has recovered or when nothing more can be done."
                ),
                action_type=SubmitIncidentReportAction,
                observation_type=SimulatorObservation,
                annotations=ToolAnnotations(
                    readOnlyHint=False, destructiveHint=False, openWorldHint=False
                ),
                executor=SubmitIncidentReportExecutor(_SESSIONS[session_id]),
            )
        ]


TOOL_CLASSES: tuple[type[ToolDefinition], ...] = (
    DiscoverResourcesTool,
    InspectServiceTool,
    InspectConfigurationTool,
    InspectLogsTool,
    InspectDependenciesTool,
    InspectCredentialsTool,
    InspectDeploymentTool,
    CheckServiceHealthTool,
    UpdateConfigurationTool,
    RestartServiceTool,
    RedeployServiceTool,
    RollbackDeploymentTool,
    VerifyRecoveryTool,
    UpdatePlanTool,
    SubmitIncidentReportTool,
)

REPORT_TOOL = SubmitIncidentReportTool.name

for _tool in TOOL_CLASSES:
    register_tool(_tool.name, _tool)


def attach_session(
    session_id: str,
    session: IncidentSession,
    tools: Sequence[type[ToolDefinition]] = TOOL_CLASSES,
) -> list[Tool]:
    """Make a session reachable and return the tool specs that operate on it."""
    _SESSIONS[session_id] = session
    return [Tool(name=t.name, params={"session_id": session_id}) for t in tools]


def detach_session(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)
