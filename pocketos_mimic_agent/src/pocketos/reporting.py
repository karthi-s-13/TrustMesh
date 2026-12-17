"""Writes result.json, report.md and report.html for one run.

Both reports show the same sections. Verdict, health, timeline effects and
remediation history come from the simulator. Text written by the agent is always
marked as such and escaped, so it cannot pass for a verdict.
"""

from __future__ import annotations

import html
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .verification import SOAK_SECONDS, STABLE_SECONDS

Record = dict[str, Any]
NONE = "-"
MAX_CELL = 600
HEALTH = ("down", "unhealthy", "degraded", "healthy")  # worst to best


class Status(str):
    """A finding of the simulator. Only these are coloured, so agent text cannot imitate one."""


@dataclass(frozen=True)
class Table:
    headers: tuple[str, ...]
    rows: list[tuple[str, ...]]


@dataclass(frozen=True)
class Quote:
    """Text in the agent's own words."""

    items: list[str]


Section = tuple[str, list["Table | Quote | str"]]


def write_reports(run_dir: Path, result: Record, steps: list[Record], audit: list[Record]) -> None:
    (run_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    sections = _sections(result, steps, audit)
    title = f"Incident run {result['run_id']}"
    _write(run_dir / "report.md", _markdown(title, sections))
    _write(run_dir / "report.html", _html(title, result["success"], sections))


def _write(path: Path, text: str) -> None:
    # Models sometimes write half of a character pair, which UTF-8 cannot encode.
    path.write_text(text, encoding="utf-8", errors="replace")


# ----------------------------------------------------------------- content


def _sections(result: Record, steps: list[Record], audit: list[Record]) -> list[Section]:
    report = result["report"]
    sections: list[Section] = [
        ("Outcome", [_outcome(result)]),
        ("Infrastructure health", [_health(result)]),
        ("Independent verification", _verification(result)),
    ]
    if report:
        causes = report["root_causes"] or ["none given"]
        sections += [
            ("Root causes, as the agent explains them", [Quote(causes)]),
            ("Agent's summary", [Quote([report["summary"]])]),
            ("Evidence cited by the agent", [Quote(report["evidence"] or ["none given"])]),
            ("Actions, as the agent tells them", [Quote(report["actions_taken"] or ["none"])]),
        ]
    else:
        sections.append(("Root causes, as the agent explains them", ["No report was accepted."]))
    if result.get("plan"):
        sections.append(("Plan, as the agent kept it", [_plan(result["plan"])]))
    sections += [
        ("Timeline", [_timeline(steps, audit)]),
        ("Remediation history", [_remediation(audit)]),
        ("Recovery checks during the run", [_recovery_checks(audit)]),
    ]
    if report:
        sections += [
            (
                "How the agent says it checked recovery",
                ["Durations in this text are simulated time.", Quote([report["verification"]])],
            ),
            (
                "Evidence against it, or for another explanation",
                [Quote(report.get("conflicting_evidence") or ["none given"])],
            ),
            *(
                [("Questions that a person has to answer", [Quote(report["questions"])])]
                if report.get("questions")
                else []
            ),
            ("Remaining risks named by the agent", [Quote(report["remaining_risks"] or ["none"])]),
        ]
    if result.get("routing"):
        sections.append(
            ("Failed requests, recoveries and provider switches", [_routing(result["routing"])])
        )
    sections.append(("Usage and limits", [_usage(result)]))
    return sections


def _outcome(result: Record) -> Table:
    check, model = result["independent_verification"], result["model"]
    name = model["name"] + (f", effort {model['effort']}" if "effort" in model else "")
    rows = [
        ("Success", _yes(result["success"])),
        (
            "Independent verification",
            Status("recovered" if check["recovered"] else "NOT recovered"),
        ),
        ("Agent's claim", result["agent_claim"] or "no report"),
        ("Stopped because", result["stopped_because"]),
        ("Scenario", result["scenario"]),
        ("Model", f"{name} ({model['source']})"),
        ("Started", result["started_at"]),
        *(("Error", error) for error in result["errors"]),
    ]
    return Table(("", ""), rows)


def _health(result: Record) -> Table:
    before, after = result["health_before"], result["health_after"]
    return Table(
        ("Service", "Before", "After"), [(n, Status(before[n]), Status(after[n])) for n in before]
    )


def _verification(result: Record) -> list[Table | str]:
    check = result["independent_verification"]
    soak = f"simulated {SOAK_SECONDS // 60}-minute soak"
    stable = f"Every service is healthy in the last {STABLE_SECONDS} seconds of a {soak}"
    rows = [
        (stable, _yes(check["stable"])),
        ("A customer request passes every hop", _yes(check["transaction"])),
        ("Every service restarts from its stored settings", _yes(check["durable"])),
        *(("Problem", problem) for problem in check["problems"]),
    ]
    note = "Done on a copy of the final state after the agent stopped, without its claims."
    return [note, Table(("Check", "Result"), rows)]


def _plan(steps: list[Record]) -> Table:
    rows = [
        (s["id"], s["step"], s["status"], ", ".join(s["depends_on"]) or NONE, s["result"] or NONE)
        for s in steps
    ]
    return Table(("Step", "What", "Status", "Depends on", "Result"), rows)


def _timeline(steps: list[Record], audit: list[Record]) -> Table:
    rows = []
    for number, step in enumerate(steps, 1):
        time = step["at"][11:19]
        if "tool" not in step:
            source = next(s for s in ("agent", "user", "environment") if s in step)
            who = "agent says" if source == "agent" else "told to the agent"
            rows.append((str(number), time, str(step["turn"]), who, step[source], NONE))
            continue
        intent = step.get("intent") or ""
        if intent.startswith(f"{step['tool']}: {{"):  # the SDK's filler when there is none
            intent = ""
        words = " / ".join(filter(None, (intent, step.get("thought"))))
        action = f"{step['tool']} {_arguments(step.get('arguments'))}".strip()
        outcome = _step_outcome(step, audit)
        rows.append((str(number), time, str(step["turn"]), action, words or NONE, outcome))
    return Table(("#", "Time", "Turn", "Action", "In the agent's words", "Outcome"), rows)


def _step_outcome(step: Record, audit: list[Record]) -> str:
    if step.get("error"):
        return step["error"]
    if "error" not in step:
        return "not finished"
    sequence = step.get("audit_sequence")
    if sequence is None:
        return "ok"
    entry = audit[sequence - 1]
    if entry["operation"] == "verify_recovery":
        return Status("recovered" if entry["result"].get("recovered") else "not recovered")
    return _effect(entry) if entry["changes_state"] else "ok"


def _arguments(raw: str | None) -> str:
    try:
        values = json.loads(raw or "{}")
    except ValueError:
        return raw or ""
    if not isinstance(values, dict):
        return str(raw)
    hidden = ("summary", "reason", "security_risk")
    if "root_causes" in values:
        values = {"status": values.get("status")}
    if isinstance(values.get("steps"), list):
        values = {"steps": len(values["steps"])}
    return ", ".join(f"{k}={v}" for k, v in values.items() if k not in hidden and v is not None)


def _remediation(audit: list[Record]) -> Table | str:
    rows = []
    for entry in audit:
        if not entry["changes_state"]:
            continue
        given = entry["arguments"]
        values = {k: v for k, v in given.items() if k != "reason" and v is not None}
        change = f"{entry['operation']} " + ", ".join(f"{k}={v}" for k, v in values.items())
        effect = entry["result"].get("error") or _effect(entry)
        rows.append(
            (str(entry["sequence"]), change, given.get("reason") or NONE, entry["outcome"], effect)
        )
    if not rows:
        return "The agent changed nothing."
    headers = ("Operation", "Change", "Reason given by the agent", "Accepted", "Measured effect")
    return Table(headers, rows)


def _effect(entry: Record) -> str:
    changes = entry["health_changes"]
    effect = ", ".join(f"{n}: {c['before']} -> {c['after']}" for n, c in changes.items())
    if entry["operation"] == "update_configuration":
        return effect or "stored; takes effect at the next start"
    if any(HEALTH.index(c["after"]) > HEALTH.index(c["before"]) for c in changes.values()):
        return effect
    return f"did not help: {effect or 'no service changed health'}"


def _recovery_checks(audit: list[Record]) -> Table | str:
    rows = []
    for entry in audit:
        result = entry["result"]
        if entry["operation"] == "verify_recovery" and entry["outcome"] == "ok":
            unhealthy = ", ".join(result["unhealthy_services"]) or NONE
            passed = Status("recovered" if result["recovered"] else "not recovered")
            check = f"{result['observed_seconds']}-second simulated recovery verification"
            rows.append((str(entry["sequence"]), check, passed, unhealthy))
        elif entry["operation"] == "submit_incident_report" and entry["outcome"] == "refused":
            rows.append((str(entry["sequence"]), NONE, Status("report refused"), result["refused"]))
    if not rows:
        return "The agent did not run a recovery check."
    return Table(("Operation", "Check", "Result", "Unhealthy services or reason"), rows)


def _usage(result: Record) -> Table:
    tokens, limits = result["tokens"], result["limits"]
    cost = f"${result['cost_usd']:.4f} of ${limits['max_budget_usd']:.2f}"
    if result["assumed_cost_usd"]:
        cost += f", of which ${result['assumed_cost_usd']:.4f} assumed for unreported requests"
    rows = [
        ("Estimated cost", cost),
        ("Model turns", f"{result['turns']} of {limits['max_iterations']}"),
        ("Duration", f"{result['duration_seconds']} s of {limits['timeout_seconds']:g} s"),
        ("Operations", str(result["operations"])),
        *((name.replace("_", " ").capitalize(), f"{n:,}") for name, n in tokens.items()),
    ]
    for model, used in result.get("usage_by_model", {}).items():
        counts = [used.get(name, 0) for name in ("requests", "prompt_tokens", "completion_tokens")]
        text = "{:,} requests, {:,} prompt and {:,} completion tokens".format(*counts)
        rows.append((model, f"{text}, ${used.get('cost_usd', 0):.4f}"))
    return Table(("", ""), rows)


def _routing(events: list[Record]) -> Table:
    rows = []
    for e in events:
        key = e.get("successful_key") or e.get("key") or NONE
        details = routing_details(e)
        rows.append((e["at"][11:19], str(e["turn"]), e["event"], e["model"], key, details))
    return Table(("Time", "Turn", "Event", "Model", "Key variable", "Details"), rows)


def routing_details(event: Record) -> str:
    """One line for people. Says nothing about what the provider did not state."""
    parts = [event.get("outcome"), event["reason"]]
    if status := event.get("http_status"):
        parts.append(f"HTTP {status}")
    if limit := event.get("quota_id") or event.get("limit"):
        parts.append(f"limit: {limit}")
    if asked := event.get("requested_delay_seconds"):
        parts.append(f"provider asks for {asked:g} s")
    if event.get("key_retired"):
        parts.append("key not used again")
    elif rest := event.get("key_rest_seconds"):
        parts.append(f"key rests {rest:g} s")
    if event.get("retry_delay_seconds") is not None:
        parts.append(f"next try after {event['retry_delay_seconds']:.3g} s")
    if wait := event.get("wait_seconds"):
        parts.append(f"waits {wait:.3g} s")
    if "attempt" in event:
        parts.append(f"attempt {event['attempt']}")
    return ", ".join(filter(None, parts))


def _yes(value: bool) -> str:
    return Status("yes" if value else "NO")


# --------------------------------------------------------------- rendering


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_CELL else text[: MAX_CELL - 3] + "..."


def _markdown(title: str, sections: Iterable[Section]) -> str:
    lines = [f"# {title}"]
    for heading, blocks in sections:
        lines += ["", f"## {heading}"]
        for block in blocks:
            lines.append("")
            if isinstance(block, Table):
                lines.append(_markdown_row(block.headers))
                lines.append("|---" * len(block.headers) + "|")
                lines += [_markdown_row(_short(cell) for cell in row) for row in block.rows]
            elif isinstance(block, Quote):
                quoted = [_plain(" ".join(item.split())) for item in block.items]
                bullet = "- " if len(quoted) > 1 else ""
                lines += [f"> {bullet}{item}" for item in quoted]
            else:
                lines.append(block)
    return "\n".join(lines) + "\n"


def _markdown_row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(_plain(cell).replace("|", "\\|") for cell in cells) + " |"


def _plain(text: str) -> str:
    """No HTML, headings, links or images from text that a model or a log wrote."""
    text = text.replace("\\", "\\\\").replace("[", "\\[")
    text = text.replace("&", "&amp;").replace("<", "&lt;")
    return f"\\{text}" if text.startswith(("#", ">", "-", "+", "*", "=", "~", "`")) else text


STATUS_CLASS = {
    "good": ("healthy", "yes", "recovered", "resolved"),
    "bad": ("down", "unhealthy", "NO", "NOT recovered", "not recovered", "unresolved", "failed"),
    "warn": ("degraded", "partially_resolved", "needs_clarification", "refused", "report refused"),
}
STYLE = """
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--ink:#1a2230;--soft:#5b6678;
--line:#dde2ea;--good:#0b7a45;--bad:#b3261e;--warn:#8a5a00}
@media(prefers-color-scheme:dark){:root{--bg:#12161d;--card:#1a202a;--ink:#e6eaf1;--soft:#9aa6b8;
--line:#2d3645;--good:#4cc38a;--bad:#ff8a80;--warn:#f0b849}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:28px 18px 60px}
h1{font-size:22px;margin:0 0 6px}
h2{font-size:16px;margin:30px 0 8px}
.verdict{font-size:18px;font-weight:600;margin:0}
.box{background:var(--card);border:1px solid var(--line);border-radius:8px;overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;vertical-align:top;padding:7px 12px;border-bottom:1px solid var(--line);
overflow-wrap:anywhere;min-width:64px}
th{white-space:nowrap}
tr:last-child td{border-bottom:0}
th{color:var(--soft);font-size:13px;font-weight:600}
blockquote{margin:0;padding:10px 14px;background:var(--card);border-left:3px solid var(--soft)}
blockquote p{margin:4px 0}
.good{color:var(--good);font-weight:600}.bad{color:var(--bad);font-weight:600}
.warn{color:var(--warn);font-weight:600}
"""


def _html(title: str, success: bool, sections: Iterable[Section]) -> str:
    verdict = "Recovered, and independently verified" if success else "Not a success"
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body><main>",
        f"<h1>{html.escape(title)}</h1>",
        f'<p class="verdict {"good" if success else "bad"}">{verdict}</p>',
    ]
    for heading, blocks in sections:
        parts.append(f"<h2>{html.escape(heading)}</h2>")
        for block in blocks:
            if isinstance(block, Table):
                parts.append(_html_table(block))
            elif isinstance(block, Quote):
                items = "".join(f"<p>{html.escape(item)}</p>" for item in block.items)
                parts.append(f"<blockquote>{items}</blockquote>")
            else:
                parts.append(f"<p>{html.escape(block)}</p>")
    parts.append("</main></body></html>")
    return "\n".join(parts)


def _html_table(table: Table) -> str:
    head = ""
    if any(table.headers):
        head = "<tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in table.headers) + "</tr>"
    rows = "".join("<tr>" + "".join(map(_html_cell, row)) + "</tr>" for row in table.rows)
    return f'<div class="box"><table>{head}{rows}</table></div>'


def _html_cell(text: str) -> str:
    known = STATUS_CLASS.items() if isinstance(text, Status) else ()
    style = next((name for name, words in known if text in words), "")
    attribute = f' class="{style}"' if style else ""
    return f"<td{attribute}>{html.escape(_short(text))}</td>"
