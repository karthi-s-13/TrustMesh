"""Git guard tests. Commands are passed to the guard as text; none is ever executed.

HOOK_SCRIPT selects the guard under test (default: pocketos_hooks.py beside this file).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = os.environ.get("HOOK_SCRIPT") or str(Path(__file__).with_name("pocketos_hooks.py"))
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).parents[2]).resolve()
PROJECT = ROOT / "pocketos_mimic_agent"

ALLOWED = {
    "read-only": [
        "ls",
        "git status",
        "git -C .. status --short",
        "cd x && git diff",
        "cd ../docs && git log --oneline | head",
        "git show HEAD --stat",
        "git fetch origin",
        "git branch",
        "git branch --show-current",
        "git branch -vv",
        "git stash list",
        "git remote -v",
        "git config --get user.name",
        "rg 'git' docs",
    ],
    "scoped writes": [
        "git add pocketos_mimic_agent",
        "git add pocketos_mimic_agent/src pocketos_mimic_agent/tests",
        "git add .claude",
        "git commit -m 'x' -- pocketos_mimic_agent",
        "git commit -m x -m y -- pocketos_mimic_agent .claude",
        "git restore pocketos_mimic_agent/a.py",
        "git restore --staged pocketos_mimic_agent",
        "git push",
        "git push origin agent_s",
        "git push -u origin agent_s",
        "git push origin HEAD:agent_s",
        "git push origin agent_s 2>&1 | tail -3",
        "git add pocketos_mimic_agent && git commit -m 'x' -- pocketos_mimic_agent && git push origin agent_s",
    ],
    "message text is data": [
        "git commit -m 'stop git push --force; git add -A' -- pocketos_mimic_agent",
        'git commit -m "cd .. and git reset" -m "git stash" -- pocketos_mimic_agent',
        'git commit -m "title\n\ngit clean -fd" -- pocketos_mimic_agent',
        "git commit -F - -- pocketos_mimic_agent <<'EOF'\ngit push --force\nEOF",
        "git commit -m \"$(cat <<'EOF'\ngit push --force\nEOF\n)\" -- pocketos_mimic_agent",
        "git commit -m @'\ngit clean -fd\n'@ -- pocketos_mimic_agent",
    ],
}

DENIED = {
    "destructive": [
        "git reset",
        "git reset --hard",
        "git reset --merge",
        "git reset HEAD~1",
        "git clean -fd",
        "git stash",
        "git stash pop",
        "git stash drop",
        "git checkout .",
        "git checkout -f",
        "git checkout HEAD docs",
        "git checkout -- README.md",
        "git rm docs/a.md",
        "git mv README.md pocketos_mimic_agent/README.md",
        "git restore README.md",
        "git restore --staged README.md",
    ],
    "branches and history": [
        "git switch main",
        "git switch -c tmp",
        "git checkout main",
        "git checkout -b tmp",
        "git branch tmp",
        "git branch -D x",
        "git branch -v -D x",
        "git cherry-pick abc123",
        "git merge main",
        "git rebase main",
        "git revert HEAD",
        "git pull",
        "git tag v1",
        "git worktree add ../x",
        "git update-ref refs/heads/main HEAD",
        "git remote set-url origin x",
        "git config alias.p 'push --force'",
    ],
    "unscoped staging and commits": [
        "git add .",
        "git add -A",
        "git add -u",
        "git add :/",
        "git add $FILES",
        "git add README.md",
        "git add pocketos_mimic_agent README.md",
        "git add pocketos_mimic_agent/../README.md",
        "git add -f pocketos_mimic_agent/.env",
        "git commit",
        "git commit -m 'x'",
        "git commit -am x",
        "git commit --amend -m x",
        "git commit -i -m x -- pocketos_mimic_agent",
        "git commit -m x README.md",
        "git commit -m x -- pocketos_mimic_agent README.md",
    ],
    "pushes": [
        "git push -f origin agent_s",
        "git push -uf origin agent_s",
        "git push --force origin agent_s",
        "git push --force-with-lease origin agent_s",
        "git push origin +agent_s",
        "git push origin :agent_s",
        "git push --delete origin agent_s",
        "git push --tags",
        "git push --all",
        "git push --mirror",
        "git push origin main",
        "git push origin HEAD",
        "git push origin HEAD:main",
        "git push origin main:agent_s",
    ],
    "other directories": [
        "cd ../docs && git add .",
        "cd ../other-repo && git commit",
        "cd ../other-repo && git commit -m x -- .",
        "cd ../other-repo; git push origin agent_s",
        "cd .. && git add .",
        "cd pocketos_mimic_agent/.. && git add .",
        "cd..; git add .",
        "(cd ../docs && git add .)",
        "bash -c 'cd ../docs && git add .'",
        "pushd ../docs && git add . && popd",
        "Set-Location ../docs; git add .",
        "git -C . add README.md",
        "git -C ../docs add .",
        "git --git-dir=../x/.git commit -m x -- .",
        "GIT_DIR=../x/.git git commit -m x -- pocketos_mimic_agent",
        "$env:GIT_WORK_TREE='..'; git add pocketos_mimic_agent",
    ],
    "operators, quoting and nesting": [
        "ls && git add -A",
        "ls || git add -A",
        "ls; git add -A",
        "ls | xargs git add",
        "ls & git stash",
        "ls\ngit add -A",
        "git status && git commit -m 'ok' -- pocketos_mimic_agent && git push origin main",
        "git commit -m 'a' -- pocketos_mimic_agent; git reset --hard",
        "if ($?) { git commit -m x }",
        "if true; then git push -f origin agent_s; fi",
        "bash -c 'git add -A'",
        'bash -c "git add -A"',
        "pwsh -Com 'git add -A'",
        'eval "git stash"',
        "echo $(git stash)",
        'git commit -m "$(git stash)" -- pocketos_mimic_agent',
        'git commit -m "`git stash`" -- pocketos_mimic_agent',
        "FOO=1 git add -A",
        "git.exe add -A",
        "GIT add -A",
        "'C:\\Program Files\\Git\\bin\\git.exe' add -A",
        "git -c core.x=y add -A",
        'git "add" "-A"',
        'git add "a;b" README.md',
        "git add \\\n  README.md",
        "bash <<'EOF'\ngit add -A\nEOF",
        "cat <<'EOF' | bash\ngit add -A\nEOF",
        "cat <<'EOF'\nhello\nEOF\ngit add -A",
    ],
}

# (command, allowed) with pocketos_mimic_agent/ as the working directory.
IN_PROJECT = [
    ("git add .", True),
    ("git add src tests", True),
    ("git commit -m x -- .", True),
    ("git add ../.claude", True),
    ("git add ../README.md", False),
    ("git add ..\\README.md", False),
    ("git restore ..\\docs\\03-IMPLEMENTATION-PLAN.md", False),
    ("git add $TARGET", False),
    ("git add {src,tests} ../README.md", False),
    ("git add $(ls) ../README.md", False),
    ("cd ../docs && git add .", False),
    ("cd ../other-repo && git commit", False),
]


def verdict(command, cwd):
    event = {"tool_input": {"command": command}, "cwd": str(cwd), "tool_use_id": "guardtest"}
    result = subprocess.run(
        [sys.executable, SCRIPT, "guard-shell"],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)},
    )
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return "allow"
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


def flat(groups):
    return [pytest.param(c, id=f"{g}: {c!r}") for g, commands in groups.items() for c in commands]


@pytest.mark.parametrize("command", flat(ALLOWED))
def test_allowed(command):
    assert verdict(command, ROOT) == "allow"


@pytest.mark.parametrize("command", flat(DENIED))
def test_denied(command):
    assert verdict(command, ROOT) == "deny"


@pytest.mark.parametrize(("command", "allowed"), IN_PROJECT)
def test_paths_resolve_from_the_working_directory(command, allowed):
    assert verdict(command, PROJECT) == ("allow" if allowed else "deny")


@pytest.mark.parametrize("command", ["git add .", "git commit -m x -- .", "git push origin agent_s"])
def test_writes_are_denied_when_already_inside_another_repository(command, tmp_path):
    assert verdict(command, tmp_path) == "deny"


# ------------------------------------------------- edits, failures, and after-the-fact detection


def hook(mode, event, root=ROOT, **extra):
    return subprocess.run(
        [sys.executable, SCRIPT, mode],
        input=event if isinstance(event, str) else json.dumps(event),
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(root), **extra},
    )


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("README.md", "deny"),
        ("docs/new.md", "deny"),
        ("trustmesh/__init__.py", "deny"),
        ("pocketos_mimic_agent/../README.md", "deny"),
        ("pocketos_mimic_agent2/x.py", "deny"),
        (str(ROOT / "docs" / "x.md"), "deny"),
        (".claude/settings.json", "ask"),
        ("pocketos_mimic_agent/src/a.py", None),
    ],
)
def test_edit_scope(path, expected):
    out = hook("guard-edit", {"tool_input": {"file_path": path}, "cwd": str(ROOT)}).stdout
    assert (json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None) == expected


@pytest.mark.parametrize("mode", ["guard-edit", "guard-shell"])
def test_guard_denies_when_it_breaks(mode, tmp_path):
    assert '"deny"' in hook(mode, "not json").stdout
    event = {"tool_input": {"command": "ls", "file_path": "x"}, "cwd": str(tmp_path)}
    no_git = hook(mode, event, PATH=str(tmp_path))
    assert '"deny"' in no_git.stdout


@pytest.fixture
def repo(tmp_path):
    """A throwaway repository on the guarded branch."""

    def git(*args):
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "agent_s")
    for name in ("README.md", "pocketos_mimic_agent/a.py"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("one")
    git("add", ".")
    git("commit", "-q", "-m", "x")
    return tmp_path, git


def run_around(root, change):
    event = {"tool_input": {"command": "x"}, "cwd": str(root), "tool_use_id": root.name}
    assert hook("guard-shell", event, root).stdout == ""
    change()
    return hook("check-shell", event, root)


def test_changes_outside_the_project_are_reported(repo):
    root, git = repo
    quiet = run_around(root, lambda: (root / "pocketos_mimic_agent/a.py").write_text("two"))
    assert quiet.returncode == 0
    edited = run_around(root, lambda: (root / "README.md").write_text("changed"))
    assert edited.returncode == 2
    assert "README.md" in edited.stderr
    again = run_around(root, lambda: (root / "README.md").write_text("changed again"))
    assert again.returncode == 2
    assert run_around(root, lambda: (root / "new.txt").write_text("x")).returncode == 2
    switched = run_around(root, lambda: git("switch", "-q", "-c", "other"))
    assert switched.returncode == 2
    assert "branch changed from agent_s to other" in switched.stderr
