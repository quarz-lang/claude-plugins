"""Finds the `cargo test` calls that quarz leaves to its CI, for the
workflow plugin's guard (`workflow-guard.py`).

In a checkout of quarz (a directory with `crates/quarz-cli/Cargo.toml`),
three forms of `cargo test` and `cargo nextest run` are found:
1. no package and no test binary named: the full suite;
2. the package `quarz-cli` with no test binary named: all of its
   binaries;
3. `--test build` or `--test std` with no test's name: every fixture and
   every std test, compiled.
A call that runs no integration test (`--lib`, `--bin quarz`, `--doc`,
`--no-run`) is none of them.

The command is followed as far as its text shows what runs: behind the
commands that run another (`timeout`, `taskset`, ...), in a variable the
call assigns or a `for` goes over, and in the shell script a command
runs. Refusing a call that is right is worse than missing one: what the
text does not show (a variable of the environment, a substitution's
output, the target of a `cd` that is not there, a branch of an
`if` or a `case`, what follows `[ ... ] &&`) lets the call through.
"""
import fnmatch
import itertools
import os
import re
import time

UNKNOWN = "\x01"
# The word `commands_of` puts first in a command that follows `&&`, `||`.
LINK = "\x06"
# The commands it puts before and after those of a substitution, which
# come before the command that holds it.
OPEN, CLOSE = "\x07", "\x0e"
# Commands whose answer chooses what the rest of an `&&`/`||` list does.
# (`0`: an arithmetic command, as the scanner writes it.)
TESTS = {"[", "[[", "test", "grep", "0"}
SHELLS = {"bash", "sh", "zsh", "dash"}
# Reserved words and the like before a command's name.
BEFORE = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}",
          "fi", "done", "coproc"}
DECLARE = {"export", "local", "readonly", "declare", "typeset"}
# Commands that run the command given after their own arguments: the
# short options that take their value from the next word, and how many
# words that are not options come before the command (a number, a
# duration or a CPU list is passed over without being counted).
RUNNERS = {"env": ("uC", 0), "command": ("", 0), "exec": ("a", 0), "nohup": ("", 0),
           "sudo": ("ugCpD", 0), "doas": ("uC", 0), "xargs": ("nPILsadE", 0),
           "nice": ("n", 0), "ionice": ("cn", 0), "timeout": ("ks", 0),
           "taskset": ("", 0), "flock": ("wE", 1), "stdbuf": ("ioe", 0),
           "setsid": ("", 0), "setarch": ("", 0), "chrt": ("TPD", 0),
           "numactl": ("NmCpi", 0), "watch": ("n", 0), "time": ("fo", 0),
           "perf": ("eoxrCpF", 1), "strace": ("eoPpsu", 0), "valgrind": ("", 0),
           "rustup": ("", 2), "unbuffer": ("", 0), "systemd-run": ("pu", 0)}
NUMBER = re.compile(r"(?:0x)?\d[\w.,:-]*")
ASSIGN = re.compile(r"([A-Za-z_]\w*)(\+?)=(.*)", re.S)
VAR = re.compile(r"\$(\w+)")
LONG_OPTION = {"--signal", "--kill-after", "--adjustment", "--class", "--cpu-list", "--max-args",
               "--max-procs", "--timeout", "--unset", "--chdir", "--user", "--output",
               "--format", "--property", "--event"}
FUNCTION = re.compile(r"(?m)(?:^|[;&|{])[ \t]*(?:([\w-]+)[ \t]*\(\)|function[ \t]+([\w-]+))")
ARRAY = re.compile(r"""(?m)(^|[\s;])(\w+\+?)=\((?:[^()'"]|'[^']*'|"[^"]*"|\([^()]*\))*\)""")
TOPLEVEL = re.compile(r"\$\(git rev-parse --show-toplevel(?: 2>[ ]?/dev/null)?\)")
# Commands that give a variable a value the text does not show.
READS = {"read", "mapfile", "readarray", "getopts", "printf", "unset"}
# Commands that name a script without changing or running it.
LOOKING = {"chmod", "cat", "ls", "echo", "test", "[", "[[", "cd", "grep", "rg", "shellcheck", "wc",
           "head", "tail", "less", "file", "stat", "diff"} | SHELLS
# git's subcommands that leave the files of the checkout as they are.
GIT_KEEPS = {"add", "commit", "diff", "log", "show", "status", "blame", "fetch", "push",
             "rev-parse", "branch", "worktree", "ls-files", "remote", "tag"}
# The script that is the way to run these tests, whatever it holds.
ALLOWED_SCRIPT = "/tools/local-checks.sh"
WHOLE = ("build", "std")
# What is read of one call: the scripts' bytes in all, the seconds, the
# scripts in scripts, and a variable's length.
MAX_BYTES, MAX_SECONDS, MAX_DEPTH, MAX_VALUE = 200_000, 3.0, 4, 4096

GLOBAL_VALUE = {"-C", "-Z", "--config", "--color"}
SHORT_VALUE = "pjFZCEP"
LONG_VALUE = {
    "--package", "--test", "--bin", "--example", "--bench", "--features", "--exclude",
    "--target", "--target-dir", "--manifest-path", "--profile", "--jobs", "--color",
    "--message-format", "--config", "--artifact-dir", "--lockfile-path",
    # nextest's
    "--filterset", "--filter-expr", "--run-ignored", "--partition", "--test-threads",
    "--retries", "--cargo-profile", "--build-jobs", "--config-file", "--tool-config-file",
    "--max-fail", "--failure-output", "--success-output", "--status-level",
    "--final-status-level", "--archive-file", "--no-tests"}
# The test program's own options (after `--`) that take a value.
HARNESS_VALUE = {"--skip", "--test-threads", "--format", "--color", "--logfile",
                 "--shuffle-seed", "-Z"}


def linked_code(code: str) -> str:
    """The scanner's code with `&&` and `||` as `LINK`, and a subshell
    after one as a group in braces."""
    code = re.sub(r"(?:&&|\|\|)\s*", f" ; {LINK} ", code)
    at = code.find(LINK + " (")
    while at >= 0:
        depth, end = 1, at + 3
        while end < len(code) and depth:
            depth += {"(": 1, ")": -1}.get(code[end], 0)
            end += 1
        code = f"{code[:at]}{LINK} {{ {code[at + 3:end - 1]} ; }} {code[end:]}"
        at = code.find(LINK + " (", at + 3)
    return code


def known(word: str) -> bool:
    return not any(c in word for c in (UNKNOWN, "$", "\0"))


def above(path: str, name: str) -> str:
    """The nearest directory at or above `path` that has `name`, or ''."""
    path = os.path.realpath(path)
    while not os.path.isfile(os.path.join(path, name)):
        up = os.path.dirname(path)
        if up == path:
            return ""
        path = up
    return path


def checkout_of(path: str) -> str:
    """The checkout of quarz `path` is in, or ''."""
    return above(path, "crates/quarz-cli/Cargo.toml")


def expand(words: list, env: dict) -> list:
    """The words with the call's own variables given their values: one
    list for each value of a `for` variable (at most 64 lists)."""
    names = []
    for w in words:
        names += [n for n in VAR.findall(w) if n in env and n not in names]
    found = []
    for values in itertools.islice(itertools.product(*(env[n] for n in names)), 64):
        now, out, size = dict(zip(names, values)), [], 0
        longest = max(map(len, values), default=0)
        for w in words:
            size += w.count("$") * longest
            if size > 16 * MAX_VALUE:
                out.append(UNKNOWN)
                continue
            new = VAR.sub(lambda m: now.get(m.group(1), m.group(0)), w)
            # (A variable alone is taken as unquoted: its value is split.)
            out += new.split() if new != w and VAR.fullmatch(w) else [new]
        found.append(out)
    return found


def shell_script(path: str, cwd: str, named: bool) -> str:
    """The path of the shell script a word names, or ''. (`named`: given
    to a shell; else its first line must name one.)"""
    if not known(path) or (cwd is None and not os.path.isabs(os.path.expanduser(path))):
        return ""
    path = os.path.join(cwd or "/", os.path.expanduser(path))
    if not os.path.isfile(path):
        return ""
    if not named:
        with open(path, "rb") as f:
            if not re.match(rb"#!.*\b(?:ba|z|da)?sh\b", f.readline(200)):
                return ""
    return path


def what_runs(words: list, cwd: str, functions: set) -> tuple:
    """What a command runs: ("cargo", its arguments), ("script", [path,
    arguments...]) or ("", [])."""
    k = 0
    while k < len(words) and (words[k] in BEFORE or ASSIGN.fullmatch(words[k])):
        k += 1
    if k >= len(words):
        return "", []
    first, rest = words[k], words[k + 1:]
    name = os.path.basename(first)
    if name == "cargo":
        return "cargo", rest
    # (A helper of the script: `run cargo test`, `step NAME cargo test`.)
    if first in functions:
        return ("cargo", rest[rest.index("cargo") + 1:]) if "cargo" in rest else ("", [])
    if name in RUNNERS or VAR.fullmatch(first):
        # (`command -v cargo` runs nothing. A variable whose value is not
        # known may hold a runner: `$PIN cargo test`.)
        if rest[:1] in (["-v"], ["-V"]) and name == "command":
            return "", []
        short, own = RUNNERS.get(name, ("", 0))
        k = 0
        while k < len(rest):
            w = rest[k]
            if w == "--":
                k += 1
                break
            if w.startswith("-") and len(w) > 1:
                k += 2 if w in LONG_OPTION or (len(w) == 2 and w[1] in short) else 1
            elif own:
                own -= 1
                k += 1
            elif NUMBER.fullmatch(w) or ASSIGN.fullmatch(w) or VAR.fullmatch(w):
                k += 1
            else:
                break
        kind, given = what_runs(rest[k:], cwd, functions) if rest[k:] else ("", [])
        # (xargs adds words that are not known.)
        return kind, given + [UNKNOWN] if kind and name == "xargs" else given
    if name in SHELLS or first in ("source", "."):
        k = 0
        while k < len(rest) and rest[k][:1] in ("-", "+"):
            # (`-c`: its script was read as commands. `-n` runs nothing.)
            if re.fullmatch(r"-\w*[cn]\w*", rest[k]):
                return "", []
            k += 2 if re.fullmatch(r"[-+]\w*[oO]", rest[k]) else 1
        path = shell_script(rest[k], cwd, True) if k < len(rest) else ""
        return ("script", [path] + rest[k + 1:]) if path else ("", [])
    path = shell_script(first, cwd, False) if "/" in first else ""
    return ("script", [path] + rest) if path else ("", [])


def refused(args: list, cwd: str) -> tuple:
    """Which of the three forms a cargo call is (its arguments), as a
    phrase, and the checkout; or ('', '')."""
    no, k = ("", ""), 0
    while k < len(args) and args[k][:1] in ("-", "+"):
        if args[k] == "-C" and k + 1 < len(args):
            cwd = moved(cwd, args[k + 1])
        k += 2 if args[k] in GLOBAL_VALUE else 1
    sub, args = args[k:k + 1], args[k + 1:]
    nextest = sub == ["nextest"]
    if nextest:
        if args[:1] not in (["run"], ["r"]):
            return no
        args = args[1:]
    elif sub not in (["test"], ["t"]):
        return no

    given, flags, names, k = {}, set(), [], 0
    harness = args[args.index("--") + 1:] if "--" in args else []
    args = args[:args.index("--")] if "--" in args else args

    def option(name: str, value: str) -> None:
        nonlocal k
        if value is None:
            value = args[k] if k < len(args) else ""
            k += 1
        given.setdefault({"-p": "--package"}.get(name, name), []).append(value)

    while k < len(args):
        w = args[k]
        k += 1
        name, eq, value = w.partition("=")
        if name in LONG_VALUE:
            option(name, value if eq else None)
        elif w.startswith("--"):
            flags.add(w)
        elif w.startswith("-"):
            # (`-qp NAME`: short options together.)
            for j, letter in enumerate(w[1:], 2):
                if letter in SHORT_VALUE:
                    option("-" + letter, w[j:].lstrip("=") or None)
                    break
                flags.add("-" + letter)
        elif known(w):
            names.append(w)
        else:
            # (It may hold any option.)
            return no
    k = 0
    while k < len(harness):
        w = harness[k]
        k += 2 if w in HARNESS_VALUE else 1
        if w.startswith("-"):
            flags.add("harness " + w)
        else:
            names.append(w)
    names += given.get("--filterset", []) + given.get("--filter-expr", []) + given.get("-E", [])

    # (Compiled and not run, listed, or its help.)
    if flags & {"--no-run", "-h", "--help", "harness --list", "harness --help", "harness -h"}:
        return no
    if "--manifest-path" in given:
        cwd = moved(cwd, os.path.dirname(given["--manifest-path"][-1]) or ".")
    checkout = checkout_of(cwd) if cwd is not None else ""
    if not checkout:
        return no

    # (A crate of its own inside the checkout is not quarz.)
    crate = above(cwd, "Cargo.toml")
    member = os.path.dirname(crate) == os.path.join(checkout, "crates")
    if crate.startswith(checkout + os.sep) and not member:
        return no

    call = "cargo nextest run" if nextest else "cargo test"
    packages, tests = given.get("--package", []), given.get("--test", [])
    if flags & {"--workspace", "--all"}:
        packages = []
        if any(fnmatch.fnmatchcase("quarz-cli", p) for p in given.get("--exclude", [])):
            return no
    elif not packages and member:
        # (In a crate's directory, that crate.)
        packages = [os.path.basename(crate)]
    # (`quarz-cli@0.1.0`, `path+file:...#quarz-cli`, `quarz-*`.)
    if packages and not any(
            fnmatch.fnmatchcase("quarz-cli", re.split(r"[@:]", p.split("#")[-1])[0]) for p in packages):
        return no
    every = bool(flags & {"--tests", "--all-targets"})
    if every or not tests:
        # (These name targets that are not integration tests.)
        if not every and (flags & {"--lib", "--bins", "--doc", "--examples", "--benches"}
                          or any(given.get(o) for o in ("--bin", "--example", "--bench"))):
            return no
        if not packages:
            return f"`{call}` with no `-p` and no `--test` runs the full suite", checkout
        return f"`{call} -p quarz-cli` with no `--test` runs every one of its test binaries", checkout
    whole = [b for b in WHOLE if any(fnmatch.fnmatchcase(b, t) for t in tests)]
    if whole and not names:
        return f"`{call} --test {whole[0]}` with no test's name runs the whole binary", checkout
    return no


def moved(cwd: str, to: str) -> str:
    """The directory `cd to` leads to from `cwd`; None when not known."""
    if to == "$_toplevel":
        return checkout_of(cwd) or None if cwd else None
    to = os.path.expanduser(re.sub(r"^\$HOME(?=/|$)", "~", to))
    if not known(to) or (cwd is None and not os.path.isabs(to)):
        return None
    to = os.path.join(cwd or "/", to)
    return to if os.path.isdir(to) else None


class Finder:
    """One call's search. `commands_of` gives a text's commands, each its
    words."""

    def __init__(self, commands_of) -> None:
        self.commands_of = commands_of
        self.bytes, self.until = MAX_BYTES, time.monotonic() + MAX_SECONDS
        self.seen = set()

    def find(self, cmd: str, cwd: str, args: list = (), depth: int = 0) -> tuple:
        """The first refused call `cmd` makes, as a phrase, and its
        checkout; or ('', ''). (`args`: those of the script `cmd` is.)"""
        if "cargo" not in cmd and "sh" not in cmd and "/" not in cmd:
            return "", ""
        self.bytes -= len(cmd)
        if self.bytes < 0:
            return "", ""
        # (`${X}` as `$X`: the scanner keeps the name of the latter only,
        # and writes `$x` for any other `${...}`: a variable `x` of the
        # call is told apart as `x__`.)
        text = re.sub(r"(?<!\\)\$\{(\w+)\}", r"$\1", cmd)
        text = re.sub(r"\$x(?!\w)", "$x__", text)
        text = TOPLEVEL.sub("$_toplevel", text)
        # An array's words are not commands; its value is not followed.
        text = ARRAY.sub(r"\1\2=$_", text)
        commands = self.commands_of(text)
        functions = {a or b for a, b in FUNCTION.findall(text)}
        args, env, before, touched = list(args), {}, cwd, []
        # (In a function `$1` is the function's.)
        params = not functions
        names = set(functions)
        # Whether a function of the call runs its arguments.
        if not any("$@" in c and (c[0] == "$@" or os.path.basename(c[0]) in RUNNERS)
                   for c in ([w for w in c if w not in BEFORE and w != LINK and not ASSIGN.fullmatch(w)] for c in commands)):
            functions = set()
        # What is around: "if", "case", "group" (one that a test chose) or
        # "plain" (a loop, other braces), and whether an `if` is still in
        # its condition.
        around, last = [], []
        # Whether a test chose this `&&`/`||` list's rest; whether what is
        # left may not run (`if ...; then ...; exit 0; fi`).
        chosen = left = False
        # What a substitution, and a function's body, leaves as it was.
        outside, body = [], None

        def key(name: str) -> str:
            return "x__" if name == "x" else name

        def forget_params() -> None:
            nonlocal params
            params = False
            for n in [n for n in env if n.isdigit()]:
                del env[n]

        for raw in commands:
            if time.monotonic() > self.until:
                return "", ""
            if raw == [OPEN]:
                outside.append((chosen, cwd, before, around))
                chosen, around = False, list(around)
                continue
            if raw == [CLOSE]:
                if outside:
                    chosen, cwd, before, around = outside.pop()
                continue
            if raw == [UNKNOWN]:
                # (A quoted string's substitution, a word of what follows.)
                continue
            linked = raw[:1] == [LINK]
            raw = raw[1:] if linked else raw
            chosen = chosen and linked
            while raw and raw[0] in BEFORE:
                word, raw = raw[0], raw[1:]
                if word == "if":
                    around.append(["if", True])
                elif word in ("while", "until"):
                    around.append(["plain", False])
                elif word == "{":
                    around.append(["group" if chosen else "plain", False])
                    if body is None and last and last[0] in names:
                        body = (len(around), cwd, before)
                elif word in ("then", "elif", "else") and around:
                    # (An `elif`'s condition runs perhaps, like a branch.)
                    around[-1][1] = False
                elif word in ("fi", "done", "}") and around:
                    # (After a group a test chose, the list may go on.)
                    if body and word == "}" and len(around) == body[0]:
                        (_, cwd, before), body = body, None
                    chosen = around.pop()[0] == "group"
            last = raw
            if raw[:1] == ["function"] and raw[2:3] == ["{"]:
                around.append(["plain", False])
                body = body or (len(around), cwd, before)
                raw = raw[3:]
            if raw[:1] == ["case"]:
                around.append(["case", False])
                continue
            if raw[:1] == ["esac"]:
                if around:
                    around.pop()
                continue
            branch = chosen or left or any(kind != "plain" and not cond for kind, cond in around)
            if raw and (raw[0] in TESTS or (len(raw) == 1 and VAR.fullmatch(raw[0]))):
                chosen = True
            # (A failure's exit, `exit 1`, says nothing of the usual run.)
            if branch and (raw in (["exit"], ["exit", "0"]) or (raw[:1] == ["exec"] and len(raw) > 1)):
                left = True
            if params:
                env.update((str(n), [a]) for n, a in enumerate(args, 1))
            if raw[:1] == ["shift"] or raw[:2] == ["set", "--"]:
                if around or branch or not params:
                    forget_params()
                    continue
                for n in range(1, len(args) + 1):
                    env.pop(str(n), None)
                step = int(raw[1]) if raw[1:2] and raw[1].isdigit() else 1
                args = args[step:] if raw[0] == "shift" else expand(raw[2:], env)[0]
                continue
            if raw[:1] in (["for"], ["select"]):
                around.append(["plain", False])
                values = [v for ws in expand(raw[3:], env) for v in ws] or [""]
                if raw[0] == "for" and raw[2:3] == ["in"] and len(values) <= 64 and all(len(v) <= MAX_VALUE for v in values):
                    env[key(raw[1])] = values
                elif len(raw) > 1:
                    env.pop(key(raw[1]), None)
                continue
            if raw[:1] and raw[0] in READS:
                for w in raw[1:]:
                    env.pop(key(w), None)
                continue
            # Assignments: a command of its own, or `export X=...`.
            declares = bool(raw) and raw[0] in DECLARE
            given = [w for w in raw[1:] if w[:1] not in ("-", "+")] if declares else raw
            if given and (declares or all(ASSIGN.fullmatch(w) for w in given)):
                for w in given:
                    m = ASSIGN.fullmatch(w)
                    if not m:
                        # (`export A` keeps its value, `local A` has none.)
                        if raw[0] != "export":
                            env.pop(key(w), None)
                        continue
                    name, plus, value = m.groups()
                    name = key(name)
                    values = [" ".join(ws) for ws in expand([value], env)]
                    if plus:
                        values = [a + b for a in env.get(name, [UNKNOWN]) for b in values]
                    # (Under a condition it may keep its old value.)
                    if (not branch and not (plus and around) and len(values) <= 64
                            and all(known(v) and len(v) <= MAX_VALUE for v in values)):
                        env[name] = values
                    else:
                        env.pop(name, None)
                continue
            if params and any(w in ("$@", "$*") for w in raw):
                raw = [x for w in raw for x in (args if w in ("$@", "$*") else [w])]
            for words in expand(raw, env):
                if words[:1] in (["cd"], ["pushd"], ["popd"]):
                    back = words[0] == "popd" or words[1:] == ["-"]
                    to = before if back else moved(cwd, words[-1] if words[1:] else "~")
                    # (Under a condition, either directory.)
                    cwd, before = (None if branch and to != cwd else to), cwd
                    continue
                kind, rest = what_runs(words, cwd, functions)
                if kind == "cargo" and not branch:
                    reason, checkout = refused(rest, cwd)
                    if reason:
                        return reason, checkout
                elif kind == "script" and not branch:
                    reason, checkout = self.script(cmd, rest, cwd, touched, depth)
                    if reason:
                        return reason, checkout
                elif words and not kind:
                    name = os.path.basename(words[0])
                    if name == "git" and not GIT_KEEPS.intersection(words):
                        # (Another commit's files, for all that is known.)
                        touched.append("*")
                    elif name not in LOOKING and name != "git" and (
                            name != "sed" or any(w.startswith(("-i", "--in-place")) for w in words)):
                        touched += words
        return "", ""

    def script(self, cmd: str, words: list, cwd: str, touched: list, depth: int) -> tuple:
        """The first refused call of the script `words[0]`, run with the
        arguments that follow."""
        path, args = words[0], words[1:]
        real, name = os.path.realpath(path), os.path.basename(path)
        # (One the call itself changes is not yet what will run.)
        written = re.search(r">\|?\s*['\"]?[^\s;&|<>'\"]*" + re.escape(name) + r"(?=[\s;&|'\")]|$)", cmd)
        if (depth >= MAX_DEPTH or real.endswith(ALLOWED_SCRIPT) or written
                or any(w == "*" or name in w for w in touched) or (real, cwd, *args) in self.seen or os.path.getsize(path) > MAX_BYTES):
            return "", ""
        self.seen.add((real, cwd, *args))
        with open(path, "rb") as f:
            text = f.read(MAX_BYTES).decode("utf-8", "replace")
        text = re.sub(r"\$\(dirname (?:--\s+)?[\"']?(?:\$0|\$\{?BASH_SOURCE(?:\[0\]\})?)[\"']?\)",
                      lambda m: os.path.dirname(os.path.abspath(path)), text)
        # (`ROOT=$(cd "$(dirname "$0")/.." && pwd)`.)
        text = re.sub(r"\$\(cd (?:--\s+)?[\"']?(/[^\s\"'$()]*)[\"']?\s*(?:>\s*/dev/null\s*)?&&\s*pwd(?: -P)?\)",
                      lambda m: os.path.normpath(m.group(1)), text)
        reason, checkout = self.find(text, cwd, args, depth + 1)
        if reason and " (in " not in reason:
            reason += f" (in {name})"
        return reason, checkout
