"""Makes a conversation fit a small request limit by shortening old tool results.

Only the copy that is sent changes; the conversation itself keeps the full text.
"""

from collections.abc import Callable, Sequence

from openhands.sdk.llm import Message, TextContent

from .simulator.operations import Operations

KEEP_WHOLE = 3  # newest tool results
SHORT = 400  # characters; results up to this length are never touched
EXCERPT = 250  # characters kept of a shortened result
IMPORTANT = Operations.MUTATING | {"update_plan", "verify_recovery"}


def fit(
    messages: Sequence[Message], limit: int, count: Callable[[Sequence[Message]], int]
) -> tuple[list[Message], int]:
    """Return the messages to send and how many tool results were shortened.

    Shortens only as many as needed. If the result is still over `limit`, nothing
    more can be shortened.
    """
    sent = list(messages)
    shortened = 0
    if count(sent) <= limit:
        return sent, shortened
    for index in _candidates(messages):
        replacement = _shorten(messages[index])
        if replacement is None:
            continue
        sent[index] = replacement
        shortened += 1
        if count(sent) <= limit:
            break
    return sent, shortened


def _candidates(messages: Sequence[Message]) -> list[int]:
    """Positions of the tool results, in the order in which they may be shortened."""
    results = [i for i, message in enumerate(messages) if message.role == "tool"]
    older, newest = results[:-KEEP_WHOLE], results[-KEEP_WHOLE:]
    older.sort(key=lambda i: _is_important(messages[i]))  # stable: stays oldest first
    return [i for i in older + newest if i != len(messages) - 1]


def _is_important(result: Message) -> bool:
    # Platform data is always a JSON object. Refusals and errors, ours and the SDK's, are prose.
    return result.name in IMPORTANT or not _text(result).startswith("{")


def _text(message: Message) -> str:
    return "".join(part.text for part in message.content if isinstance(part, TextContent))


def _shorten(result: Message) -> Message | None:
    """A shorter copy, or None if there is nothing to gain."""
    text = _text(result)
    if len(text) <= SHORT:
        return None
    # Never invite the model to repeat a change just to read its result again.
    again = "Inspect the service" if result.name in Operations.MUTATING else "Call the tool"
    note = (
        f"\n[Shortened: first {EXCERPT} of {len(text)} characters of this {result.name} result. "
        f"{again} again for the current state.]"
    )
    if EXCERPT + len(note) >= len(text):
        return None
    other = [part for part in result.content if not isinstance(part, TextContent)]
    excerpt = TextContent(
        text=text[:EXCERPT] + note, cache_prompt=any(part.cache_prompt for part in result.content)
    )
    return result.model_copy(update={"content": [excerpt, *other]})
