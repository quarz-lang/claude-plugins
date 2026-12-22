#!/usr/bin/env python3
"""PreToolUse guard for Bash (the workflow plugin; see its pull-requests
skill).

Denies five mistakes the repositories' rules name, which prose did not
prevent:
1. Staging everything: `git add -A`, `--all`, a pathspec that names the
   whole tree (`.`, `./`, `*`, `:/`, ...) and `git commit -a`: files are
   staged by explicit path. (A dry run, `-n`, passes.)
2. A Claude session line in what is being published: `Claude-Session:`
   or a `claude.ai/code/session_...` URL in the message of a
   `git commit` or in the title or body of a `gh pr create`, given as
   an argument (a `--trailer` too) or in the file `-F`/`--file`/
   `--body-file` names. (When the text comes from a file, standard
   input, a variable or a command substitution, the whole call is
   searched as well.)
3. `gh pr create` without `--draft`: every pull request opens as a
   draft.
4. A heredoc with an unquoted delimiter whose body holds a backquote or
   `$(`, in a call that runs `gh` or `git commit`: the shell runs that
   text (a description's `` `cargo test` `` ran the suite). `<<'EOF'`
   keeps it text.
5. In a checkout of quarz, the tests its CI runs: `cargo test` with no
   package or test binary named, `-p quarz-cli` with no `--test`, and
   `--test build` or `--test std` with no test's name
   (`cargotests.py`).
Anything else passes. On any problem the hook lets the call through: it
never fails a call it could not read.

The command is read with the long-jobs guard's `Scanner` (`shellscan.py`),
which tells the code that runs from quoted text, comments and heredoc
bodies; `Recording` keeps what the checks need beyond it (which heredocs
the shell expands, where a command substitution begins and ends), and
`commands` splits the code into commands and their words.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cargotests  # noqa: E402
from shellscan import HEREDOC, Scanner  # noqa: E402

SESSION = re.compile(r"(?i:claude-session:)|claude\.ai/code/session_")
# What the shell expands in an unquoted heredoc's body: a backquote or
# `$(` (not `$((`, arithmetic), unless escaped.
EXPANDS = re.compile(r"(?<!\\)(?:`|\$\((?!\())")
# The marks `Recording` leaves in the code: a command substitution
# (`\x04...\x05`), a double-quoted string holding some (`\x02...\x03`,
# the scanner's), and in a word, text that is not known (`\x01`).
SUB, SUB_END, STR, STR_END, UNKNOWN = "\x04", "\x05", "\x02", "\x03", "\x01"


def deny(reason: str, skill: str = "pull-requests") -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{reason} See the {skill} skill.",
        }
    }))
    sys.exit(0)


class Recording(Scanner):
    """A `Scanner` that wraps each command substitution's code in
    `\x04...\x05`, so that its words are not taken for the arguments of
    the command around it, and records the heredocs the shell expands:
    those whose delimiter is not quoted and whose body holds a backquote
    or `$(`. A script given to `bash -c` and a backquoted substitution
    are read by a `Recording` too."""

    def __init__(self, cmd: str, quoted: list = None, state: dict = None) -> None:
        super().__init__(cmd, quoted)
        # Shared with the scanners of nested texts: the delimiters of
        # expanding heredocs, and, for each `code` being read (a
        # substitution's is its own), the heredocs opened and not yet
        # given their bodies: (delimiter, quoted).
        self.state = {"expanding": [], "levels": []} if state is None else state

    def child(self, text: str) -> "Recording":
        return Recording(text, self.quoted, self.state)

    def at(self, text: str) -> bool:
        found = super().at(text)
        if found and text == "<<":
            # (Asked once per heredoc operator, after `<<<` was ruled
            # out: whether its delimiter is quoted is known only here.)
            m = HEREDOC.match(self.s, self.i)
            word = re.sub(r"\\(.)|['\"]", r"\1", m.group(2)) if m else ""
            if m and not word[:1].isdigit() and self.state["levels"]:
                quoted = re.search(r"['\"\\]", m.group(2)) is not None
                self.state["levels"][-1].append((word, quoted))
        return found

    def bodies(self, pending: list) -> None:
        for word, dash in pending:
            start = self.i
            super().bodies([(word, dash)])
            # (Not recorded: taken as quoted, so that nothing is refused
            # on a guess.)
            level = self.state["levels"][-1] if self.state["levels"] else []
            quoted = True
            for k, (opened, was_quoted) in enumerate(level):
                if opened == word:
                    quoted = was_quoted
                    del level[k]
                    break
            if not quoted and EXPANDS.search(self.s[start:self.i]):
                self.state["expanding"].append(word)

    def code(self, closer: bool = False) -> str:
        # (A heredoc opened in a substitution that ends before its body
        # is never given one: what this level opened ends with it.)
        self.state["levels"].append([])
        try:
            inner = super().code(closer)
        finally:
            self.state["levels"].pop()
        return SUB + inner + SUB_END if closer else inner

    def mark(self, text: str, out: list, double: bool = False) -> str:
        if self.script_of_shell(out):
            script = re.sub(r'\\([\\"$`])', r"\1", text) if double else text
            # (Its commands are commands of their own, not arguments of
            # the shell that runs them.)
            return " ; " + self.child(script).code() + " ; "
        self.quoted.append(text)
        return f"\0{len(self.quoted) - 1}\0"

    def backquoted(self) -> str:
        s, j = self.s, self.i
        while j < self.n and s[j] != "`":
            j += 2 if s[j] == "\\" else 1
        inner = s[self.i:j]
        self.i = j + 1
        return SUB + self.child(inner).code() + SUB_END


def commands(code: str, quoted: list) -> list:
    """The commands of the code, each a list of words, the ones inside
    command and process substitutions included (as commands of their
    own). A word is its text, quoted strings as their text; the part of
    a word that a substitution gives is `\x01`. Redirections and their
    targets are left out."""
    found = []

    def read(i: int, closer: str, parens: bool) -> int:
        words, cur, started, skip, depth = [], [], False, False, 0

        def end_word() -> None:
            nonlocal cur, started, skip
            if started:
                if not skip:
                    words.append("".join(cur))
                skip = False
            cur, started = [], False

        def end_command() -> None:
            nonlocal words, skip
            end_word()
            if words:
                found.append(words)
            words, skip = [], False

        while i < len(code):
            c = code[i]
            if c == closer and not (parens and depth):
                end_command()
                return i + 1
            if c in (SUB, STR):
                # (A nested text's commands are found as they end, before
                # the command they are an argument of.)
                i = read(i + 1, SUB_END if c == SUB else STR_END, False)
                cur.append(UNKNOWN)
                started = True
            elif c == "\0":
                j = code.index("\0", i + 1)
                cur.append(quoted[int(code[i + 1:j])])
                started = True
                i = j + 1
            elif c in " \t":
                end_word()
                i += 1
            elif c in "<>" and code[i + 1:i + 2] == "(":
                # A process substitution.
                i = read(i + 2, ")", True)
                cur.append(UNKNOWN)
                started = True
            elif c in "<>" or (c == "&" and code[i + 1:i + 2] == ">"):
                # A redirection: a number before it is its descriptor,
                # the word after it its target (a heredoc's delimiter is
                # already gone).
                if started and "".join(cur).isdigit():
                    cur, started = [], False
                end_word()
                heredoc = code.startswith("<<", i) and not code.startswith("<<<", i)
                while i < len(code) and code[i] in "<>&|":
                    i += 1
                skip = not heredoc
            elif c in "\n;&|()":
                if parens and c in "()":
                    depth += 1 if c == "(" else -1
                end_command()
                i += 1
            else:
                cur.append(c)
                started = True
                i += 1
        end_command()
        return i

    read(0, "", False)
    return found


# What may stand before a command's name without being it: the shell's
# reserved words, a brace, a negation.
BEFORE = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time",
          "fi", "done", "coproc"}
# Commands that run the command given after their own arguments.
RUNNERS = {"env", "command", "exec", "nohup", "sudo", "doas", "xargs", "nice", "ionice",
           "timeout", "taskset", "flock", "stdbuf", "setsid", "chrt", "numactl", "watch"}


def program(words: list) -> tuple:
    """The program a command runs (`git`, `gh`, or '') and its
    arguments: past reserved words and variable assignments, and, when
    the command is one that runs another (`xargs git add`,
    `timeout 60 gh ...`, `taskset -c 4,5 git ...`), the first `git` or
    `gh` among its words. A `git` or `gh` that is another command's
    argument (`find . -name gh`, `cp git gh`) is not a program."""
    k = 0
    while k < len(words):
        w = words[k]
        if w in BEFORE:
            k += 1
        elif re.match(r"[A-Za-z_]\w*=", w):
            # (`B=$(x)`: the scanner sets the substitution apart.)
            k += 2 if w.endswith("=") and words[k + 1:k + 2] == [UNKNOWN] else 1
        else:
            break
    if k >= len(words) or UNKNOWN in words[k]:
        return "", []
    name = os.path.basename(words[k])
    if name in ("git", "gh"):
        return name, words[k + 1:]
    # (`command -v git` looks a name up and runs nothing.)
    if name in RUNNERS and words[k + 1:k + 2] not in (["-v"], ["-V"]):
        for j in range(k + 1, len(words)):
            if os.path.basename(words[j]) in ("git", "gh") and UNKNOWN not in words[j]:
                return os.path.basename(words[j]), words[j + 1:]
    return "", []


class Options:
    """A command's arguments read with its options' shapes: which short
    and long options take a value (`short`, `long`), and which short
    ones take one only when it is attached (`attached`: `-uall`)."""

    def __init__(self, words: list, short: str, long: tuple, attached: str = "") -> None:
        self.flags, self.values, self.rest = {}, {}, []
        k = 0
        while k < len(words):
            w = words[k]
            k += 1
            if w == "--":
                self.rest += words[k:]
                break
            if w.startswith("--") and UNKNOWN not in w.split("=", 1)[0]:
                name, eq, value = w.partition("=")
                if name in long:
                    if not eq and k < len(words):
                        value = words[k]
                        k += 1
                    self.values.setdefault(name, []).append(value)
                else:
                    self.flags[name] = value if eq else ""
            elif len(w) > 1 and w[0] == "-" and w[1] != "-" and UNKNOWN not in w[:2]:
                for j, letter in enumerate(w[1:], 1):
                    if letter in short:
                        value = w[j + 1:]
                        if not value and k < len(words):
                            value = words[k]
                            k += 1
                        self.values.setdefault("-" + letter, []).append(value)
                        break
                    if letter in attached or not letter.isalnum():
                        break
                    self.flags["-" + letter] = ""
            else:
                self.rest.append(w)

    def has(self, *names: str) -> bool:
        return any(n in self.flags for n in names)

    def given(self, *names: str) -> list:
        return [v for n in names for v in self.values.get(n, [])]


# git's options before the subcommand that take a value in the next word.
GIT_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
             "--config-env", "--super-prefix", "--attr-source"}


def git_command(args: list) -> tuple:
    """git's arguments as the directories `-C` names, the subcommand
    ('' when none is known) and the subcommand's own arguments."""
    dirs, k = [], 0
    while k < len(args) and args[k].startswith("-"):
        if args[k] == "-C" and k + 1 < len(args):
            dirs.append(args[k + 1])
        k += 2 if args[k] in GIT_VALUE else 1
    if k >= len(args) or UNKNOWN in args[k]:
        return dirs, "", []
    return dirs, args[k], args[k + 1:]


ADD_LONG = ("--chmod", "--pathspec-from-file")
COMMIT_SHORT, COMMIT_ATTACHED = "mFCct", "uS"
COMMIT_LONG = ("--message", "--file", "--reuse-message", "--reedit-message", "--fixup",
               "--squash", "--author", "--date", "--template", "--cleanup", "--trailer",
               "--pathspec-from-file")
CREATE_SHORT = "tbFBHalmprRT"
CREATE_LONG = ("--title", "--body", "--body-file", "--base", "--head", "--assignee",
               "--label", "--milestone", "--project", "--reviewer", "--repo",
               "--template", "--recover")
# Pathspecs that name the whole tree (or all of the directory).
EVERYTHING = {".", "./", "./.", "..", "*", "**", ":/", ":(top)"}


def session_in_file(path: str, dirs: list) -> bool:
    """Whether the file a command names holds a session line, looked for
    in each directory the command may run in."""
    if path == "-" or UNKNOWN in path or "\0" in path:
        return False
    path = os.path.expanduser(path)
    for d in dirs:
        full = path if os.path.isabs(path) else os.path.join(d, path)
        if os.path.isfile(full):
            with open(full, "rb") as f:
                text = f.read(2_000_000).decode("utf-8", "replace")
            if SESSION.search(text):
                return True
    return False


def check(data: dict) -> None:
    ti = data.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if data.get("tool_name") != "Bash" or not isinstance(cmd, str):
        return
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
    sc = Recording(cmd)
    code = sc.code()
    expanding = sc.state["expanding"]

    # The directories a relative file may be in: the call's, and those a
    # `cd` or `git -C` of the call names.
    dirs, runs_gh, commits = [cwd], False, False
    programs = []
    for words in commands(code, sc.quoted):
        name, args = program(words)
        if words and words[0] == "cd" and len(words) > 1 and UNKNOWN not in words[1]:
            dirs.append(os.path.join(cwd, os.path.expanduser(words[1])))
        if name in ("git", "gh"):
            programs.append((name, args))

    # (A text whose content is not in an argument, a substitution's
    # output or a variable's value, or that comes from a file, which
    # the call itself may write or which standard input stands for: the
    # whole call is searched then, beside the file as it is now.)
    def texts_hold_session(values: list, files: list, here: list) -> bool:
        if any(SESSION.search(v) for v in values):
            return True
        if files or any(UNKNOWN in v or "$" in v for v in values):
            if SESSION.search(cmd):
                return True
        return any(session_in_file(f, here) for f in files)

    session_reason = (
        "The text holds a `Claude-Session:` line or a Claude session URL "
        "(claude.ai/code/session_...): the repositories keep them out of commit "
        "messages and pull request descriptions. Remove it and run the command again.")

    for name, args in programs:
        if name == "git":
            given, sub, rest = git_command(args)
            here = dirs + [os.path.join(cwd, os.path.expanduser(d)) for d in given if UNKNOWN not in d]
            if sub in ("add", "stage"):
                o = Options(rest, "", ADD_LONG)
                # (A dry run stages nothing.)
                if not o.has("-n", "--dry-run") and (
                        o.has("-A", "--all", "--al", "--no-ignore-removal")
                        or any(p in EVERYTHING for p in o.rest)):
                    deny("`git add -A`, `--all` or `.` stages whatever is in the tree: "
                         "stage the files by explicit path (`git add path ...`).")
            elif sub == "commit":
                commits = True
                o = Options(rest, COMMIT_SHORT, COMMIT_LONG, COMMIT_ATTACHED)
                if o.has("-a", "--all", "--al"):
                    deny("`git commit -a` stages every tracked change: stage the files "
                         "by explicit path (`git add path ...`), then commit.")
                if texts_hold_session(o.given("-m", "--message", "--trailer"), o.given("-F", "--file"), here):
                    deny(session_reason)
        else:
            runs_gh = True
            o = Options(args, CREATE_SHORT, CREATE_LONG)
            # (Asking for its help opens nothing.)
            if o.rest[:2] not in (["pr", "create"], ["pr", "new"]) or o.has("-h", "--help"):
                continue
            if texts_hold_session(o.given("-t", "--title", "-b", "--body"),
                                  o.given("-F", "--body-file"), dirs):
                deny(session_reason)
            # (`--draft=0`, `=f`, `=false`, any case: gh reads them as false.)
            if not o.has("-d") and o.flags.get("--draft", "false").lower() in ("false", "f", "0"):
                deny("`gh pr create` without `--draft`: every pull request opens as a "
                     "draft, and leaves draft after its review.")

    if expanding and (runs_gh or commits):
        deny(f"The heredoc `<<{expanding[0]}` has an unquoted delimiter and its body "
             "holds a backquote or `$(`, which the shell would run: write "
             f"`<<'{expanding[0]}'` so that the text stays text.")

    def commands_of(text: str) -> list:
        # (The scanner puts a space on each side of a substitution, which
        # would part `B=$(x)` and `$(pwd)/t` into words.)
        scanner = Recording(text)
        code = scanner.code().replace(" " + SUB, SUB).replace(SUB_END + " ", SUB_END)
        code = cargotests.linked_code(code).replace(SUB, f"{SUB} {cargotests.OPEN} ; ")
        code = code.replace(SUB_END, f" ; {cargotests.CLOSE} {SUB_END}")
        return commands(code, scanner.quoted)

    reason, checkout = cargotests.Finder(commands_of).find(cmd, cwd)
    if reason:
        script = "tools/local-checks.sh"
        how = (f"Run `{script}`: it picks the checks from the changed files."
               if os.path.isfile(os.path.join(checkout, script))
               else "Run the test binaries of the areas the change belongs to, by name.")
        deny(f"{reason}, which is CI's to do. {how} To reproduce a CI failure, name the one "
             "test: `cargo test -p quarz-cli --test build -- --exact NAME`.", "local-checks")


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if isinstance(data, dict):
            check(data)
    except SystemExit:
        raise
    except BaseException:
        # (Whatever went wrong, reading the input, the command or a
        # file: the call is not this hook's to fail.)
        return


if __name__ == "__main__":
    main()
