# workflow

The rules every Quarz repository shares about commits, pull requests
and issues, kept in one place instead of in each `CLAUDE.md`.

- The `pull-requests` skill: commits, opening a draft, the description,
  the review by an agent other than the author, what the author sends a
  reviewing session, leaving draft, and the cleanup after a merge.
- The `issues` skill: an issue's title and headings, the labels, how a
  decision is recorded.
- A `PreToolUse` hook on Bash (`hooks/workflow-guard.py`) that refuses:
  - `git add -A`, `--all`, a pathspec naming the whole tree (`.`, `./`,
    `*`, `:/`, `..`) and `git commit -a` (stage by explicit path; a dry
    run, `git add -n .`, passes);
  - a `Claude-Session:` line or a Claude session URL in the message of
    a `git commit` or the title or body of a `gh pr create` (`gh pr
    new`), given as an argument (a `--trailer` too) or in the file it
    names; when the text comes from a file, standard input, a variable
    or a command substitution, the whole call is searched as well;
  - `gh pr create` without `--draft`;
  - a heredoc with an unquoted delimiter whose body holds a backquote
    or `$(`, in a call that runs `gh` or `git commit`;
  - in a checkout of quarz, the tests its CI runs
    (`hooks/cargotests.py`): `cargo test` or `cargo nextest run` with no
    `-p` and no `--test`, `-p quarz-cli` with no `--test`, and `--test
    build` or `--test std` with no test's name. A call that runs no
    integration test (`--lib`, `--bin quarz`, `--doc`, `--no-run`) and
    `tools/local-checks.sh` pass.

  It tells the code that runs from quoted text, comments and heredoc
  bodies with the long-jobs guard's scanner (`hooks/shellscan.py`),
  splits it into commands and reads each one's options by their shapes
  (`-m "-a"` is a message, `-Bdev` a base), so the text of a message
  does not count; a command is found after a reserved word (`then`,
  `do`, `{`, `!`) and behind a command that runs it (`xargs`,
  `timeout`, `taskset`, `flock`, ...), and a `git` or `gh` that is
  another command's argument (`find . -name gh`) is not one. It lets
  through whatever it cannot read: it is a guard against slips, not
  against someone working around it (`gh api`, `eval`, `ssh`, an alias,
  a script file are not looked into, but for the last rule).

  For the last rule it reads more: a variable the call assigns or a
  `for` goes over, a helper function of the call, and the shell script a
  command runs (`bash FILE`, `./FILE`, `source FILE`), with its
  arguments. What the text does not show passes. Not seen, among others:
  a script the same call writes or changes, one fed on standard input or
  in another language; a value from the environment, a substitution, an
  array or a function's arguments; what a branch of an `if` or a `case`
  runs or assigns, and the same after `[ ... ] &&` (a `cargo test` in an
  `if`'s own condition is seen), nor what follows an `exit 0` or an
  `exec` in one; the directory after a `cd` to such a value; `make`,
  `eval`, `cargo watch -x test`, an alias; a test binary run by its path
  (`target/debug/deps/std-...`); a name that matches many tests; and
  what is beyond 200 kB of text (the command and its scripts) or 3
  seconds. A `cd` in a subshell `(...)` counts for what follows it too,
  so that a call after it can be read in the wrong directory.

- A `PreToolUse` hook on Write, Edit and MultiEdit
  (`hooks/quarz-style-guard.py`) that refuses what a call would add to a
  Quarz source file (`.qz`):
  - `-> Void` as the return type of a `def` with a body, on its line or
    on the last line of a signature over several lines: a method
    without a return type returns Void (abstract and native methods and
    a one-line `def f -> Void = expr` need one and keep it; a procedure
    type, `&: (T) -> Void` or a method returning one,
    `-> (Int) -> Void`, is not this);
  - a line holding only `nil` just before the `end` of a method that
    returns Void (a setter, `def x=(v)`, included).

  Only what the call adds counts (an edit of code that still has them
  passes); lines inside a heredoc are text; test inputs that pin the
  explicit form are left alone: paths under `tests/fixtures/`,
  `test/fixtures/`, quarz's `crates/quarz-cli/tests/` and `formal/`. A
  file on disk it cannot read lets the call through. Not seen: a file
  written through Bash (`cat > a.qz`), `-> Void` followed by a comment
  on its line, an edit that adds `-> Void` to a signature without its
  `def` in the edit's text, and a `nil` whose method's `def` is not in
  the edit's text.

```sh
python3 plugins/workflow/hooks/workflow-guard-test.py
python3 plugins/workflow/hooks/quarz-style-guard-test.py
python3 plugins/check-shared.py
```

A repository names it with `"workflow@quarz-lang": true` under
`enabledPlugins` in its `.claude/settings.json`, and its `CLAUDE.md`
says when to load the two skills. It is installed on each machine
(`/plugin install workflow@quarz-lang`; the repository's README has
the steps).
