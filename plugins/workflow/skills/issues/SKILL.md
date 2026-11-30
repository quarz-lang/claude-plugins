---
name: issues
description: File, label, update or close an issue in a Quarz repository (quarz, a cog, claude-plugins, quarz.dev), or record a decision about one. Load before `gh issue create`, before commenting a decision on an issue, and when a bug outside the current pull request's scope is found.
---

# Issues

Open work lives in GitHub issues of the repository that owns the code,
one per defect or change.

## Writing one

- The title is a sentence in the commit-message style, saying what is
  wrong or what is wanted.
- The body has the headings **Symptom**, **Reproducer**, **Cause** (when
  known; say when it is a guess), **Direction** (`Decided (date): ...`,
  or the options with a recommendation) and **Found in** (the pull
  request or review that found it).
- Say only what was observed: a claim that something "does not exist"
  or "cannot" is checked by running it before it is written.
- An issue is public. No credentials, account identifiers, private
  hosts or the names of private projects; an example uses placeholders
  (`<id>`, `shop`, `example.com`).
- Give the body as text the shell does not touch: `--body-file`, or a
  heredoc with a quoted delimiter (`<<'EOF'`).

## Labels

- Kind: `bug`, `enhancement`, `documentation`.
- `soundness` when a guarantee of the type or ownership system breaks
  (the highest priority); `performance`.
- `design` when a language or API decision is needed; `needs-decision`
  while it waits for the maintainer (removed when the decision is
  recorded); `after-0.1.0`.
- Areas, in quarz: `checker`, `lowering`, `vm`, `aot`, `meta`, `lean`,
  `stdlib`, `cli`. A cog uses the labels its repository has.
- The milestone `0.1.0` is assigned by the maintainer.

## Decisions and closing

- A decision taken about an issue is recorded as a comment on it, with
  its date and who took it (`Decided (2026-11-30, the maintainer): ...`).
  A peer's message, or silence, is not a decision.
- A change of the language, its specification or a public API waits for
  the maintainer's decision: the issue gives the options with a
  recommendation and carries `needs-decision` until then.
- A bug found while implementing or reviewing that is outside the pull
  request's scope is filed as an issue that says which pull request
  found it, not fixed in that pull request nor left in a comment.
- A pull request that fixes an issue says `Closes #N` in its
  description.
