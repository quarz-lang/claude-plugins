# cog

One skill, `new-cog`: the steps to create a Quarz cog, from the empty
repository the maintainer made to the cog's first real pull request,
with the skeleton's files as templates
(`skills/new-cog/templates/`: `Cog.toml`, the CI and docs workflows,
`.claude/settings.json`, `CLAUDE.md`, `README.md`, `LICENSE`,
`.gitignore`, `.gitattributes`).

It exists because each new cog was started by copying another's files,
and carried over what did not belong (a hand-written version constant,
twice). The templates hold only what every cog needs, with `{{...}}`
for what differs.

Named in the settings of the repository cogs are created from
(Quarz's), and installed on each machine (`/plugin install
cog@quarz-lang`; the repository's README has the steps):

```json
{ "enabledPlugins": { "cog@quarz-lang": true } }
```

`check-templates.py` checks that the templates keep their placeholders
and hold no cog's own name; CI runs it.
