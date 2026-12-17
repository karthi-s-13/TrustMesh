"""Shortening old tool results until a request fits."""

import json

import pytest
from openhands.sdk.event import AgentErrorEvent
from openhands.sdk.llm import ImageContent, Message, MessageToolCall, TextContent, ThinkingBlock

from pocketos.context import fit
from pocketos.simulator.models import OperationError
from pocketos.simulator.operations import Operations
from pocketos.tools import SimulatorObservation

LONG = json.dumps({"entries": ["postgres refused the connection"] * 60})
REFUSAL = "Refused: " + "the value is not allowed here. " * 60


def message(role, text="", **fields):
    return Message(role=role, content=[TextContent(text=text)], **fields)


def step(number, tool, text, is_error=False, **arguments):
    """One tool call and its result, as the SDK puts them in a request."""
    call_id = f"call_{number}"
    arguments = json.dumps(arguments)
    call = MessageToolCall(id=call_id, name=tool, arguments=arguments, origin="completion")
    content = SimulatorObservation.from_text(text, is_error=is_error).to_llm_content
    return [
        message("assistant", f"Step {number}.", tool_calls=[call]),
        Message(role="tool", content=content, name=tool, tool_call_id=call_id),
    ]


def conversation(*results):
    """A system and a user message, then a call and a result for each (tool, text, is_error)."""
    messages = [message("system", "rules " * 100), message("user", "incident " * 100)]
    for number, result in enumerate(results):
        messages += step(number, *result)
    return messages


def text_of(item):
    return "".join(c.text for c in item.content if isinstance(c, TextContent))


def size(messages):
    return sum(len(text_of(m)) for m in messages)


def shortened(before, after):
    """Positions, among the tool results, of those that changed."""
    pairs = [(b, a) for b, a in zip(before, after, strict=True) if b.role == "tool"]
    return [i for i, (b, a) in enumerate(pairs) if a != b]


def order(messages):
    """The order in which results are given up, found by lowering the limit step by step."""
    given_up, limit = [], size(messages)
    while True:
        sent, number = fit(messages, limit, size)
        given_up += [i for i in shortened(messages, sent) if i not in given_up]
        assert number == len(given_up)
        if size(sent) > limit:
            return given_up
        limit = size(sent) - 1


@pytest.mark.parametrize("spare", [0, 1])
def test_a_request_that_fits_is_sent_unchanged(spare):
    messages = conversation(*[("inspect_logs", LONG)] * 6)
    sent, number = fit(messages, size(messages) + spare, size)
    assert (sent, number) == (messages, 0)
    assert sent is not messages


def test_one_token_too_many_costs_only_the_oldest_result():
    messages = conversation(*[("inspect_logs", LONG)] * 6)
    sent, number = fit(messages, size(messages) - 1, size)
    assert number == 1
    assert shortened(messages, sent) == [0]


def test_oldest_results_go_first_then_the_newest_three_but_never_the_last_message():
    assert order(conversation(*[("inspect_logs", LONG)] * 6)) == [0, 1, 2, 3, 4]


def test_the_last_result_can_be_shortened_once_another_message_follows():
    messages = [*conversation(*[("inspect_logs", LONG)] * 4), message("user", "Continue.")]
    assert order(messages) == [0, 1, 2, 3]


@pytest.mark.parametrize("tool", [*sorted(Operations.MUTATING), "update_plan", "verify_recovery"])
def test_changes_plan_and_verification_are_kept_longer_than_other_old_results(tool):
    logs = ("inspect_logs", LONG)
    assert order(conversation((tool, LONG), logs, logs, logs, logs, logs)) == [1, 2, 0, 3, 4]


def test_refusals_are_kept_longer_than_other_old_results():
    logs = ("inspect_logs", LONG)
    refused = ("inspect_logs", REFUSAL, True)
    assert order(conversation(refused, logs, logs, logs, logs, logs)) == [1, 2, 0, 3, 4]


def test_errors_from_the_sdk_are_kept_longer_than_other_old_results():
    logs = ("inspect_logs", LONG)
    messages = conversation(logs, logs, logs, logs, logs, logs)
    error = "Error validating tool 'inspect_logs': " + "unknown parameter. " * 60
    messages[3] = AgentErrorEvent(
        error=error, tool_name="inspect_logs", tool_call_id="call_0"
    ).to_llm_message()
    assert order(messages) == [1, 2, 0, 3, 4]


@pytest.mark.parametrize(("length", "touched"), [(400, 0), (401, 1)])
def test_short_results_are_never_touched(length, touched):
    result = ("submit_incident_report", "{" + "x" * (length - 1))
    messages = conversation(result, ("inspect_logs", "{}"))
    sent, number = fit(messages, 0, size)
    assert number == touched
    assert size(sent) < size(messages) if touched else sent == messages


def test_a_replacement_that_would_not_be_shorter_is_not_made():
    tool = "invented_by_the_model_" * 20
    messages = conversation((tool, "{" + "x" * 500), ("inspect_logs", "{}"))
    assert fit(messages, 0, size) == (messages, 0)


def test_the_replacement_says_what_happened():
    messages = conversation(("inspect_logs", LONG), ("inspect_logs", LONG))
    sent, _ = fit(messages, 0, size)
    start, note = text_of(sent[3])[:250], text_of(sent[3])[250:]
    assert start == LONG[:250]
    assert "hortened" in note
    assert "inspect_logs" in note
    assert str(len(LONG)) in note
    assert "Call the tool again for the current state" in note


@pytest.mark.parametrize("tool", sorted(Operations.MUTATING))
def test_the_replacement_never_suggests_repeating_a_change(tool):
    messages = conversation((tool, LONG), ("inspect_logs", LONG))
    note = text_of(fit(messages, 0, size)[0][3])[250:]
    assert tool in note
    assert "Call the tool again" not in note
    assert "Inspect the service again for the current state" in note


def test_a_refusal_still_reads_as_a_refusal():
    messages = conversation(("restart_service", REFUSAL, True), ("inspect_logs", LONG))
    text = text_of(fit(messages, 0, size)[0][3])
    assert text.startswith("[An error occurred during execution.]\nRefused: ")


def test_everything_but_the_text_of_results_survives():
    messages = conversation(*[("inspect_logs", LONG)] * 5)
    picture = ImageContent(image_urls=["data:image/png;base64,AAAA"])
    messages[1] = Message(role="user", content=[TextContent(text=LONG), picture])
    messages[2] = messages[2].model_copy(
        update={
            "thinking_blocks": [ThinkingBlock(thinking=LONG, signature="s")],
            "reasoning_content": LONG,
        }
    )
    messages[3] = messages[3].model_copy(update={"content": [*messages[3].content, picture]})
    sent, number = fit(messages, 0, size)
    assert number == 4
    for before, after in zip(messages, sent, strict=True):
        if before.role == "tool":
            assert after.model_dump(exclude={"content"}) == before.model_dump(exclude={"content"})
        else:
            assert after == before
    assert picture in sent[3].content


def test_the_input_is_never_changed():
    messages = conversation(*[("inspect_logs", LONG)] * 6)
    copies = [m.model_copy(deep=True) for m in messages]
    identities = [id(m) for m in messages]
    _, number = fit(tuple(messages), 0, size)
    fit(messages, 0, size)
    assert number == 5
    assert messages == copies
    assert [id(m) for m in messages] == identities


def test_count_is_called_at_most_once_per_shortened_message():
    calls = []

    def count(messages):
        calls.append(1)
        return size(messages)

    results = [("inspect_logs", LONG), ("inspect_service", "{}")] * 10
    _, number = fit(conversation(*results), 0, count)
    assert number == 10
    assert len(calls) == 1 + number


def test_an_empty_conversation_is_returned_as_it_is():
    assert fit([], -1, size) == ([], 0)


def investigation(ops):
    """Thirty real results: a survey of the platform, a refused change, a repair, more reading."""
    services = [s["name"] for s in ops.discover_resources()["services"]]
    plan = [("discover_resources", {}), ("check_service_health", {})]
    for operation in (
        "inspect_configuration",
        "inspect_logs",
        "inspect_dependencies",
        "inspect_deployment",
    ):
        plan += [(operation, {"service": name}) for name in services]
    plan[8:8] = [
        ("update_configuration", {"service": "nowhere", "setting": "A", "value": "b"}),
        ("rollback_deployment", {"service": "api-service"}),
        ("verify_recovery", {}),
    ]
    plan = [*plan[:29], ("check_service_health", {})]
    messages = [message("system", "rules " * 500), message("user", "The API is down.")]
    for number, (operation, arguments) in enumerate(plan):
        if operation in Operations.MUTATING:
            arguments["reason"] = "evidence"
        try:
            text, refused = json.dumps(getattr(ops, operation)(**arguments), indent=1), False
        except OperationError as error:
            text, refused = f"Refused: {error}", True
        messages += step(number, operation, text, refused, **arguments)
    return messages


def test_a_long_real_investigation_fits_with_the_recent_results_whole(incident_ops):
    def tokens(messages):
        return len(json.dumps([m.model_dump() for m in messages])) // 4

    messages = investigation(incident_ops("cascading-config"))
    results = [m for m in messages if m.role == "tool"]
    assert len(results) == 30
    full = tokens(messages)
    limit = full * 3 // 4
    sent, number = fit(messages, limit, tokens)

    assert tokens(sent) <= limit < full
    changed = shortened(messages, sent)
    assert number == len(changed) > 5
    assert max(changed) < 27
    ordinary = [
        i
        for i, m in enumerate(results[:27])
        if len(text_of(m)) > 400
        and m.name not in {*Operations.MUTATING, "verify_recovery"}
        and not text_of(m).startswith("[An error")
    ]
    assert changed == ordinary[:number]
    assert [m.tool_calls for m in sent] == [m.tool_calls for m in messages]
    assert [m.tool_call_id for m in sent] == [m.tool_call_id for m in messages]

    # Restoring the last shortened result would break the limit again.
    position = messages.index(results[changed[-1]])
    assert tokens([*sent[:position], messages[position], *sent[position + 1 :]]) > limit
