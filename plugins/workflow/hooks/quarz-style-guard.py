#!/usr/bin/env python3
"""PreToolUse guard for Write, Edit and MultiEdit (the workflow plugin).

Refuses two forms a Quarz source file (`.qz`) should not gain, which
habit (Ruby, Crystal, and code that had them) kept bringing back:
1. `-> Void` as the return type of a `def` with a body: a method without
   a return type returns Void (Quarz docs/01 §2). Abstract and native
   methods, and one-line `def f -> Void = expr`, need a return type and
   keep it; a procedure type (`&: (T) -> Void`, or a method returning
   one, `-> (Int) -> Void`) is not this.
2. A line holding only `nil` just before the `end` of a method returning
   Void (no return type, or `-> Void`): the body's value is discarded.

Only what the call adds counts: an edit whose new text holds no more of
either form than its old text (or, for Write, than the file on disk)
passes, so code that still has them can be edited. Lines inside a
heredoc are text, not code. Test inputs that pin the explicit form are
left alone: paths under `tests/fixtures/`, `test/fixtures/`, quarz's
`crates/quarz-cli/tests/` and `formal/`. Anything else passes, and so
does anything the hook cannot read: it is a guard against slips.

`void_defs` and `trailing_nils` give the lines they find, so that a
script removing the forms reads the code as the hook does.
"""
import json
import os
import re
import sys

MODS = r"(?:(?:private|protected|public|override|static|native|abstract)\s+)*"
DEF = re.compile(r"^(\s*)(" + MODS + r")def\s(.*)$")
NATIVE_OR_ABSTRACT = re.compile(r"\b(native|abstract)\b")
HEREDOC = re.compile(r"<<[~-]?(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
EXEMPT = ("tests/fixtures/", "test/fixtures/", "crates/quarz-cli/tests/", "formal/")


def outside_groups(text: str) -> str:
    """`text` without what its parentheses and brackets hold."""
    out, depth = [], 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def code_lines(lines: list) -> list:
    """Whether each line is code (not inside a heredoc's text)."""
    code, term = [], None
    for line in lines:
        if term is not None:
            code.append(False)
            if line.strip() == term:
                term = None
            continue
        code.append(True)
        m = HEREDOC.search(line)
        if m and not line.lstrip().startswith("#"):
            term = m.group(2)
    return code


def signature(lines: list, i: int):
    """The `def` at line `i`: (indent, modifiers, the text after `def`
    joined over the lines its parentheses span, its last line's index),
    or None."""
    m = DEF.match(lines[i])
    if not m:
        return None
    head, k = m.group(3), i
    while head.count("(") + head.count("[") > head.count(")") + head.count("]") and k + 1 < len(lines):
        k += 1
        head += " " + lines[k].strip()
    return m.group(1), m.group(2), head, k


def returns_void(head: str):
    """For a `def`'s text: "void" when its return type is `Void`, "none"
    when it has none (Void too), None otherwise (another type, or a
    one-line `= expr` body). Only top-level arrows count: one inside
    parentheses is a procedure type's."""
    flat = outside_groups(head).strip()
    name, _, rest = flat.partition(" ")
    # (A setter's name ends in `=`, `def x=(v: Int)`: not a one-line body.)
    if name.endswith("=") and not name.endswith("=="):
        flat = rest
    if "=" in flat.replace("->", ""):
        return None
    arrows = flat.count("->")
    if arrows == 0:
        return "none"
    if arrows == 1 and re.search(r"->\s*Void\s*$", flat):
        return "void"
    return None


def void_defs(text: str) -> list:
    """The last signature lines of the `def`s declaring `-> Void` with a
    body (with no `= expr`, a `def` line ending in `-> Void` has one)."""
    lines = text.split("\n")
    code = code_lines(lines)
    found = []
    for i in range(len(lines)):
        if not code[i]:
            continue
        sig = signature(lines, i)
        if not sig:
            continue
        indent, mods, head, k = sig
        if NATIVE_OR_ABSTRACT.search(mods) or returns_void(head) != "void":
            continue
        if re.search(r"->\s*Void\s*$", lines[k]):
            found.append(k)
    return found


def trailing_nils(text: str) -> list:
    """The `nil` lines just before the `end` of a method returning Void.
    The body is the lines indented as its first one (an edit's text may
    begin after the `def` line's own indentation); a method-level
    `rescue`, `ensure` or `else` clause is part of it, and only the line
    before the method's `end` counts."""
    lines = text.split("\n")
    code = code_lines(lines)
    found = []
    indent_of = lambda s: len(s) - len(s.lstrip())
    for i in range(len(lines)):
        if not code[i]:
            continue
        sig = signature(lines, i)
        if not sig:
            continue
        indent, mods, head, k = sig
        if NATIVE_OR_ABSTRACT.search(mods) or returns_void(head) is None:
            continue
        body = [j for j in range(k + 1, len(lines)) if lines[j].strip()]
        if not body:
            continue
        inner = indent_of(lines[body[0]])
        if inner <= len(indent) and i > 0:
            continue
        last = None
        for j in body:
            if indent_of(lines[j]) >= inner:
                last = j
                continue
            word = lines[j].strip().split(" ")[0]
            if word in ("rescue", "ensure", "else"):
                last = j
                continue
            if word == "end" and last is not None and lines[last].strip() == "nil" \
                    and indent_of(lines[last]) == inner and code[last]:
                found.append(last)
            break
    return found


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
    """(old text, new text) of what the call writes; None when the file
    on disk cannot be read (the call then passes)."""
    if tool == "Write":
        try:
            with open(path) as f:
                old = f.read()
        except FileNotFoundError:
            old = ""
        except OSError:
            yield None
            return
        yield old, inp.get("content") or ""
    elif tool == "Edit":
        yield inp.get("old_string") or "", inp.get("new_string") or ""
    elif tool == "MultiEdit":
        for e in inp.get("edits") or []:
            if isinstance(e, dict):
                yield e.get("old_string") or "", e.get("new_string") or ""


def exempt(path: str) -> bool:
    """Whether `path` is under one of `EXEMPT`'s directories."""
    p = "/" + path.replace(os.sep, "/").lstrip("/")
    return any("/" + x in p for x in EXEMPT)


def check(data: dict) -> None:
    tool = data.get("tool_name")
    inp = data.get("tool_input") or {}
    path = inp.get("file_path") or ""
    if tool not in ("Write", "Edit", "MultiEdit") or not isinstance(path, str) or not path.endswith(".qz"):
        return
    if exempt(path):
        return
    added_void = added_nil = 0
    for pair in pairs(tool, inp, path):
        if pair is None:
            return
        old, new = pair
        added_void += max(0, len(void_defs(new)) - len(void_defs(old)))
        added_nil += max(0, len(trailing_nils(new)) - len(trailing_nils(old)))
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
            "Quarz style: " + "; ".join(reasons) + ". Test inputs that pin "
            "the explicit form are left alone under tests/fixtures/, "
            "test/fixtures/, crates/quarz-cli/tests/ and formal/."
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
