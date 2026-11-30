#!/usr/bin/env python3
"""PreToolUse guard for Bash (the workflow plugin; see its pull-requests
skill).

Denies four mistakes the repositories' rules name, which prose did not
prevent:
1. Staging everything: `git add -A`, `git add --all`, `git add .` (`./`,
   `*`, `:/`) and `git commit -a`: files are staged by explicit path.
2. A Claude session line in what is being published: `Claude-Session:`
   or a `claude.ai/code/session_...` URL in the message of a
   `git commit` or in the title or body of a `gh pr create` (given in
   the command, or in the file `-F`/`--body-file`/`--file` names).
3. `gh pr create` without `--draft`: every pull request opens as a
   draft.
4. A heredoc with an unquoted delimiter whose body holds a backquote or
   `$(`, in a call that runs `gh` or `git commit`: the shell runs that
   text (a description's `` `cargo test` `` ran the suite). `<<'EOF'`
   keeps it text.
Anything else passes. On a parse problem the hook lets the call through.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shellscan import HEREDOC, Scanner  # noqa: E402

SESSION = re.compile(r"Claude-Session:|claude\.ai/code/session_")


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{reason} See the pull-requests skill.",
        }
    }))
    sys.exit(0)


class Recording(Scanner):
    """A `Scanner` that also keeps what the shell would expand in the
    bodies of the heredocs whose delimiter is not quoted."""

    def __init__(self, cmd: str, quoted: list = None, expanding: list = None) -> None:
        super().__init__(cmd, quoted)
        # The bodies of unquoted-delimiter heredocs holding ` or $(.
        self.expanding = [] if expanding is None else expanding

    def bodies(self, pending: list) -> None:
        s, start = self.s, self.i
        # The line that opened them: the text before this newline.
        line_end = start - 1
        line_start = s.rfind("\n", 0, max(line_end, 0)) + 1
        line = s[line_start:max(line_end, line_start)]
        raw = {}
        for m in HEREDOC.finditer(line):
            word = re.sub(r"\\(.)|['\"]", r"\1", m.group(2))
            raw.setdefault(word, []).append(m.group(2))
        for word, dash in pending:
            body_start = self.i
            super().bodies([(word, dash)])
            body = s[body_start:self.i]
            tokens = raw.get(word, [])
            quoted = bool(tokens) and all(re.search(r"['\"\\]", t) for t in tokens)
            if not quoted and re.search(r"`|\$\(", body):
                self.expanding.append(word)


def scan(cmd: str) -> tuple:
    """The command's code (see `Scanner`), its quoted strings, and the
    delimiters of the heredocs whose bodies the shell would expand."""
    sc = Recording(cmd)
    return sc.code(), sc.quoted, sc.expanding


def words_after(code: str, i: int, quoted: list) -> list:
    """The words of the command whose name ends at `i`, up to its end
    (`;`, `&`, `|`, a newline, a closing parenthesis), each quoted
    string as its text."""
    out = []
    j = i
    while j < len(code) and code[j] not in ";&|\n)":
        j += 1
    for w in code[i:j].split():
        out.append(re.sub(r"\0(\d+)\0", lambda q: quoted[int(q.group(1))], w))
    return out


# git's options before the subcommand that take an argument.
GIT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def commands(code: str, quoted: list, name: str) -> list:
    """Each run of `name` (`git`, `gh`) in the code: its words after the
    name, the options before the subcommand dropped for git."""
    found = []
    for m in re.finditer(r"(?:(?<![\w./-])|(?<=/))" + name + r"(?![\w.-])", code):
        words = words_after(code, m.end(), quoted)
        if name == "git":
            k = 0
            while k < len(words) and words[k].startswith("-"):
                k += 2 if words[k] in GIT_ARG else 1
            words = words[k:]
        if words:
            found.append(words)
    return found


# Pathspecs that name the whole tree (or all of the directory).
EVERYTHING = {".", "./", "*", ":/"}


def short_flag(words: list, letter: str) -> bool:
    """Whether a bundle of short options (`-am`, `-A`) holds `letter`."""
    return any(re.fullmatch(r"-[A-Za-z]+", w) and letter in w for w in words)


def files_named(words: list, options: tuple) -> list:
    """The arguments of the options that name a file (`-F x`, `--file=x`)."""
    out = []
    for k, w in enumerate(words):
        if w in options and k + 1 < len(words):
            out.append(words[k + 1])
        else:
            for o in options:
                if o.startswith("--") and w.startswith(o + "="):
                    out.append(w[len(o) + 1:])
    return out


def session_in_files(paths: list, cwd: str) -> bool:
    for p in paths:
        if p == "-":
            continue
        try:
            full = p if os.path.isabs(p) else os.path.join(cwd, p)
            if os.path.getsize(full) > 2_000_000:
                continue
            with open(full, "r", errors="replace") as f:
                if SESSION.search(f.read()):
                    return True
        except OSError:
            continue
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        return
    ti = data.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(cmd, str):
        return
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
    try:
        code, quoted, expanding = scan(cmd)
        gits = commands(code, quoted, "git")
        ghs = commands(code, quoted, "gh")
    except Exception:
        return

    commits = [w[1:] for w in gits if w[0] == "commit"]
    creates = [w[2:] for w in ghs if w[:2] == ["pr", "create"]]

    for w in gits:
        if w[0] == "add" and (short_flag(w[1:], "A") or "--all" in w[1:]
                              or any(x in EVERYTHING for x in w[1:])):
            deny("`git add -A`, `--all` or `.` stages whatever is in the tree: "
                 "stage the files by explicit path (`git add path ...`).")
    for w in commits:
        if short_flag(w, "a") or "--all" in w:
            deny("`git commit -a` stages every tracked change: stage the files "
                 "by explicit path (`git add path ...`), then commit.")

    if commits or creates:
        in_files = session_in_files(
            [p for w in commits for p in files_named(w, ("-F", "--file"))]
            + [p for w in creates for p in files_named(w, ("-F", "--body-file"))], cwd)
        if SESSION.search(cmd) or in_files:
            deny("The text holds a `Claude-Session:` line or a Claude session URL "
                 "(claude.ai/code/session_...): the repositories keep them out of "
                 "commit messages and pull request descriptions. Remove it and run "
                 "the command again.")

    for w in creates:
        if "--draft" not in w and not short_flag(w, "d"):
            deny("`gh pr create` without `--draft`: every pull request opens as a "
                 "draft, and leaving draft is the reviewer's step.")

    if expanding and (ghs or commits):
        deny(f"The heredoc `<<{expanding[0]}` has an unquoted delimiter and its body "
             "holds a backquote or `$(`, which the shell would run: write "
             f"`<<'{expanding[0]}'` so that the text stays text.")


if __name__ == "__main__":
    main()
