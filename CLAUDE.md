# Working on claude-plugins

The Claude Code plugins of the Quarz repositories: a marketplace
(`.claude-plugin/marketplace.json`) and one directory per plugin under
`plugins/`. Code, comments, commit messages and the docs are in English.

## Before committing

```sh
python3 plugins/long-jobs/hooks/long-jobs-guard-test.py
python3 plugins/cog/check-templates.py
python3 plugins/workflow/hooks/workflow-guard-test.py
python3 plugins/check-shared.py
```

- A change to a hook adds a case to its test.
- The shell scanner is one text in two files (a plugin cannot import
  another's): change it in `long-jobs-guard.py`, copy it to
  `plugins/workflow/hooks/shellscan.py`; `check-shared.py` refuses a
  difference.
- A template added to or removed from the `new-cog` skill is listed in
  `SKILL.md` and in `check-templates.py`.
- Stage files by explicit path. Never print secrets (tokens).
- Do not put a `Claude-Session:` line in commit messages, nor a Claude
  session URL in pull request descriptions.
- Installing a plugin on a machine is the user's step (`/plugin
  install <name>@quarz-lang`, the README): a session does not change
  `~/.claude`. A repository's settings name the plugins; they do not
  install them.

## Pull requests and issues

The `pull-requests` and `issues` skills of this repository's own
`workflow` plugin (`plugins/workflow/skills/`): read them as files here
when the plugin is not enabled in the session. In short: work on a
branch, open a draft pull request with the first commit, have the
branch's diff reviewed by an agent other than its author before it
leaves draft, fix what the review finds that needs no decision, and say
in the description what was verified.
