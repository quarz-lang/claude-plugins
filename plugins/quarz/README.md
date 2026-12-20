# quarz

One skill, `write-quarz`, for writing programs in
[Quarz](https://quarz.dev). It loads when Claude writes or changes a
`.qz` file. It gives:

- the Ruby habits the checker refuses, each with the Quarz form;
- shapes to start from (a class, `data`, `enum`, `T?`, a hash count);
- the loop: `quarz check`, `quarz run`, `quarz doc`.

Its `reference/` files are read on demand:

- `errors.md`: frequent checker errors and their fixes;
- `concurrency.md`: tasks, scopes, channels, `Atom` and Shareable;
- `stdlib.md`: the libraries, tests and cogs.

It is written for **Quarz 0.1.0**, and its links point at the `v0.1.0`
documents. It names only public material.

Unlike this marketplace's other plugins, it is for anyone writing Quarz,
in their own repository. To use it:

```
/plugin marketplace add quarz-lang/claude-plugins
/plugin install quarz@quarz-lang
```

## Evaluation

The pull request that added the plugin, quarz-lang/claude-plugins#11 (for #10),
compares six small programs written with and without the skill: the
checker errors and the fix rounds.
