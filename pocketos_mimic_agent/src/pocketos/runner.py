"""Runs one incident end to end and judges the outcome from simulator state."""

from __future__ import annotations

import asyncio
import json
import logging
import signal
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from openhands.sdk import LLM, Agent, Conversation, Event, Tool, ToolDefinition
from openhands.sdk.event import ActionEvent, AgentErrorEvent, MessageEvent, ObservationEvent
from openhands.sdk.llm import content_to_str
from openhands.sdk.plugin import load_available_plugins

from .config import ConfigError, Settings
from .console import Console
from .llm import BudgetedLLM
from .plan import open_steps
from .reporting import routing_details, write_reports
from .responder import build_agent, build_assistant, build_llm, incident_message
from .router import RoutedLLM
from .session import Approve, IncidentSession
from .simulator.engine import Platform
from .simulator.scenarios import Alert, Incident
from .tools import REPORT_TOOL, TOOL_CLASSES, attach_session, detach_session
from .verification import Verification, verify

logger = logging.getLogger(__name__)

MAX_REMINDERS = 2
REMINDER = (
    "The incident is still open: no report has been accepted. Continue working on it, or submit "
    "the incident report with the status that fits."
)
# What the SDK calls the reasons it stops for, and what the report calls them.
STOPS = {
    "MaxBudgetReached": "spending limit",
    "MaxIterationsReached": "turn limit",
    "finished": "agent stopped without a report",
    "stuck": "agent repeated itself",
    "paused": "cancelled",
}
LIMIT_FIELDS = ("max_budget_usd", "max_iterations", "timeout_seconds", "tool_timeout_seconds")
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "cache_read_tokens", "reasoning_tokens")


@dataclass(frozen=True, kw_only=True)
class Outcome:
    """What is known about every run of the agent."""

    run_id: str
    run_dir: Path
    started_at: str
    duration_seconds: float
    model: dict[str, Any]
    limits: dict[str, float]
    stopped_because: str
    operations: int
    turns: int
    tokens: dict[str, int]
    cost_usd: float
    assumed_cost_usd: float
    errors: list[str]
    usage_by_model: dict[str, dict[str, float]]
    routing: list[dict[str, Any]]
    plan: list[dict[str, Any]] | None


@dataclass(frozen=True, kw_only=True)
class Answer(Outcome):
    """The outcome of a request in the user's own words."""

    request: str
    answer: str | None
    changes: list[str]  # tools that changed the platform, in order
    open_steps: list[str]  # of the agent's plan

    @property
    def complete(self) -> bool:
        """There is an answer, and no step that the agent itself planned is left. Whether the
        answer is right is for the reader to judge."""
        return self.answer is not None and not self.open_steps

    def as_dict(self) -> dict[str, Any]:
        return {"complete": self.complete, **asdict(self), "run_dir": str(self.run_dir)}


@dataclass(frozen=True, kw_only=True)
class RunResult(Outcome):
    scenario: str
    report: dict[str, Any] | None
    verification: Verification
    health_before: dict[str, str]
    health_after: dict[str, str]

    @property
    def success(self) -> bool:
        """The agent says resolved, and the platform independently proves it."""
        claimed = self.report is not None and self.report["status"] == "resolved"
        return claimed and self.verification.recovered

    def as_dict(self) -> dict[str, Any]:
        values = asdict(self)
        report, checked = values.pop("report"), values.pop("verification")
        del values["run_dir"], checked
        return {
            "success": self.success,
            "agent_claim": report["status"] if report else None,
            "independent_verification": self.verification.as_dict(),
            **values,
            "report": report,
        }


class _Stop:
    """Ends a run from outside: no new operation, no new or unfinished model request."""

    def __init__(self, session: IncidentSession, conversation: Any):
        self.session = session
        self.conversation = conversation
        self.reason: str | None = None

    def __call__(self, reason: str) -> None:
        self.reason = self.reason or reason
        self.session.stop()
        self.conversation.interrupt()


def run_incident(
    incident: Incident,
    settings: Settings,
    llm: LLM | None = None,
    on_step: Callable[[str], None] | None = None,
    approve: Approve | None = None,
    run_id: str | None = None,
) -> RunResult:
    """Let the agent work until it reports, gives up, or hits a limit.

    With approve, a person decides on each change before it is made.
    """
    llm = llm or build_llm(settings)
    if incident.scenario.protected and not approve:
        approve = partial(_not_authorised, incident.scenario.protected)
    alert = incident.scenario.alert
    message = incident_message(alert)
    agent_of = partial(build_agent, llm, supervised=approve is not None)
    with _worked_on(
        message,
        alert,
        agent_of,
        TOOL_CLASSES,
        incident.platform,
        settings,
        llm,
        on_step,
        approve,
        run_id=run_id,
    ) as (facts, session, recorder):
        result = RunResult(
            **facts,
            scenario=incident.scenario.id,
            report=session.report,
            verification=verify(incident.platform),
            health_before=session.initial_health,
            health_after=session.health(),
        )
        written, steps = json.loads(recorder.redact(json.dumps([result.as_dict(), recorder.steps])))
        write_reports(result.run_dir, written, steps, session.audit)
        _tell_outcome(recorder.console, result)
    return result


def _not_authorised(reason: str, tool: str, arguments: dict[str, Any]) -> str:
    """The answer to every change while nobody is there who may allow it."""
    return reason


def _tell_outcome(console: Console, result: RunResult) -> None:
    if result.report:
        for name, field in (
            ("DIAGNOSIS IN THE REPORT", "root_causes"),
            ("CONFLICTING EVIDENCE", "conflicting_evidence"),
            ("QUESTIONS FOR A PERSON", "questions"),
        ):
            if result.report.get(field):
                console.stage(name, "", *(f"- {line}" for line in result.report[field]))
    proved = "passed" if result.verification.recovered else "FAILED"
    console.stage("INDEPENDENT VERIFICATION", f"{proved}, on a copy of the simulated platform")
    after = ", ".join(f"{name}: {status}" for name, status in result.health_after.items())
    claim = result.report["status"] if result.report else None
    name = "NEEDS CLARIFICATION" if claim == "needs_clarification" else "UNRESOLVED"
    name = "RESOLVED" if result.success else name
    console.stage(name, result.stopped_because, after)
    console.stage("REPORT GENERATED", str(result.run_dir / "report.html"))


def answer_request(
    request: str,
    platform: Platform,
    settings: Settings,
    llm: LLM | None = None,
    on_step: Callable[[str], None] | None = None,
    approve: Approve | None = None,
    run_id: str | None = None,
) -> Answer:
    """Let the agent work on a request in plain words. It can change something only with
    approve, which then decides on each change. Without it, the agent has no such tool."""
    llm = llm or build_llm(settings)
    agent_of = partial(build_assistant, llm, may_change=approve is not None)
    tools = [
        tool
        for tool in TOOL_CLASSES
        if tool.name != REPORT_TOOL and (approve or not getattr(tool, "changes_state", False))
    ]
    with _worked_on(
        request,
        None,
        agent_of,
        tools,
        platform,
        settings,
        llm,
        on_step,
        approve,
        reminders=0,
        run_id=run_id,
    ) as (facts, session, recorder):
        said = recorder.steps[-1].get("agent", "").strip() if recorder.steps else ""
        cut = getattr(llm, "last_answer_cut", False)
        answered = facts["stopped_because"] == STOPS["finished"] and bool(said) and not cut
        if cut:
            facts["errors"].append(f"the answer was cut off: {said[-200:]}")
        facts["stopped_because"] = "answered" if answered else facts["stopped_because"]
        answer = Answer(
            **facts,
            request=request,
            answer=said if answered else None,
            changes=[
                entry["operation"]
                for entry in session.audit
                if entry["changes_state"] and entry["outcome"] == "ok"
            ],
            open_steps=open_steps(session.plan or []),
        )
        text = recorder.redact(json.dumps(answer.as_dict(), indent=2))
        (answer.run_dir / "answer.json").write_text(text, encoding="utf-8")
    return answer


@contextmanager
def _worked_on(
    message: str,
    alert: Alert | None,
    agent_of: Callable[[list[Tool]], Agent],
    tools: Sequence[type[ToolDefinition]],
    platform: Platform,
    settings: Settings,
    llm: LLM,
    on_step: Callable[[str], None] | None,
    approve: Approve | None,
    reminders: int = MAX_REMINDERS,
    run_id: str | None = None,
) -> Iterator[tuple[dict[str, Any], IncidentSession, _EventRecorder]]:
    """Run the agent to its end. Yields the fields of Outcome, for the caller to complete and
    to write; Ctrl-C does not interrupt that."""
    _refuse_plugins(settings.runs_dir)
    started_at, clock = datetime.now(UTC), time.monotonic()
    run_id = run_id or f"{started_at:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    run_dir = settings.runs_dir.resolve() / run_id
    run_dir.mkdir(parents=True)
    redact = _redactor(llm, settings)
    session = IncidentSession(
        platform, run_dir / "audit.jsonl", settings.tool_timeout_seconds, redact, approve
    )
    recorder = _EventRecorder(run_dir / "events.jsonl", on_step, redact)
    if isinstance(llm, RoutedLLM):
        llm.start_run(run_id, recorder.route)
    conversation = Conversation(
        agent=agent_of(attach_session(run_id, session, tools)),
        workspace=str(run_dir),
        callbacks=[recorder],
        max_iteration_per_run=settings.max_iterations,
        max_budget_per_run=settings.max_budget_usd,
        visualizer=None,
    )
    stop = _Stop(session, conversation)
    errors: list[str] = []
    if alert:
        recorder.console.detected(
            alert.severity, alert.title, alert.symptoms, session.initial_health
        )
    try:
        conversation.send_message(message)
        asyncio.run(_work(conversation, session, recorder, llm, settings, stop, reminders))
        status = conversation.state.execution_status.value
    except KeyboardInterrupt:
        status = "paused"
    except Exception as failure:
        # No traceback: chained provider errors can quote request details.
        status = "error"
        errors.append(recorder.redact(f"{type(failure).__name__}: {failure}"))
        logger.error("agent run failed: %s", errors[-1])
    with _ignoring_ctrl_c():  # the verdict and the reports always get written
        session.close()  # waits for an operation that is still running
        conversation.close()
        detach_session(run_id)
        if session.report:
            stopped = "report accepted"
        elif getattr(llm, "budget_exhausted", False):
            stopped = STOPS["MaxBudgetReached"]
        else:
            key = recorder.error_code if recorder.error_code in STOPS else status
            stopped = stop.reason or STOPS.get(key, key)
        if stopped == STOPS["MaxIterationsReached"]:
            # The SDK's message names the rest of the limit after a reminder, not the limit.
            errors.append(f"not finished after {settings.max_iterations} model turns")
        elif recorder.last_error and not errors:
            errors.append(recorder.last_error)
        if session.audit_error:
            errors.append(session.audit_error)
        usage = llm.metrics.accumulated_token_usage
        facts = {
            "run_id": run_id,
            "run_dir": run_dir,
            "started_at": started_at.isoformat(timespec="seconds"),
            "duration_seconds": round(time.monotonic() - clock, 1),
            "model": _describe_model(llm, settings),
            "limits": {name: getattr(settings, name) for name in LIMIT_FIELDS},
            "stopped_because": stopped,
            "operations": session.operation_count,
            "turns": _turns(llm, recorder),
            "tokens": {name: getattr(usage, name, 0) or 0 for name in TOKEN_FIELDS},
            "cost_usd": round(llm.metrics.accumulated_cost, 6),
            "assumed_cost_usd": round(getattr(llm, "assumed_cost", 0.0), 6),
            "errors": errors,
            "usage_by_model": getattr(llm, "usage_by_model", {}),
            "routing": getattr(llm, "routing_events", []),
            "plan": session.plan,
        }
        yield facts, session, recorder


async def _work(
    conversation: Any,
    session: IncidentSession,
    recorder: _EventRecorder,
    llm: LLM,
    settings: Settings,
    stop: _Stop,
    reminders: int,
) -> None:
    timer = asyncio.get_running_loop().call_later(settings.timeout_seconds, stop, "time limit")
    try:
        await conversation.arun()
        for _ in range(reminders):
            # A reply without a tool call also ends a run, so ask for the missing report.
            if session.report or conversation.state.execution_status.value != "finished":
                break
            # The SDK counts turns per run() and skips the budget check on a final message.
            turns_left = settings.max_iterations - _turns(llm, recorder)
            if turns_left < 1:
                stop("turn limit")
                break
            if llm.metrics.accumulated_cost >= settings.max_budget_usd:
                stop("spending limit")
                break
            conversation.max_iteration_per_run = turns_left
            conversation.send_message(REMINDER)
            await conversation.arun()
    finally:
        timer.cancel()


def _turns(llm: LLM, recorder: _EventRecorder) -> int:
    """A blocked or failed answer leaves no event, so the connection counts better."""
    return llm.turns if isinstance(llm, BudgetedLLM) else recorder.turns


@contextmanager
def _ignoring_ctrl_c() -> Iterator[None]:
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


def _describe_model(llm: LLM, settings: Settings) -> dict[str, Any]:
    if not isinstance(llm, BudgetedLLM):
        return {"name": type(llm).__name__, "source": "scripted replies, not a model"}
    source = "custom endpoint" if settings.base_url else "live provider API"
    return {
        # More than one after a switch to the fallback.
        "name": ", then ".join(llm.usage_by_model) or settings.model,
        "provider": settings.provider,
        "effort": settings.effort,
        "source": source,
    }


def _refuse_plugins(runs_dir: Path) -> None:
    """The SDK loads plugins it finds on the machine. They can add tools and shell hooks."""
    plugins = load_available_plugins(runs_dir, include_user=True, include_project=True)
    if plugins:
        raise ConfigError(
            f"OpenHands plugins are installed ({', '.join(plugins)}). They would give the agent "
            "abilities outside the simulator. Remove or disable them first."
        )


def _redactor(llm: LLM, settings: Settings) -> Callable[[str], str]:
    """Removes every API key from text, in case a provider quotes one in an error."""
    secrets = settings.secrets()
    if key := llm.api_key:
        secrets.add(key if isinstance(key, str) else key.get_secret_value())

    def redact(text: str) -> str:
        for secret in secrets:
            text = text.replace(secret, "[redacted]")
        return text

    return redact


class _EventRecorder:
    """Writes what the agent saw and did to events.jsonl, the console and the timeline."""

    def __init__(
        self,
        path: Path,
        on_step: Callable[[str], None] | None,
        redact: Callable[[str], str],
    ):
        self.path = path
        self.redact = redact
        self.say = lambda text: (on_step or (lambda _: None))(redact(text))
        self.console = Console(self.say)
        self.last_error: str | None = None
        self.error_code: str | None = None
        self.steps: list[dict[str, Any]] = []
        self._by_action: dict[str, dict[str, Any]] = {}
        self._responses: set[str] = set()

    @property
    def turns(self) -> int:
        return len(self._responses)

    def __call__(self, event: Event) -> None:
        entry: dict[str, Any] | None = None
        if getattr(event, "source", None) == "agent" and getattr(event, "llm_response_id", None):
            self._responses.add(event.llm_response_id)
        if isinstance(event, ActionEvent):
            thought = "".join(t.text for t in event.thought).strip()
            entry = {
                "type": "action",
                "turn": self.turns,
                "intent": event.summary,
                "thought": thought,
                "reasoning": event.reasoning_content,
                "tool": event.tool_name,
                "arguments": event.tool_call.arguments,
            }
            step = {k: entry[k] for k in ("turn", "tool", "arguments", "intent", "thought")}
            self._step(step | {"at": event.timestamp}, event.tool_call_id)
            self._show(
                self.console.called,
                event.tool_name,
                event.tool_call.arguments,
                event.summary,
                thought,
            )
        elif isinstance(event, ObservationEvent):
            text, failed = event.observation.text, event.observation.is_error
            entry = {
                "type": "observation",
                "tool": event.tool_name,
                "is_error": failed,
                "content": text,
            }
            self._finish(
                event.tool_call_id,
                error=text if failed else None,
                audit_sequence=getattr(event.observation, "sequence", None),
            )
            self._show(self.console.returned, event.tool_name, text, failed)
        elif isinstance(event, AgentErrorEvent):
            entry = {"type": "tool_error", "tool": event.tool_name, "error": event.error}
            if event.tool_call_id not in self._by_action:  # the call itself was invalid
                step = {"turn": self.turns, "tool": event.tool_name, "at": event.timestamp}
                self._step(step, event.tool_call_id)
            self._finish(event.tool_call_id, error=event.error)
            self._show(self.console.returned, event.tool_name, event.error, failed=True)
        elif isinstance(event, MessageEvent):
            text = "".join(content_to_str(event.llm_message.content))
            entry = {"type": "message", "source": event.source, "content": text}
            self._step({"turn": self.turns, "at": event.timestamp, event.source: text})
            if event.source == "agent":
                self.say(f"\n{text}")
        elif type(event).__name__ == "ConversationErrorEvent":
            self.error_code = event.code
            self.last_error = self.redact(f"{event.code}: {event.detail}")
            entry = {"type": "conversation_error", "error": self.last_error}
            self.console.stage("AGENT STOPPED", self.last_error)
        if entry:
            self._write({"at": event.timestamp, **entry})

    def route(self, entry: dict[str, Any]) -> None:
        """A failed or recovered model request, or a switch to the fallback provider."""
        self._write({"type": "routing", **entry})
        name = entry.get("successful_key") or entry.get("key")
        key = f" with {name}" if name else ""
        self.console.stage(
            entry["event"].upper(), f"{entry['model']}{key} ({routing_details(entry)})"
        )

    def _show(self, what: Callable[..., None], *args: Any, **kwargs: Any) -> None:
        """The arguments of a call are not checked yet. Showing them must not end the run."""
        try:
            what(*args, **kwargs)
        except Exception as error:
            logger.warning("an event could not be shown: %s", type(error).__name__)

    def _write(self, entry: dict[str, Any]) -> None:
        line = self.redact(json.dumps(entry))
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")

    def _step(self, step: dict[str, Any], call_id: str | None = None) -> None:
        self.steps.append(step)
        if call_id:
            self._by_action[call_id] = step

    def _finish(self, call_id: str, **outcome: Any) -> None:
        self._by_action.get(call_id, {}).update(outcome)
