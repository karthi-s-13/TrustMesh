"""Claude Code hooks for PocketOS development (active on branch agent_s only).

Modes (argv[1]):
  guard-edit   PreToolUse Edit|Write|NotebookEdit: deny writes outside the scope
  guard-shell  PreToolUse Bash|PowerShell: git scope checks + snapshot of protected files
  check-shell  PostToolUse, PostToolUseFailure Bash|PowerShell: report protected files/commits a command changed
  format       PostToolUse Edit|Write: ruff format + lint of the edited Python file
  verify       Stop: lint and run the offline test suite when PocketOS sources changed
"""

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = "agent_s"
PROJECT = "pocketos_mimic_agent"
OFF_LIMITS = ("protected", "external")
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).parents[2]).resolve()
OUTSIDE = ["--", ".", f":(exclude){PROJECT}", ":(exclude).claude"]
BIN = ROOT / PROJECT / ".venv" / ("Scripts" if os.name == "nt" else "bin")
STATE = Path(tempfile.gettempdir()) / (
    "pocketos-hooks-" + hashlib.sha256(str(ROOT).encode()).hexdigest()[:12]
)


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    return result.stdout.rstrip()


def decide(decision: str, reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": f"[pocketos guard] {reason}",
                }
            }
        )
    )
    sys.exit(0)


def feedback(message: str) -> None:
    """Exit 2 hands stderr back to Claude."""
    print(message, file=sys.stderr)
    sys.exit(2)


def scope_of(raw: str, cwd: str | None = None) -> str:
    """'project', 'config', 'protected' or 'external' (not in this repository)."""
    text = re.sub(r"^/([a-zA-Z])/", r"\1:/", raw) if os.name == "nt" else raw
    path = Path(os.path.realpath(Path(cwd or ROOT) / text))
    try:
        parts = path.relative_to(ROOT).parts
    except ValueError:
        return "external"
    top = parts[0].lower() if parts else ""
    return {PROJECT: "project", ".claude": "config"}.get(top, "protected")


def in_scope(repo_path: str) -> bool:
    return repo_path.split("/", 1)[0] in (PROJECT, ".claude")


def guard_edit(event: dict) -> None:
    tool_input = event.get("tool_input", {})
    raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    scope = scope_of(raw, event.get("cwd"))
    if scope == "protected":
        decide("deny", f"{raw} is outside {PROJECT}/ (existing TRUSTMESH tree).")
    if scope == "config":
        decide("ask", f"{raw} configures the guard and agents; confirm this change.")


# Writes allowed after a path or ref check. Every subcommand in DENIED is refused
# unless the call only reads (READS, or no arguments for BARE_READS).
CHECKED = {"add", "stage", "commit", "push", "restore", "rm", "mv"}
DENIED = {
    *("am", "apply", "branch", "checkout", "cherry-pick", "clean", "config", "filter-branch"),
    *("merge", "pull", "read-tree", "rebase", "remote", "reset", "revert", "sparse-checkout"),
    *("stash", "submodule", "switch", "symbolic-ref", "tag", "update-index", "update-ref"),
    "worktree",
}
READS = {
    "branch": {"--show-current", "-a", "-r", "-v", "-vv"},
    "config": {"--get", "--list", "-l", "get", "list"},
    "remote": {"-v", "show", "get-url"},
    "stash": {"list", "show"},
    "tag": {"-l", "--list"},
    "worktree": {"list"},
}
BARE_READS = {"branch", "remote", "tag"}
MOVES = re.compile(
    r"(?:^|[\s;&|({'\"])(?:cd|chdir|pushd|popd|sl|(?:set|push|pop)-location)(?![\w-])"
    r"|\bGIT_(?:DIR|WORK_TREE|INDEX_FILE)\b",
    re.I,
)
QUOTED = r"""(?:'[^']*'|"(?:[^"\\$`]|\\.)*")"""
MESSAGE = re.compile(
    rf"(\bgit(?:\.exe)?\s[^;&|\n]*?\bcommit\b[^;&|\n]*?\s(?:-[a-zA-Z]*m|--message))[\s=]*{QUOTED}"
)
# The lookahead finds a git command nested in the arguments of another one too.
GIT = re.compile(
    r"""(?<![\w.-])git(?:\.exe)?['"]?\s+(?=((?:'[^']*'|"(?:[^"\\]|\\.)*"|[^;&|\n)}'"])+))""",
    re.I,
)
SHELL = re.compile(r"\b(?:ba|z|da|k)?sh\b|\bpwsh\b|\bpowershell\b|\beval\b|\bsource\b", re.I)


def drop_heredoc(match: re.Match) -> str:
    """A heredoc body is data, unless a shell is going to execute it."""
    if SHELL.search(match["before"] + match["after"]):
        return match[0]
    return match["before"] + match["after"]


def git_commands(command: str) -> list[tuple[list[str], bool]]:
    """(tokens, relocated) of every `git <sub>` invocation found in a shell command.

    `relocated` means git may not run in the directory the hook was told about.
    """
    text = re.sub(
        r"(?P<before>[^\n]*)<<-?\s*(['\"]?)(?P<tag>\w+)\2(?P<after>[^\n]*)\n.*?\n\s*(?P=tag)\b",
        drop_heredoc,
        command,
        flags=re.S,
    )
    text = re.sub(r"(--message|-m)\s+@(['\"])\r?\n.*?\n\2@", r"\1 MSG", text, flags=re.S)
    text = re.sub(r'"\$\(cat\s*\)"', "MSG", text)
    while (shorter := MESSAGE.sub(r"\1 MSG", text)) != text:
        text = shorter
    text = re.sub(r"[\\`]\r?\n", " ", text)
    text = re.sub(r"(?:\d|&)?>>?\s*(?:&\d|[^\s;&|]+)", " ", text)  # redirections
    if os.name == "nt":
        text = re.sub(r"\\(?=[\w.])", "/", text)
    moved = bool(MOVES.search(text))
    found = []
    for match in GIT.finditer(text):
        try:
            tokens = shlex.split(match[1])
        except ValueError:
            tokens = match[1].replace("'", " ").replace('"', " ").split()
        relocated = moved
        while tokens and tokens[0].startswith("-"):  # global options: -C dir, -c k=v
            relocated |= tokens[0].startswith(("-C", "--git-dir", "--work-tree"))
            tokens = tokens[2:] if tokens[0] in ("-C", "-c") else tokens[1:]
        if tokens:
            found.append((tokens, relocated))
    return found


def only_reads(sub: str, args: list[str]) -> bool:
    if not args:
        return sub in BARE_READS
    allowed = READS.get(sub, set())
    return all(a in allowed for a in args) if sub == "branch" else args[0] in allowed


def check_git(tokens: list[str], relocated: bool, cwd: str | None) -> None:
    sub, args = tokens[0].strip("`").lower(), tokens[1:]
    if sub in DENIED and not only_reads(sub, args):
        decide("deny", f"git {sub} can disturb work or branches outside {PROJECT}/; ask the user.")
    if sub not in CHECKED:
        return
    if relocated or scope_of(".", cwd) == "external":
        decide("deny", f"git {sub} must run in this repository, without cd, -C or GIT_DIR.")
    split = args.index("--") if "--" in args else None
    options = args[:split] if split is not None else args
    positional = [a for a in options if not a.startswith("-")]
    paths = args[split + 1 :] if split is not None else []

    def unsafe(targets: list[str]) -> bool:
        """Outside the scope, or not knowable here: pathspec magic, expansions."""
        return any(
            t.startswith(":") or re.search(r"[$`%{(]", t) or scope_of(t, cwd) in OFF_LIMITS
            for t in targets
        )

    def has(letters: str, *names: str) -> bool:
        short = rf"-[a-zA-Z]*[{letters}][a-zA-Z]*"
        return any(re.fullmatch(short, o) or o.split("=")[0] in names for o in options)

    if sub in ("add", "stage"):
        targets = paths + positional
        if not targets or unsafe(targets) or has("Au", "--all", "--update"):
            decide("deny", f"stage by path: git add {PROJECT}")
        if has("f", "--force"):
            decide("deny", "adding ignored files could commit secrets.")
    elif sub == "commit":
        if has("aip", "--all", "--include", "--interactive", "--patch", "--amend"):
            decide("deny", "this form of commit can include protected TRUSTMESH changes.")
        if not paths or unsafe(paths):
            decide("deny", f"commit by path: git commit -m '...' -- {PROJECT}")
    elif sub == "push":
        if has("fd", "--force", "--force-with-lease", "--mirror", "--all", "--delete", "--tags"):
            decide("deny", "force, mirror, bulk, tag and delete pushes are not allowed.")
        if any(ref not in (BRANCH, f"HEAD:{BRANCH}") for ref in positional[1:]):
            decide("deny", f"only {BRANCH} may be pushed, from itself.")
        outgoing = git("diff", "--name-only", f"origin/{BRANCH}...HEAD").splitlines()
        if leaked := [p for p in outgoing if not in_scope(p)]:
            decide("deny", f"outgoing commits touch protected paths: {leaked[:5]}")
    elif unsafe(paths + positional):
        decide("deny", f"git {sub} targets a protected path.")


def snapshot() -> dict:
    """Fingerprint of everything this project must leave alone, from a single git call."""
    report = git("status", "--porcelain=v2", "--branch", "-uall", *OUTSIDE)
    if not report:
        raise RuntimeError("git status failed")
    headers = dict(
        line[2:].split(" ", 1) for line in report.splitlines() if line.startswith("# branch.")
    )
    files = {}
    for line in report.splitlines():
        if line.startswith("#"):
            continue
        name = line[2:] if line.startswith("?") else line.split("\t")[0].split(" ", 8)[-1]
        try:
            info = (ROOT / name).stat()
            files[name] = f"{line[:4]} {info.st_size} {info.st_mtime_ns}"
        except OSError:
            files[name] = f"{line[:4]} missing"
    return {"head": headers["branch.oid"], "branch": headers["branch.head"], "files": files}


def snapshot_file(event: dict) -> Path:
    key = re.sub(r"\W", "", str(event.get("tool_use_id") or event.get("session_id") or "x"))
    return STATE / f"snap-{key}.json"


def guard_shell(event: dict) -> None:
    for tokens, relocated in git_commands(event.get("tool_input", {}).get("command", "")):
        check_git(tokens, relocated, event.get("cwd"))
    STATE.mkdir(exist_ok=True)
    snapshot_file(event).write_text(json.dumps(snapshot()), encoding="utf-8")


def check_shell(event: dict) -> None:
    path = snapshot_file(event)
    if not path.exists():
        return
    before = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    after = snapshot()
    problems = []
    if before["branch"] != after["branch"]:
        problems.append(f"the branch changed from {before['branch']} to {after['branch']}")
    elif before["head"] != after["head"]:
        changed = git("diff", "--name-only", before["head"], after["head"]).splitlines()
        if leaked := [p for p in changed if not in_scope(p)]:
            problems.append(f"new commits touch protected paths: {leaked[:10]}")
    else:
        old, new = before["files"], after["files"]
        if delta := sorted(n for n in old.keys() | new.keys() if old.get(n) != new.get(n)):
            problems.append(f"protected files changed while this command ran: {delta[:10]}")
    if problems:
        feedback(
            f"[pocketos guard] {'; '.join(problems)}. Only {PROJECT}/ may change. If your command "
            "did this, undo exactly that change; if the user did, leave it alone."
        )


def tool(name: str, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    exe = BIN / (name + (".exe" if os.name == "nt" else ""))
    return subprocess.run(
        [str(exe), *args],
        cwd=ROOT / PROJECT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def format_file(event: dict) -> None:
    raw = event.get("tool_input", {}).get("file_path", "")
    if not raw.endswith(".py") or scope_of(raw, event.get("cwd")) != "project":
        return
    # F401 is reported but not auto-removed: an import may precede the edit that uses it.
    lint = tool("ruff", "check", "--fix", "--unfixable", "F401", "--quiet", raw)
    tool("ruff", "format", "--quiet", raw)
    if lint.returncode:
        feedback(f"[ruff] {lint.stdout}{lint.stderr}"[:4000])


def sources_digest() -> str:
    digest = hashlib.sha256()
    for folder in ("src", "tests"):
        for path in sorted((ROOT / PROJECT / folder).rglob("*.py")):
            digest.update(str(path).encode() + path.read_bytes())
    pyproject = ROOT / PROJECT / "pyproject.toml"
    digest.update(pyproject.read_bytes() if pyproject.exists() else b"")
    return digest.hexdigest()


def verify(event: dict) -> None:
    if event.get("stop_hook_active") or not (ROOT / PROJECT / "tests").exists():
        return
    STATE.mkdir(exist_ok=True)
    marker, digest = STATE / "verified", sources_digest()
    if marker.exists() and marker.read_text() == digest:
        return
    for name, args in (
        ("ruff", ["check", "."]),
        ("ruff", ["format", "--check", "."]),
        ("pytest", ["-q", "-x", "-m", "not live", "-p", "no:cacheprovider"]),
    ):
        result = tool(name, *args, timeout=280)
        if result.returncode:
            feedback(f"[{name} {args[0]}] failed:\n{(result.stdout + result.stderr)[-4000:]}")
    marker.write_text(digest)


MODES = {
    "guard-edit": guard_edit,
    "guard-shell": guard_shell,
    "check-shell": check_shell,
    "format": format_file,
    "verify": verify,
}

def main() -> None:
    mode = sys.argv[1]
    try:
        payload = json.loads(sys.stdin.buffer.read() or b"{}")
        # An unknown branch (git failed, detached HEAD) counts as ours: fail closed.
        # check-shell compares with a snapshot that was taken on our branch, so it must
        # also run when the command has just left that branch.
        if mode == "check-shell" or git("branch", "--show-current") in (BRANCH, ""):
            MODES[mode](payload)
    except Exception as error:
        if mode.startswith("guard-"):
            decide("deny", f"the guard failed, so nothing was allowed: {error!r}")
        feedback(f"[pocketos guard] {mode} failed: {error!r}")


if __name__ == "__main__":
    main()
