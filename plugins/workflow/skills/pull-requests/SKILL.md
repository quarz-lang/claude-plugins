---
name: pull-requests
description: Commit, push, open, describe, review, update or clean up after a pull request in a Quarz repository (quarz, a cog, claude-plugins, quarz.dev). Load before the first commit of a branch, before `gh pr create`, before asking for or doing a review, before marking a pull request ready, and when one was merged or closed.
---

# Commits and pull requests

The rules every Quarz repository shares. A repository's `CLAUDE.md`
(or a skill it names: quarz's `local-checks`) says which local checks
its changes run; this skill says the rest. A hook of this plugin refuses
four mistakes outright (marked **hook**).

## 1. Commits

- Commit and push at good stopping points, on a branch (never on main).
- Stage files by explicit path. **Hook:** `git add -A`, `--all`, a
  pathspec that names the whole tree (`.`, `./`, `*`) and
  `git commit -a` are refused.
- The message says what changed and why, with measured numbers for
  performance work.
- No `Claude-Session:` line in a commit message, and no Claude session
  URL (`https://claude.ai/code/session_...`) in a pull request's
  description (**hook**). Leave the ones already there as they are.
- Never print secrets (tokens, credentials). Leave credential commands
  to the user (`! command`) unless they ask.

## 2. Opening one

- Open a **draft** pull request as soon as the branch has its first
  commit, while the local checks run: CI then runs in parallel with
  them. **Hook:** `gh pr create` without `--draft` is refused, for
  every pull request, a one-line one too.
- Give the title and body as text the shell does not touch:
  `--body-file` with a file, or a heredoc with a quoted delimiter
  (`<<'EOF'`). **Hook:** an unquoted heredoc whose body holds a
  backquote or `$(` is refused in a call that runs `gh` or
  `git commit` (a description's `` `cargo test` `` once ran the suite).
- The title is a sentence in the commit-message style; a squash merge
  takes it as the commit's subject, so retitle it when what the pull
  request does changes.
- The description says what was verified (which checks, with their
  counts), which case of the repository's local checks the change was,
  which review it had, and `Closes #N` for an issue it fixes.
- It says whether a public signature or behaviour changed; when one
  did, the dependants' tests are run too (for a cog: the cogs that
  require it, and bezel's `cli/` with its generated application).
- To change a body later, fetch it through `gh api` and a JSON tool,
  not `gh pr view -q .body`: the latter decodes `\uXXXX` and the body
  comes back altered.

## 3. Review

- Before the pull request leaves draft (commits on a draft are fine
  without it), the branch's diff is reviewed by an agent other than its
  author: a fresh subagent, or another session that reviews the pull
  request (the one that merges it). Either reads the diff, not the
  author's conclusions, against the repository's review checklist when
  it has one (`.claude/review-checklist.md`), for correctness bugs. One
  such review is enough; the pull request says which it was.
- Fix the findings that need no decision from the user (amend, rebase or
  add commits while the pull request is a draft). Keep the ones that do
  (a change of the language or its specification, a public API, a
  trade-off, more scope) and go on with the work; when all of it is
  done, ask the user about them together.
- When two review rounds of one pull request have each found a
  soundness hole, stop patching: report the holes and the options
  (narrow the scope, refuse the form with a compile error, split the
  pull request) to the user before the next change.
- A bug found while implementing or reviewing that is outside the pull
  request's scope is filed as an issue (the `issues` skill), not fixed
  in that pull request nor left in a comment.

## 4. When another session reviews the pull request

Where the review is another session's (not a subagent's of the author),
the author gives it what it needs to review, and later merge, the exact
commit:

- Send the review request when the draft opens, in parallel with CI,
  not after it. Before sending: `gh pr view N --json mergeable` says
  `MERGEABLE`, and a CI run exists for the head.
- Give the full head commit, pasted from a command's output, never
  typed. After any push, say the new head first, before looking at its
  CI.
- Then follow the CI run to its end and report it unasked, a failure
  first.

Who marks a pull request ready and who merges it is an arrangement
between the sessions at work, not a rule of the repositories: it is in
their own notes.

## 5. Leaving draft, and after

- A pull request leaves draft only when the review of the branch's diff
  and the local checks that apply have passed. From then on every
  change, added or rewritten, is reviewed before it is pushed.
- Force-pushing after the review or the local checks changed the
  commits is fine at any stage (amend or rebase as needed, onto main
  too): the merge names the head commit it was approved on.
- A rebase onto main that applied without conflicts needs no local
  rerun of the full suite: CI runs it on the new head. Rerun the
  affected tests locally when
  the rebase resolved a conflict or main changed a path the branch
  touches.
- CI must be green before the pull request leaves draft.

## 6. When it is merged or closed

Remove what it left behind at once: its `git worktree`
(`git worktree remove`, then `git worktree prune`), that worktree's
build directory, its local branch, and the scratch directories of its
reviews and probes; a remote branch whose pull request merged is
deleted too (GitHub does it when the repository's "Automatically delete
head branches" is on). A build directory is several gigabytes: do not
keep one per finished branch. Leave other sessions' worktrees and
directories alone.
