"""Finds the `cargo test` calls that quarz leaves to its CI, for the
workflow plugin's guard (`workflow-guard.py`).

In a checkout of quarz (a directory with `crates/quarz-cli/Cargo.toml`),
three forms of `cargo test` and `cargo nextest run` are found:
1. no package and no test binary named: the full suite;
2. the package `quarz-cli` with no test binary named: all of its
   binaries (its unit tests alone, `--bin quarz`, are not this);
3. `--test build` or `--test std` with no test's name: every fixture and
   every std test, compiled.

The command is followed as far as its text shows what runs: behind the
commands that run another (`timeout`, `taskset`, ...), in a variable the
call assigns or a `for` goes over, and in the shell script a command
runs. What cannot be known (a variable from the environment, a
substitution's output) counts as something else than these forms.
"""
import fnmatch
import itertools
import os
import re

UNKNOWN = "\x01"
SHELLS = {"bash", "sh", "zsh", "dash", "source", "."}
# Reserved words and the like before a command's name.
BEFORE = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}",
          "fi", "done", "coproc"}
DECLARE = {"export", "local", "readonly", "declare", "typeset"}
# Commands that run the command given after their own arguments.
RUNNERS = {"env", "command", "exec", "nohup", "sudo", "doas", "xargs", "nice", "ionice",
           "timeout", "taskset", "flock", "stdbuf", "setsid", "chrt", "numactl", "watch",
           "time", "perf", "strace", "valgrind", "rustup", "unbuffer", "systemd-run"}
ASSIGN = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
VAR = re.compile(r"\$(\w+)")
# The script that is the way to run these tests, whatever it holds.
ALLOWED_SCRIPT = "tools/local-checks.sh"
WHOLE = ("build", "std")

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


def checkout_of(path: str) -> str:
    """The checkout of quarz `path` is in, or ''."""
    path = os.path.realpath(path)
    while True:
        if os.path.isfile(os.path.join(path, "crates/quarz-cli/Cargo.toml")):
            return path
        up = os.path.dirname(path)
        if up == path:
            return ""
        path = up


def expand(words: list, env: dict) -> list:
    """The words with the call's own variables given their values: one
    list for each value of a `for` variable (at most 64 lists)."""
    names = []
    for w in words:
        names += [n for n in VAR.findall(w) if n in env and n not in names]
    found = []
    for values in itertools.islice(itertools.product(*(env[n] for n in names)), 64):
        now, out = dict(zip(names, values)), []
        for w in words:
            new = VAR.sub(lambda m: now.get(m.group(1), m.group(0)), w)
            # (A variable alone is taken as unquoted: its value is split.)
            out += new.split() if new != w and VAR.fullmatch(w) else [new]
        found.append(out)
    return found


def shell_script(path: str, cwd: str, named: bool) -> str:
    """The path of the shell script a word names, or ''. (`named`: given
    to a shell; else its first line must name one.)"""
    if UNKNOWN in path or "$" in path or "\0" in path:
        return ""
    path = os.path.join(cwd, os.path.expanduser(path))
    if not os.path.isfile(path):
        return ""
    if not named:
        with open(path, "rb") as f:
            if not re.match(rb"#!.*\b(?:ba|z|da)?sh\b", f.readline(200)):
                return ""
    return path


def what_runs(words: list, cwd: str) -> tuple:
    """What a command runs: ("cargo", its arguments), ("script", [path,
    arguments...]) or ("", [])."""
    k = 0
    while k < len(words) and (words[k] in BEFORE or ASSIGN.fullmatch(words[k])):
        k += 1
    if k >= len(words):
        return "", []
    name = os.path.basename(words[k])
    # (`command -v cargo` runs nothing. A variable of unknown value may
    # hold a runner: `$PIN cargo test`.)
    if name in RUNNERS or words[k].startswith("$"):
        if words[k + 1:k + 2] in (["-v"], ["-V"]):
            return "", []
        rest = range(k + 1, len(words))
    else:
        rest = [k]
    for j in rest:
        w = words[j]
        name = os.path.basename(w)
        if name == "cargo":
            return "cargo", words[j + 1:]
        if name in SHELLS:
            i = j + 1
            while i < len(words) and words[i][:1] in ("-", "+"):
                if re.fullmatch(r"-\w*c\w*", words[i]):
                    # (`-c`: its script was read as commands.)
                    return "", []
                i += 2 if words[i] in ("-o", "+o", "-O", "+O") else 1
            path = shell_script(words[i], cwd, True) if i < len(words) else ""
            return ("script", [path] + words[i + 1:]) if path else ("", [])
        path = shell_script(w, cwd, False) if "/" in w else ""
        if path:
            return "script", [path] + words[j + 1:]
    return "", []


def refused(args: list, cwd: str) -> str:
    """Which of the three forms a cargo call is (its arguments), as a
    phrase, or ''."""
    k = 0
    while k < len(args) and args[k][:1] in ("-", "+"):
        if args[k] == "-C" and k + 1 < len(args):
            cwd = os.path.join(cwd, args[k + 1])
        k += 2 if args[k] in GLOBAL_VALUE else 1
    sub, args = args[k:k + 1], args[k + 1:]
    nextest = sub == ["nextest"]
    if nextest:
        if args[:1] not in (["run"], ["r"]):
            return ""
        args = args[1:]
    elif sub not in (["test"], ["t"]):
        return ""

    given, flags, names, k = {}, set(), [], 0
    harness = args[args.index("--") + 1:] if "--" in args else []
    args = args[:args.index("--")] if "--" in args else args
    while k < len(args):
        w = args[k]
        k += 1
        name, eq, value = w.partition("=")
        if len(w) > 2 and w[0] == "-" and w[1] in SHORT_VALUE:
            name, eq, value = w[:2], "=", w[2:].lstrip("=")
        if name in LONG_VALUE or (len(name) == 2 and name[0] == "-" and name[1] in SHORT_VALUE):
            if not eq:
                value = args[k] if k < len(args) else ""
                k += 1
            given.setdefault({"-p": "--package"}.get(name, name), []).append(value)
        elif w.startswith("-"):
            flags.add(w)
        else:
            names.append(w)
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
        return ""
    if "--manifest-path" in given:
        cwd = os.path.join(cwd, os.path.dirname(os.path.expanduser(given["--manifest-path"][-1])))
    if not checkout_of(cwd):
        return ""

    call = "cargo nextest run" if nextest else "cargo test"
    packages, tests = given.get("--package", []), given.get("--test", [])
    if flags & {"--workspace", "--all"}:
        packages = []
    # (`quarz-cli@0.1.0`, `path+file:...#quarz-cli`, `quarz-*`.)
    of_cli = not packages or any(
        fnmatch.fnmatchcase("quarz-cli", re.split(r"[@:]", p.split("#")[-1])[0]) for p in packages)
    if not of_cli:
        return ""
    every = bool(flags & {"--tests", "--all-targets"})
    if every or not tests:
        if not packages:
            return f"`{call}` with no `-p` and no `--test` runs the full suite"
        if not every and (given.get("--bin") or flags & {"--bins", "--lib", "--doc"}):
            return ""
        return f"`{call} -p quarz-cli` with no `--test` runs every one of its test binaries"
    whole = [b for b in WHOLE if any(fnmatch.fnmatchcase(b, t) for t in tests)]
    if whole and not names:
        return f"`{call} --test {whole[0]}` with no test's name runs the whole binary"
    return ""


def find(cmd: str, cwd: str, commands_of, args: list = (), depth: int = 0) -> str:
    """The first refused call `cmd` makes, as a phrase, or ''.
    (`commands_of`: a command's text as its commands, each its words;
    `args`: the arguments of the script `cmd` is the text of.)"""
    # (`${X}` as `$X`: the scanner keeps the name of the latter only.)
    text = re.sub(r"(?<!\\)\$\{(\w+)\}", r"$\1", cmd)
    env = {str(n): [a] for n, a in enumerate(args, 1)}
    for raw in commands_of(text):
        while raw and raw[0] in BEFORE:
            raw = raw[1:]
        if raw[:1] == ["for"] and raw[2:3] == ["in"]:
            env[raw[1]] = [v for ws in expand(raw[3:], env) for v in ws] or [""]
            continue
        # Assignments: a command of its own, or `export X=...`.
        given = raw[1:] if raw[:1] and raw[0] in DECLARE else raw
        if given and all(ASSIGN.fullmatch(w) or w == UNKNOWN for w in given):
            for n, w in enumerate(given):
                m = ASSIGN.fullmatch(w)
                if not m:
                    continue
                value = [" ".join(ws) for ws in expand([m.group(2)], env)]
                if UNKNOWN in w or given[n + 1:n + 2] == [UNKNOWN]:
                    env.pop(m.group(1), None)
                else:
                    env[m.group(1)] = value
            continue
        if any(w in ("$@", "$*") for w in raw):
            raw = [x for w in raw for x in (args if w in ("$@", "$*") else [w])]
        for words in expand(raw, env):
            if words[:1] in (["cd"], ["pushd"]) and len(words) > 1:
                # (One that is not there, or not known, changes nothing.)
                to = os.path.join(cwd, os.path.expanduser(words[-1]))
                if UNKNOWN not in to and os.path.isdir(to):
                    cwd = to
                continue
            kind, rest = what_runs(words, cwd)
            if kind == "cargo":
                reason = refused(rest, cwd)
                if reason:
                    return reason
            elif kind == "script" and depth < 4 and not os.path.realpath(rest[0]).endswith("/" + ALLOWED_SCRIPT):
                with open(rest[0], "rb") as f:
                    inner = f.read(500_000).decode("utf-8", "replace")
                reason = find(inner, cwd, commands_of, rest[1:], depth + 1)
                if reason:
                    return f"{reason} (in {os.path.basename(rest[0])})" if " (in " not in reason else reason
    return ""
