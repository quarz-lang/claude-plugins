# workflow

The rules every Quarz repository shares about commits, pull requests
and issues, kept in one place instead of in each `CLAUDE.md`.

- The `pull-requests` skill: commits, opening a draft, the description,
  the review by an agent other than the author, what the author sends a
  reviewing session, leaving draft, and the cleanup after a merge.
- The `issues` skill: an issue's title and headings, the labels, how a
  decision is recorded.
- A `PreToolUse` hook on Bash (`hooks/workflow-guard.py`) that refuses:
  - `git add -A`, `--all`, `.` and `git commit -a` (stage by explicit
    path);
  - a `Claude-Session:` line or a Claude session URL in the message of
    a `git commit` or the text of a `gh pr create`, given in the
    command or in the file it names;
  - `gh pr create` without `--draft`;
  - a heredoc with an unquoted delimiter whose body holds a backquote
    or `$(`, in a call that runs `gh` or `git commit`.

  It reads the command as the shell does (`hooks/shellscan.py`, the
  scanner of the long-jobs guard), so the text of a message or a
  comment does not count, and lets through whatever it cannot parse.

```sh
python3 plugins/workflow/hooks/workflow-guard-test.py
python3 plugins/check-shared.py
```

A repository enables it with `"workflow@quarz-lang": true` under
`enabledPlugins` in its `.claude/settings.json`, and its `CLAUDE.md`
says when to load the two skills.
