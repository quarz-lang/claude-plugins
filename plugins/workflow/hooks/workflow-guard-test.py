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
    # --- Found by the review of the first version. ---
    # A file name that cannot be opened is not a crash.
    ("git commit -F 'a\x00b'", "pass"),
    ("git commit -F '\ud800'", "pass"),
    # `--draft` after a body given by a substitution, a redirection or
    # a process substitution.
    ('gh pr create --title t --body "$(cat <<\'EOF\'\nbody\nEOF\n)" --draft', "pass"),
    ('gh pr create --title "$(a) $(b)" --body b --draft', "pass"),
    ('gh pr create --title t --body b 2>&1 --draft', "pass"),
    ('gh pr create --title t --body-file <(echo hi) --draft', "pass"),
    ('gh pr create --title t --body "$(cat <<\'EOF\'\nbody\nEOF\n)"', "deny"),
    ('gh pr create --title t --body b > /tmp/out 2>&1', "deny"),
    # A substitution's words are not git add's pathspecs.
    ("git add $(find . -name '*.md')", "pass"),
    ('git add $(git ls-files -m -- .)', "pass"),
    ('git add `git ls-files -m .`', "pass"),
    ('git add $(git add -A)', "deny"),
    # Rule 2 reads the commit's or the pull request's own text.
    ("git commit -m x && git log -1 --format=%B | grep -c 'Claude-Session:'", "pass"),
    (f"gh pr edit 3 --body 'kept {URL}' && git commit -m x a.rs", "pass"),
    (f'git commit -m "x" -m "Claude-Session: {URL}"', "deny"),
    ('git commit -m "x\n\nClaude-Session: abc"', "deny"),
    ('git commit -m "x\n\nclaude-session: abc"', "deny"),
    (f'gh pr create --draft -t t -b "see {URL}"', "deny"),
    (f'gh pr create --draft -t "{URL}" -b b', "deny"),
    ('gh pr create --draft -t t -F BODY', "deny", {"BODY": f"text\n{URL}\n"}),
    ('gh pr create --draft -t t -FBODY', "deny", {"BODY": f"text\n{URL}\n"}),
    ('git commit -FMSG', "deny", {"MSG": f"s\n\nClaude-Session: {URL}\n"}),
    ('cd . && git commit -F MSG', "deny", {"MSG": f"s\n\nClaude-Session: {URL}\n"}),
    ('git -C . commit -F MSG', "deny", {"MSG": f"s\n\nClaude-Session: {URL}\n"}),
    ('git commit -F - < MSG', "pass", {"MSG": "plain\n"}),
    (f"git commit -F - <<'EOF'\ns\n\nClaude-Session: {URL}\nEOF", "deny"),
    ('git commit -t TEMPLATE -m x', "pass", {"TEMPLATE": f"{URL}\n"}),
    # An option's attached value is not a bundle of flags.
    ('git commit -mcleanup', "pass"),
    ('git commit -uall -m x', "pass"),
    ('git commit -Cabcdef', "pass"),
    ('git commit -m "-a"', "pass"),
    ('git commit -qam x', "deny"),
    ('git commit -S -s -v -q -e -m x', "pass"),
    ('gh pr create --draft=true -t t -b b', "pass"),
    ('gh pr create --draft=false -t t -b b', "deny"),
    ('gh pr create -t t -b b -Bdev', "deny"),
    ('gh pr create -t t -b "$(base64 -d f)"', "deny"),
    ('gh pr create -t "-d" -b b', "deny"),
    ('gh pr create -dt t -b b', "pass"),
    # The subcommand under another spelling or behind an option.
    ('gh pr new -t t -b b', "deny"),
    ('gh pr -R o/r create -t t -b b', "deny"),
    ('gh -R o/r pr create -t t -b b', "deny"),
    ('gh pr new -d -t t -b b', "pass"),
    ('git stage -A', "deny"),
    ('git add -u', "pass"),
    ('git add --update', "pass"),
    ('git add -u src/a.rs', "pass"),
    ('git add ..', "deny"),
    ('git add -- .', "deny"),
    ('git add -f .', "deny"),
    ('git -c core.x=y add -A', "deny"),
    ('/usr/bin/git add -A', "deny"),
    ('GIT_AUTHOR_NAME=x git add -A', "deny"),
    ('find . -name "*.rs" | xargs git add -A', "deny"),
    ('find . -name "*.rs" | xargs git add', "pass"),
    ('git add -A; ls', "deny"),
    ('ls; git add -A', "deny"),
    ('ls | git add -A', "deny"),
    ('(git add -A)', "deny"),
    ('mygit add -A', "pass"),
    ('ls .git/add -A', "pass"),
    ('git add .github/workflows/ci.yml', "pass"),
    ('git addx -A', "pass"),
    ('git log -A 3', "pass"),
    # Rule 4: whether a delimiter is quoted is read at the operator.
    ("gh pr comment 3 -F - <<'EOF' \\\n  --repo o/r\nRan `x`\nEOF", "pass"),
    ('echo "<<EOF"; gh pr comment 3 -F - <<\'EOF\'\nRan `x`\nEOF', "pass"),
    ("cat <<'EOF' > a; cat <<EOF | gh pr comment 3 -F -\nRan `x`\nEOF\nplain\nEOF", "pass"),
    ("cat <<EOF > a; cat <<'EOF' | gh pr comment 3 -F -\nRan `x`\nEOF\nplain\nEOF", "deny"),
    ('cat > f <<EOF\nRan `x`\nEOF\ncat ~/.config/gh/x', "pass"),
    ("bash -c 'gh pr comment 3 -F - <<EOF\nRan `x`\nEOF'", "deny"),
    ('gh issue comment 3 --body-file - <<EOF\nCosts $((1+1)) and \\$(5).\nEOF', "pass"),
    ('gh issue comment 3 --body-file - <<-EOF\n\tRan `x`\n\tEOF', "deny"),
    # --- Found by the review of the second version. ---
    # A command after a reserved word, a brace, a negation.
    ('if true; then git add -A; fi', "deny"),
    ('if x; then :; else git add .; fi', "deny"),
    ('for d in a b; do git -C $d add -A; done', "deny"),
    ('while true; do git commit -am x; done', "deny"),
    ('{ git add -A; }', "deny"),
    ('f() { git add .; }; f', "deny"),
    ('! git add -A', "deny"),
    ('if git add -A; then :; fi', "deny"),
    ('if ! gh pr create -t t -b b; then echo no; fi', "deny"),
    ('true && { gh pr create -t t -b b; }', "deny"),
    ('if true; then gh pr comment 3 -F - <<EOF\nRan `x`\nEOF\nfi', "deny"),
    ('if true; then git add a.rs; fi', "pass"),
    # Run by another command.
    ('timeout 60 gh pr create -t t -b b', "deny"),
    ('taskset -c 4,5 git add -A', "deny"),
    ('flock /tmp/l git commit -am x', "deny"),
    ('cat <<EOF | timeout 9 gh pr comment 3 -F -\nRan `x`\nEOF', "deny"),
    ('timeout 60 gh pr create --draft -t t -b b', "pass"),
    ('A=1 B=$(x) git add .', "deny"),
    ('A=1 B=$(x) git add a.rs', "pass"),
    # (Shown or looked up, not run.)
    ('echo git add -A', "pass"),
    ('grep -rn "x" git add -A', "pass"),
    ('man git add -A', "pass"),
    ('tool --vcs git add .', "pass"),
    ('docker run img git add -A', "pass"),
    ('which git', "pass"),
    ('command -v git', "pass"),
    # Text that reaches the message indirectly.
    ('M="s Claude-Session: x"; git commit -m "$M"', "deny"),
    (f'B="{URL}"; gh pr create --draft -t t -b "$B"', "deny"),
    (f'B="{URL}"; gh pr create --draft -t t -b $B', "deny"),
    ("cat > /tmp/wg-msg <<'EOF'\ns\n\nClaude-Session: x\nEOF\ngit commit -F /tmp/wg-msg", "deny"),
    ("printf 's\\n\\nClaude-Session: x\\n' > OLD && git commit -F OLD", "deny", {"OLD": "clean\n"}),
    ('M="subject"; git commit -m "$M"', "pass"),
    ("git commit --trailer 'Claude-Session: x' -m s", "deny"),
    ("git commit --trailer 'Reviewed-by: a' -m s", "pass"),
    (f'git commit --message "s\n\n{URL}"', "deny"),
    ('git commit --message "s"', "pass"),
    (f"git commit -F /dev/stdin <<'EOF'\ns\n{URL}\nEOF", "deny"),
    # The file is looked for wherever the command may run.
    ('cd both && git commit -F M2', "deny", {"M2": "clean\n", "both/M2": "s\n\nClaude-Session: x\n"}),
    ('git -C wt commit -F MSG', "deny", {"wt/MSG": "s\n\nClaude-Session: x\n"}),
    ('cd wt && git commit -F MSG', "deny", {"wt/MSG": "s\n\nClaude-Session: x\n"}),
    ('cd wt && git commit -F MSG', "pass", {"wt/MSG": "s\n"}),
    ('cd wt && gh pr create --draft -t t --body-file B', "deny", {"wt/B": f"{URL}\n"}),
    # gh's false values.
    ('gh pr create --draft=0 -t t -b b', "deny"),
    ('gh pr create --draft=F -t t -b b', "deny"),
    ('gh pr create --draft=False -t t -b b', "deny"),
    ('gh pr create --draft=1 -t t -b b', "pass"),
    # A heredoc opened in a substitution that ends before its body.
    ("echo $(cat <<EOF) > x; gh pr comment 3 -F - <<'EOF'\nRan `x`\nEOF", "pass"),
    # --- What the reviews' mutations showed untested. ---
    ('git add -- src/a.rs', "pass"),
    ('git add --al', "deny"),
    ('git add ./.', "deny"),
    ('git add "**"', "deny"),
    ("git add ':(top)'", "deny"),
    ('git commit -m x -- .', "pass"),
    ('git add a.rs 2>/dev/null', "pass"),
    ('git add a.rs &>/dev/null', "pass"),
    ('git add a.rs > . 2>&1', "pass"),
    ('git add -A 2>/dev/null', "deny"),
    ('gh pr create -t t -b b &> log', "deny"),
    ('gh pr create -t t -b b >log 2>&1 -d', "pass"),
    ('git add `echo -A`', "pass"),
    ('x=`git add -A`', "deny"),
    ('echo "$(git add -A)"', "deny"),
    ('gh pr comment 3 -F - <<EOF\nplain\nEOF', "pass"),
    # --- Found by the review of the third version: ordinary commands. ---
    ('gh pr create --help', "pass"),
    ('gh pr create -h', "pass"),
    ('git add -n .', "pass"),
    ('git add -A --dry-run', "pass"),
    ('git diff --name-only | xargs -r git add -u --', "pass"),
    ('xargs git add -u', "pass"),
    ('git add -u --pathspec-from-file=list', "pass"),
    ('cat > f <<EOF\nRan `x`\nEOF\nfind . -name gh', "pass"),
    ('cat > f <<EOF\nRan `x`\nEOF\ncp git gh', "pass"),
    ('cat > f <<EOF\nRan `x`\nEOF\ncommand -v gh', "pass"),
    ('cat > f <<EOF\nRan `x`\nEOF\ngh pr list', "deny"),
    ('git log --oneline -- .', "pass"),
    ('git diff -- .', "pass"),
    ('git restore .', "pass"),
    ('git checkout -- .', "pass"),
    ('git status .', "pass"),
    ('git rm -r --cached .', "pass"),
    ('git worktree add .', "pass"),
    ('git config alias.x "add -A"', "pass"),
    ('gh issue create -t "pr create" -b b', "pass"),
    ('gh search prs create', "pass"),
    ("git commit -m 'costs $5'", "pass"),
    # (What the mutations showed untested.)
    ('git commit -m x -- -a', "pass"),
    ('gh pr create -t t -b b -- --draft', "deny"),
    ('x=`gh pr comment 3 -F - <<EOF\nRan $(date)\nEOF\n`', "deny"),
    ('git commit -F ~/MSG', "deny", {"MSG": "s\n\nClaude-Session: x\n"}),
    ('git commit -F ~/MSG', "pass", {"MSG": "s\n"}),
    ('git commit --al -m x', "deny"),
    # --- Each runner and reserved word (the last review's mutations). ---
    ('env -i git add -A', "deny"),
    ('command git add -A', "deny"),
    ('command -V gh', "pass"),
    ('exec git add -A', "deny"),
    ('nohup git add -A', "deny"),
    ('sudo -u x git add -A', "deny"),
    ('doas git add -A', "deny"),
    ('nice -n 5 gh pr create -t t -b b', "deny"),
    ('ionice -c 3 git add -A', "deny"),
    ('stdbuf -oL git add -A', "deny"),
    ('setsid git add -A', "deny"),
    ('chrt -b 0 git add -A', "deny"),
    ('numactl -N 0 git add -A', "deny"),
    ('watch git add -A', "deny"),
    ('watch git status', "pass"),
    ('xargs -I{} git add {}', "pass"),
    ('if a; then :; elif git add -A; then :; fi', "deny"),
    ('while git add -A; do :; done', "deny"),
    ('until git add -A; do :; done', "deny"),
    ('{ :; } ; } git add -A', "deny"),
    ('time git add -A', "deny"),
    ('if a; then :; fi git add -A', "deny"),
    ('for x in a; do :; done git add -A', "deny"),
    ('coproc git add -A', "deny"),
    # A program whose name is not known is not git.
    ('$(which git) add -A', "pass"),
    ('timeout 5 $(which git) add -A', "pass"),
    # One delimiter opened twice at one level: each body by its own.
    ("cat <<EOF; gh pr comment 3 -F - <<'EOF'\nplain\nEOF\nRan `x`\nEOF", "pass"),
    ("cat <<'EOF'; gh pr comment 3 -F - <<EOF\nplain\nEOF\nRan `x`\nEOF", "deny"),
    ("cat <<EOF; gh pr comment 3 -F - <<'EOF'\nRan `x`\nEOF\nplain\nEOF", "deny"),
    # Not a command at all.
    ('ls', "pass"),
    ('', "pass"),
]


def run(cmd, files):
    with tempfile.TemporaryDirectory() as d:
        for name, text in (files or {}).items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        # (HOME is the directory too, for `~`.)
        p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True,
                           env=dict(os.environ, HOME=d),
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
