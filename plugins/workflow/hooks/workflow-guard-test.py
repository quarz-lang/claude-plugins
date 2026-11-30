#!/usr/bin/env python3
"""Pipe-test workflow-guard.py: (command, expected, [files]).
Exits 1 when a case does not come out as expected."""
import json, os, subprocess, sys, tempfile
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workflow-guard.py")
URL = "https://claude.ai/code/session_01ABCdef"
CASES = [
    # 1. Staging everything.
    ('git add -A', "deny"),
    ('git add --all', "deny"),
    ('git add .', "deny"),
    ('git add -vA', "deny"),
    ('git -C /repo add -A', "deny"),
    ('cd repo && git add . && git commit -m x', "deny"),
    ('git add "."', "deny"),
    ('git add ./', "deny"),
    ('git add *', "deny"),
    ('git add :/', "deny"),
    ("bash -c 'git add -A && git commit -m x'", "deny"),
    ('git add "*.rs"', "pass"),
    ('git add src/*.rs', "pass"),
    ('git commit -am "fix"', "deny"),
    ('git commit -a -m "fix"', "deny"),
    ('git commit --all -m "fix"', "deny"),
    ('git add src/a.rs docs/b.md', "pass"),
    ('git add ./src/a.rs', "pass"),
    ('git add -p src/a.rs', "pass"),
    ('git add -u src', "pass"),
    ('git commit -m "never use git add -A"', "pass"),
    ('git commit --amend -m "x"', "pass"),
    ('echo "git add -A"', "pass"),
    ('# git add -A\ngit add a.rs', "pass"),
    ('git log --all', "pass"),
    ('git branch -a', "pass"),
    ('git stash -a', "pass"),
    ("git commit -F- <<'EOF'\nUse git add . sparingly\nEOF", "pass"),
    # 2. A session line in what is published.
    (f'git commit -m "x\n\nClaude-Session: {URL}"', "deny"),
    (f"git commit -F- <<'EOF'\nsubject\n\nClaude-Session: {URL}\nEOF", "deny"),
    (f'gh pr create --draft --title t --body "text\n\n{URL}"', "deny"),
    (f"gh pr create --draft --title t --body-file - <<'EOF'\ntext\n{URL}\nEOF", "deny"),
    ('gh pr create --draft --title t --body-file BODY', "deny", {"BODY": f"text\n{URL}\n"}),
    ('git commit -F MSG', "deny", {"MSG": f"subject\n\nClaude-Session: {URL}\n"}),
    ('git commit --file=MSG', "deny", {"MSG": f"subject\n\nClaude-Session: {URL}\n"}),
    ('gh pr create --draft --title t --body-file BODY', "pass", {"BODY": "text\n"}),
    ('git commit -F MSG', "pass", {"MSG": "subject\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n"}),
    ('git commit -m "x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"', "pass"),
    (f'git commit -m "$(cat <<\'EOF\'\nsubject\n\nClaude-Session: {URL}\nEOF\n)"', "deny"),
    ('git commit -m "$(cat <<EOF\nRan `cargo test`\nEOF\n)"', "deny"),
    ('git commit -m "$(cat <<\'EOF\'\nRan `cargo test`\nEOF\n)"', "pass"),
    # (Looking for one is not publishing one; an existing one is left.)
    ("gh pr view 3 --json body -q .body | grep -c 'claude.ai/code/session_'", "pass"),
    ("git log --format=%B | grep -c 'Claude-Session:'", "pass"),
    (f'gh pr edit 3 --body "kept as it was\n{URL}"', "pass"),
    ('gh pr create --draft --title t --body-file MISSING', "pass"),
    # 3. Pull requests open as drafts.
    ('gh pr create --title t --body b', "deny"),
    ('gh pr create -R o/r --title t --body-file B', "deny"),
    ('gh pr create --fill', "deny"),
    ('cd wt && gh pr create --title "a --draft b" --body b', "deny"),
    ('gh pr create --draft --title t --body b', "pass"),
    ('gh pr create -d --title t --body b', "pass"),
    ('gh pr create --title t --body b --draft', "pass"),
    ('gh pr ready 3', "pass"),
    ('gh pr list', "pass"),
    ('echo "gh pr create --title t"', "pass"),
    ('gh issue create --title t --body b', "pass"),
    # 4. An unquoted heredoc whose body the shell would run.
    ('gh pr create --draft --title t --body-file - <<EOF\nRan `cargo test`.\nEOF', "deny"),
    ('gh issue comment 3 --body-file - <<EOF\nSee $(date).\nEOF', "deny"),
    ('git commit -F- <<EOF\nUse `x` here\nEOF', "deny"),
    ('cat > /tmp/body.md <<EOF\nRan `cargo test`.\nEOF\ngh pr create --draft --title t --body-file /tmp/body.md', "deny"),
    ("gh pr create --draft --title t --body-file - <<'EOF'\nRan `cargo test`.\nEOF", "pass"),
    ('gh pr create --draft --title t --body-file - <<"EOF"\nRan `cargo test`.\nEOF', "pass"),
    ('gh pr create --draft --title t --body-file - <<\\EOF\nRan `cargo test`.\nEOF', "pass"),
    ('gh issue comment 3 --body-file - <<EOF\nPlain text, a $VAR too.\nEOF', "pass"),
    ('cat <<EOF\nRan `date`.\nEOF', "pass"),
    ("python3 - <<'EOF'\nprint('`x`')\nEOF\ngh pr list", "pass"),
    # Not a command at all.
    ('ls', "pass"),
    ('', "pass"),
]


def run(cmd, files):
    with tempfile.TemporaryDirectory() as d:
        for name, text in (files or {}).items():
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True,
                           input=json.dumps({"tool_name": "Bash", "cwd": d,
                                             "tool_input": {"command": cmd}}))
    if p.returncode != 0 or p.stderr:
        return f"error: {p.stderr.strip()[:200]}"
    return "deny" if '"deny"' in p.stdout else "pass"


bad = 0
for case in CASES:
    cmd, want = case[0], case[1]
    got = run(cmd, case[2] if len(case) > 2 else None)
    if got != want:
        bad += 1
        print(f"FAIL want {want}, got {got}: {cmd!r}")
# Input that is not a Bash call, or not JSON, passes.
for raw in ['{"tool_name": "Read", "tool_input": {"file_path": "x"}}', 'not json', '{"tool_name": "Bash"}']:
    p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, input=raw)
    if p.returncode != 0 or p.stdout.strip() or p.stderr:
        bad += 1
        print(f"FAIL other input: {raw!r}: {p.stdout!r} {p.stderr!r}")
print(f"{len(CASES) + 3 - bad} passed, {bad} failed")
sys.exit(1 if bad else 0)
