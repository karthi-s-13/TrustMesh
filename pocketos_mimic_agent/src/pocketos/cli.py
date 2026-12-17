"""Command line: list scenarios, look at a broken platform, run the agent, compare runs."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from .config import FALLBACKS, PROVIDERS, ConfigError, Route, Settings, load_settings
from .quota import QuotaBookError
from .simulator.scenarios import AMBIGUOUS, RANDOM, SCENARIOS, Incident, start_incident
from .simulator.topology import build_platform

ALL = "all"
PROXY_VARIABLES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not args.verbose:
        # It warns on every run that the conversation is kept in memory. That is intended.
        logging.getLogger("openhands.sdk.conversation.state").setLevel(logging.ERROR)
    try:
        return args.action(args)
    except (ConfigError, QuotaBookError, OSError) as error:
        print(f"Cannot start: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Cancelled", file=sys.stderr)
        return 130


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pocketos", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    commands = parser.add_subparsers(required=True)

    def command(name: str, action, text: str) -> argparse.ArgumentParser:
        added = commands.add_parser(name, help=text)
        added.set_defaults(action=action)
        return added

    command("scenarios", _scenarios, "list incident scenarios")
    command("tools", _tools, "list every tool the agent can call")
    check = command("check", _check, "check settings and dependencies without calling the model")
    check.add_argument(
        "--connect", action="store_true", help="also send one small request to the provider"
    )
    check.add_argument(
        "--all", action="store_true", help="with --connect: test every key, also of the fallback"
    )
    command("summary", _summary, "compare the finished runs")
    usage = command("usage", _usage, "show the use of each quota and the health of each key")
    usage.add_argument("--requests", type=int, default=10, help="how many requests to list")
    usage.add_argument("--json", action="store_true", help="print everything as JSON")
    show = command("show", _show, "print an alert and the initial health, without an agent")
    show.add_argument("scenario", choices=[*SCENARIOS, AMBIGUOUS.id, RANDOM])
    run = command("run", _run, "let the agent resolve a scenario (needs a model API key)")
    run.add_argument("scenario", choices=[*SCENARIOS, AMBIGUOUS.id, RANDOM, ALL])
    run.add_argument(
        "--approve", action="store_true", help="ask before each change; needs a terminal"
    )
    ask = command("ask", _ask, "let the agent work on a request in your own words")
    ask.add_argument("request", help='for example: "Which services use the primary database?"')
    ask.add_argument(
        "--scenario",
        choices=[*SCENARIOS, AMBIGUOUS.id, RANDOM],
        help="the broken platform to ask about; without it, a healthy one",
    )
    ask.add_argument(
        "--approve",
        action="store_true",
        help="let the agent change something, and ask before each change; needs a terminal",
    )
    for added in (show, run, ask):
        added.add_argument("--seed", type=int, default=0, help="seed for the random scenario")
    for added in (check, run, ask, usage):
        added.add_argument("--light", action="store_true", help="use the small models, for testing")
    return parser


def _scenarios(_) -> int:
    for scenario in (*SCENARIOS.values(), AMBIGUOUS):
        print(f"{scenario.id:26}{scenario.summary}")
    print(f"{RANDOM:26}one to three faults combined from --seed")
    return 0


def _tools(_) -> int:
    from .tools import TOOL_CLASSES

    for tool in TOOL_CLASSES:
        print(tool.name)
    return 0


def _show(args) -> int:
    incident = start_incident(args.scenario, args.seed)
    alert = incident.scenario.alert
    print(f"{alert.severity} {alert.title}\n{alert.symptoms}\n")
    for report in incident.platform.health_of_all().values():
        print(f"{report.service:22}{report.status.value}")
        for failure in report.failures:
            print(f"    {failure}")
    return 0


def _run(args) -> int:
    from .responder import build_llm

    settings = load_settings(args.light)
    build_llm(settings)  # fail now, before anything is created
    settings.runs_dir.mkdir(parents=True, exist_ok=True)
    if args.scenario != ALL:
        incident = start_incident(args.scenario, args.seed)
        return 0 if _run_one(incident, settings, args.approve).success else 1
    print(f"{len(SCENARIOS)} incidents, each limited to ${settings.max_budget_usd:.2f}")
    results = []
    for scenario in SCENARIOS:
        results.append(_run_one(start_incident(scenario), settings, args.approve))
        if results[-1].stopped_because in ("error", "cancelled"):
            print("Stopping here: the remaining incidents would probably end the same way.")
            break
    solved = sum(r.success for r in results)
    print(f"\n{solved} of {len(SCENARIOS)} incidents resolved and verified")
    return 0 if solved == len(SCENARIOS) else 1


def _run_one(incident: Incident, settings: Settings, ask: bool = False):
    from .runner import run_incident

    name, effort = settings.model, settings.effort
    print(f"Running {incident.scenario.id} with {name} (effort {effort})", flush=True)
    result = run_incident(
        incident,
        settings,
        on_step=lambda line: print(line, flush=True),
        approve=_ask_operator if ask else None,
    )
    print("\n" + "-" * 72)
    print(
        json.dumps(
            {k: v for k, v in result.as_dict().items() if k not in ("report", "plan")}, indent=2
        )
    )
    print(f"Report: {result.run_dir / 'report.html'}")
    return result


def _ask(args) -> int:
    from .responder import build_llm
    from .runner import answer_request

    if not args.request.strip():
        raise ConfigError("the request is empty")
    settings = load_settings(args.light)
    build_llm(settings)  # fail now, before anything is created
    if args.scenario:
        platform = start_incident(args.scenario, args.seed).platform
    else:
        platform = build_platform()
    result = answer_request(
        args.request,
        platform,
        settings,
        on_step=lambda line: print(line, flush=True),
        approve=_ask_operator if args.approve else None,
    )
    print("\n" + "-" * 72)
    if result.answer is None:
        print(f"No answer: {'; '.join([result.stopped_because, *result.errors])}")
    if result.open_steps:
        print(f"Not finished, by the agent's own plan: {', '.join(result.open_steps)}")
    print(f"Changes made: {', '.join(result.changes) or 'none'}")
    print(
        f"{result.turns} turns, {result.operations} tool calls, "
        f"{result.tokens['prompt_tokens']:,} tokens in, "
        f"{result.tokens['completion_tokens']:,} out, ${result.cost_usd:.4f}"
    )
    print(f"Record: {result.run_dir / 'answer.json'}")
    return 0 if result.complete else 1


def _ask_operator(tool: str, arguments: dict) -> str | None:
    """None if the operator types y. Otherwise the reason to refuse, which may be empty."""
    # repr, because control characters in the agent's text could hide what it asks for.
    lines = [f"    {name}: {value!r}" for name, value in arguments.items()]
    print(f"\nApproval needed: {tool}", *lines, sep="\n", flush=True)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Refused: nobody can answer, this is not a terminal", flush=True)
        return ""
    try:
        if input("Approve this change? [y/N] ").strip().lower() == "y":
            return None
        return input("Reason for the agent (optional): ").strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def _check(args) -> int:
    from .providers import correct_prices
    from .responder import build_llm
    from .runner import _refuse_plugins

    if args.all and not args.connect:
        raise ConfigError("--all tests connections, so it needs --connect")
    settings = load_settings(args.light)
    correct_prices()
    rows = {
        "provider": settings.provider,
        "model": settings.model,
        "effort": settings.effort,
        "API key": f"found ({', '.join(settings.keys)})" if settings.api_key else "MISSING",
        "price per 1M tokens": _price(settings.model),
        **_fallback_rows(settings),
        "spending limit": f"${settings.max_budget_usd:g} per incident",
        "turn limit": settings.max_iterations,
        "time limit": f"{settings.timeout_seconds:g} s, {settings.tool_timeout_seconds:g} s a tool",
        "runs folder": settings.runs_dir,
    }
    for name, value in rows.items():
        print(f"{name:22}{value}")
    if settings.base_url:
        print(f"{'base URL':22}{settings.base_url}")
    proxies = sorted(n for n in os.environ if n.upper() in PROXY_VARIABLES)
    if proxies:
        print(f"{'proxy':22}requests go through it: {', '.join(proxies)}")
    if note := PROVIDERS[settings.provider].note:
        print(note)
    _refuse_plugins(settings.runs_dir)
    build_llm(settings)
    if not args.connect:
        print("Ready. The keys themselves are untested; --connect sends one small request.")
        return 0
    if not args.all:
        first = settings.routes()[0]
        return 0 if _connect(settings, first, next(iter(first.keys))) else 1
    results = []
    for route in settings.routes():
        for name in route.keys:
            print(f"\n{route.model} with {name}", flush=True)
            results.append(_connect(settings, route, name))
    if settings.fallback and not settings.fallback.keys:
        print(f"\n{settings.fallback.model}: not tested, no API key", file=sys.stderr)
        results.append(False)
    print(f"\n{sum(results)} of {len(results)} connections work")
    return 0 if all(results) else 1


def _price(model: str) -> str:
    from .llm import highest_price

    prices = [highest_price(model, direction) * 1e6 for direction in ("input", "output")]
    return f"${prices[0]:g} in, ${prices[1]:g} out (highest tier)"


def _fallback_rows(settings: Settings) -> dict[str, str]:
    fallback = settings.fallback
    if not fallback:
        return {"fallback": "none"} if settings.provider in FALLBACKS else {}
    keys = f"found ({', '.join(fallback.keys)})" if fallback.keys else "MISSING, so no fallback"
    return {
        "fallback": fallback.model,
        "fallback API key": keys,
        "fallback price": _price(fallback.model),
    }


def _connect(settings: Settings, route: Route, name: str) -> bool:
    """Send one small request with one key. No retry, no other key, no fallback."""
    from openhands.sdk.llm import Message, TextContent

    from .llm import BudgetExhausted
    from .providers import classify
    from .responder import build_llm
    from .router import NoProviderAvailable

    key = route.keys[name]
    only = {**route.model_dump(), "keys": {name: key}, "api_key": key, "fallback": None}
    llm = build_llm(settings.model_copy(update=only))
    request = Message(role="user", content=[TextContent(text="Reply with: ok")])
    try:
        asyncio.run(llm.ask_once([request]))
    except NoProviderAvailable as error:
        print(f"Nothing was sent, to stay within the quota: {error}", file=sys.stderr)
        return False
    except BudgetExhausted as error:
        print(f"Nothing was sent: {error}. Raise POCKETOS_MAX_BUDGET_USD.", file=sys.stderr)
        return False
    except Exception as error:
        # Not the error text: a provider could quote the key in it.
        reason = classify(error).value
        print(f"Connection failed: {type(error).__name__} ({reason})", file=sys.stderr)
        return False
    print(f"Connected. Estimated cost ${llm.metrics.accumulated_cost:.6f}")
    return True


def _usage(args) -> int:
    from .usage import usage_report, usage_text

    report = usage_report(load_settings(args.light), max(0, args.requests))
    print(json.dumps(report, indent=2) if args.json else usage_text(report))
    return 0


def _summary(_) -> int:
    paths = sorted(load_settings().runs_dir.glob("*/result.json"))
    runs = [run for path in paths if (run := _load(path))]
    for unfinished in sorted(load_settings().runs_dir.glob("*/events.jsonl")):
        if not any((unfinished.parent / name).exists() for name in ("result.json", "answer.json")):
            print(f"No result, so running or interrupted: {unfinished.parent}", file=sys.stderr)
    if not runs:
        print("No finished runs yet.")
        return 0
    names = [_model_shown(run) for run in runs]
    width = max(map(len, names)) + 2
    line = f"{{:24}}{{:26}}{{:{width}}}{{:9}}{{:>6}}{{:>10}}{{:>8}}  {{}}"
    print(line.format("run", "scenario", "model", "success", "ops", "cost", "time", "stopped"))
    for run, name in zip(runs, names, strict=True):
        print(
            line.format(
                run["run_id"],
                run["scenario"],
                name,
                "yes" if run["success"] else "no",
                run["operations"],
                f"${run['cost_usd']:.4f}",
                f"{run['duration_seconds']:.0f}s" if "duration_seconds" in run else "-",
                run.get("stopped_because", "-"),
            )
        )
    print("\nA model in parentheses was not a live provider API, or was not recorded.")
    return 0


def _model_shown(run: dict) -> str:
    model = run.get("model") or {"name": "not recorded", "source": ""}
    return model["name"] if "live" in model["source"] else f"({model['name']})"


def _load(path: Path) -> dict | None:
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
        if {"run_id", "scenario", "success", "operations", "cost_usd"} <= run.keys():
            return run
    except (ValueError, AttributeError):
        pass
    print(f"Skipped, not a complete result: {path}", file=sys.stderr)
    return None


if __name__ == "__main__":
    sys.exit(main())
