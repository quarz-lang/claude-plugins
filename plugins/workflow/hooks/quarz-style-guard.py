#!/usr/bin/env python3
"""PreToolUse guard for Write, Edit and MultiEdit (the workflow plugin).

Refuses two forms a Quarz source file (`.qz`) should not gain, which
habit (Ruby, Crystal, and code that had them) kept bringing back:
1. `-> Void` as the return type of a `def` with a body: a method without
   a return type returns Void (Quarz docs/01 §2). Abstract and native
   methods, and one-line `def f -> Void = expr`, need a return type and
   keep it; a procedure type (`&: (T) -> Void`) is not a return type.
2. A line holding only `nil` just before the `end` of a method returning
   Void (no return type, or `-> Void`): the body's value is discarded.

Only what the call adds counts: an edit whose new text holds no more of
either form than its old text (or, for Write, than the file on disk)
passes, so code that still has them can be edited. A test input that
pins the explicit form is left alone: a path under `tests/fixtures/` or
`test/fixtures/`. Anything else passes, and so does anything the hook
cannot read: it is a guard against slips.
"""
import json
import os
import re
import sys

MODS = r"(?:(?:private|protected|public|override|static)\s+)*"
# A `def` line whose return type is `Void` and whose body follows (a
# one-line `def f -> Void = expr` has an `=` after the type).
VOID_DEF = re.compile(r"^\s*" + MODS + r"def\s.*->\s*Void\s*$")
NATIVE_OR_ABSTRACT = re.compile(r"\b(native|abstract)\b\s+(?:\w+\s+)*def\b")
ANY_DEF = re.compile(r"^(\s*)" + MODS + r"def\s(.*)$")
# Test inputs that pin a form: a cog's or an app's fixtures, and the
# inputs of quarz's own test binaries and its formal translation.
EXEMPT = ("tests/fixtures/", "test/fixtures/", "crates/quarz-cli/tests/", "formal/")


def outside_groups(text: str) -> str:
    """`text` without what its parentheses and brackets hold."""
    out, depth = [], 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def void_defs(text: str) -> int:
    """How many `def` lines with a body declare `-> Void`."""
    n = 0
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            continue
        if VOID_DEF.match(line) and not NATIVE_OR_ABSTRACT.search(line):
            n += 1
    return n


def trailing_nils(text: str) -> int:
    """How many methods returning Void (no return type) end their body
    with a line holding only `nil`, as far as `text` shows them. The body
    is the lines indented as its first one (an edit's text may begin
    after the `def` line's own indentation); it ends at a line indented
    less, the method's `end` when that line is `end` (a method-level
    `rescue`, `ensure` or `else` at that indentation is still the body)."""
    lines = text.split("\n")
    n = 0
    indent_of = lambda s: len(s) - len(s.lstrip())
    for i, line in enumerate(lines):
        m = ANY_DEF.match(line)
        if not m or line.lstrip().startswith("#"):
            continue
        head = outside_groups(m.group(2))
        # (Void: no return type, or `-> Void` itself; not a one-line body.)
        if "=" in head or ("->" in head and not re.search(r"->\s*Void\s*$", head)):
            continue
        body = [j for j in range(i + 1, len(lines)) if lines[j].strip()]
        if not body:
            continue
        inner = indent_of(lines[body[0]])
        if inner <= indent_of(line) and i > 0:
            continue
        last = None
        for j in body:
            if indent_of(lines[j]) >= inner:
                last = j
                continue
            word = lines[j].strip().split(" ")[0]
            if word in ("rescue", "ensure", "else"):
                # (A clause's own lines follow: what counts is the line
                # before the method's `end`.)
                last = j
                continue
            if word == "end" and last is not None and lines[last].strip() == "nil" \
                    and indent_of(lines[last]) == inner:
                n += 1
            break
    return n


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    sys.exit(0)


def pairs(tool: str, inp: dict, path: str):
    """(old text, new text) of what the call writes."""
    if tool == "Write":
        try:
            with open(path) as f:
                old = f.read()
        except OSError:
            old = ""
        yield old, inp.get("content") or ""
    elif tool == "Edit":
        yield inp.get("old_string") or "", inp.get("new_string") or ""
    elif tool == "MultiEdit":
        for e in inp.get("edits") or []:
            if isinstance(e, dict):
                yield e.get("old_string") or "", e.get("new_string") or ""


def check(data: dict) -> None:
    tool = data.get("tool_name")
    inp = data.get("tool_input") or {}
    path = inp.get("file_path") or ""
    if tool not in ("Write", "Edit", "MultiEdit") or not path.endswith(".qz"):
        return
    if any(x in path.replace(os.sep, "/") for x in EXEMPT):
        return
    added_void = added_nil = 0
    for old, new in pairs(tool, inp, path):
        added_void += max(0, void_defs(new) - void_defs(old))
        added_nil += max(0, trailing_nils(new) - trailing_nils(old))
    reasons = []
    if added_void:
        reasons.append(
            "a method without a return type returns Void: write `def name(args)` "
            "with no `-> Void` (abstract and native methods and one-line "
            "`def f -> Void = expr` keep theirs)"
        )
    if added_nil:
        reasons.append(
            "a method returning Void discards its body's value: drop the "
            "`nil` line before its `end`"
        )
    if reasons:
        deny(
            "Quarz style: " + "; ".join(reasons) + ". A test input that pins "
            "the explicit form goes under tests/fixtures/ or test/fixtures/."
        )


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if isinstance(data, dict):
            check(data)
    except SystemExit:
        raise
    except BaseException:
        return


if __name__ == "__main__":
    main()
