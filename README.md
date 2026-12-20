# claude-plugins

Claude Code plugins for working on the [Quarz](https://quarz.dev)
repositories (quarz, pg, rotor, bezel, divider, aws), as a marketplace
named `quarz-lang`.

| Plugin | What it does |
| --- | --- |
| [long-jobs](plugins/long-jobs) | Run or wait for long commands (cargo test, builds, CI) without losing their result; a hook refuses the recurring mistakes |
| [cog](plugins/cog) | Create a new cog: the steps from an empty repository to its first real pull request, with the skeleton's files as templates |
| [workflow](plugins/workflow) | Commits, pull requests and issues: the rules every repository shares as two skills (`pull-requests`, `issues`), and a hook that refuses `git add -A`, a pull request not opened as a draft, a session URL in a commit or description, and a heredoc the shell would run |
| [quarz](plugins/quarz) | Write Quarz programs, in any repository: the Ruby (and Crystal) habits the checker refuses with their Quarz forms, frequent errors, concurrency and the standard library, for Quarz 0.1.0 (`/plugin install quarz@quarz-lang`) |

A repository names the plugins it wants in its `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "quarz-lang": { "source": { "source": "github", "repo": "quarz-lang/claude-plugins" } }
  },
  "enabledPlugins": {
    "long-jobs@quarz-lang": true,
    "cog@quarz-lang": true,
    "workflow@quarz-lang": true
  }
}
```

On the machine these plugins were first used on, that alone did not
load them (2026-11-30): its copy of the marketplace predated two of the
three, and a session started afresh loaded only the plugins that had
been installed, not the others the settings named — without a word.
Whether a machine that has never seen the marketplace is offered the
install when a repository is opened was not observed. So, on each
machine, the user makes sure once, in Claude Code:

1. the machine's copy of the marketplace is current (`/plugin`, the
   `quarz-lang` marketplace: update it), and again whenever a plugin is
   added to this repository;
2. each plugin is installed:

   ```
   /plugin install workflow@quarz-lang
   /plugin install long-jobs@quarz-lang
   /plugin install cog@quarz-lang
   ```

3. a session that was already running loads them with
   `/reload-plugins` (a session started afterwards needs nothing).

To see that it took: the skills are in the session's list as
`workflow:pull-requests`, `workflow:issues`, `long-jobs:long-jobs` and
`cog:new-cog`, and in a scratch directory `git add -A` is refused by
the workflow hook, `pgrep -f name` by the long-jobs one. Three sessions
were checked this way after the steps above.
