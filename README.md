# claude-plugins

Claude Code plugins for working on the [Quarz](https://quarz.dev)
repositories (quarz, pg, rotor, bezel, divider, aws), as a marketplace
named `quarz-lang`.

| Plugin | What it does |
| --- | --- |
| [long-jobs](plugins/long-jobs) | Run or wait for long commands (cargo test, builds, CI) without losing their result; a hook refuses the recurring mistakes |
| [cog](plugins/cog) | Create a new cog: the steps from an empty repository to its first real pull request, with the skeleton's files as templates |
| [workflow](plugins/workflow) | Commits, pull requests and issues: the rules every repository shares as two skills (`pull-requests`, `issues`), and a hook that refuses `git add -A`, a pull request not opened as a draft, a session URL in a commit or description, and a heredoc the shell would run |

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

That alone does not load them. On each machine, once, the user
installs each plugin, in Claude Code:

```
/plugin install workflow@quarz-lang
/plugin install long-jobs@quarz-lang
/plugin install cog@quarz-lang
/reload-plugins
```

- A session started before the install runs `/reload-plugins` (or is
  restarted); a new session loads what is installed.
- A plugin added to this repository later is installed the same way: a
  machine's copy of the marketplace does not follow the repository by
  itself (`/plugin` updates it).
- To see that it took: the skills are in the session's list as
  `workflow:pull-requests`, `workflow:issues`, `long-jobs:long-jobs`
  and `cog:new-cog`, and in a scratch directory `git add -A` is refused
  by the workflow hook, `pgrep -f name` by the long-jobs one.

Found on 2026-11-30: with the settings alone, a machine whose
marketplace copy predated a plugin loaded neither its skills nor its
hook, in any session, without a word.
