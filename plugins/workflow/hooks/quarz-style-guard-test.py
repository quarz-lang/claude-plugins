#!/usr/bin/env python3
"""Pipe-test quarz-style-guard.py: (tool, input, expected, [file on disk]).
Exits 1 when a case does not come out as expected."""
import json, os, subprocess, sys, tempfile
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quarz-style-guard.py")

VOID_METHOD = "class A\n  def run -> Void\n    go\n  end\nend\n"
PLAIN = "class A\n  def run\n    go\n  end\nend\n"
NIL_END = "class A\n  def run\n    go\n    nil\n  end\nend\n"
CASES = [
    # 1. `-> Void` on a def with a body.
    ("Write", {"file_path": "src/a.qz", "content": VOID_METHOD}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": PLAIN}, "pass"),
    ("Edit", {"file_path": "src/a.qz", "old_string": "def run", "new_string": "def run -> Void"}, "deny"),
    ("Edit", {"file_path": "src/a.qz", "old_string": "def run -> Void", "new_string": "def run"}, "pass"),
    # Kept where the language needs a return type, or it is not one.
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  abstract def run -> Void\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  native def run -> Void\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  private native def run -> Void\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "def run -> Void = go\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "def each(&: (Int) -> Void)\n  yield 1\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "# def run -> Void\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  private def run(x: Int) -> Void\n    go\n  end\nend\n"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  override def run -> Void\n    go\n  end\nend\n"}, "deny"),
    # What is already there may stay: only what the call adds counts.
    ("Edit", {"file_path": "src/a.qz", "old_string": "def run -> Void\n    go", "new_string": "def run -> Void\n    go2"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": VOID_METHOD + "# more\n"}, "pass", VOID_METHOD),
    ("Write", {"file_path": "src/a.qz", "content": VOID_METHOD + VOID_METHOD}, "deny", VOID_METHOD),
    ("MultiEdit", {"file_path": "src/a.qz", "edits": [
        {"old_string": "a", "new_string": "b"},
        {"old_string": "def run", "new_string": "def run -> Void"}]}, "deny"),
    # 2. A trailing `nil` in a method returning Void.
    ("Write", {"file_path": "src/a.qz", "content": NIL_END}, "deny"),
    ("Edit", {"file_path": "src/a.qz", "old_string": "def run\n    go\n  end", "new_string": "def run\n    go\n    nil\n  end"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def find -> Int?\n    go\n    nil\n  end\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def run\n    if x\n      nil\n    end\n  end\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def run\n    go\n  rescue E\n    nil\n  end\nend\n"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": NIL_END}, "pass", NIL_END),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def run -> Void\n    go\n    nil\n  end\nend\n"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def run\n    go\n    nil\n  rescue E\n  end\nend\n"}, "pass"),
    ("Write", {"file_path": "crates/quarz-cli/tests/threads/a.qz", "content": VOID_METHOD}, "pass"),
    # A method returning a procedure type is not this.
    ("Write", {"file_path": "src/a.qz", "content": "def reporting(e: Channel[String]) -> shareable (Exception, Int?) -> Void\n  -> (x: Exception, r: Int?) { nil }\nend\n"}, "pass"),
    ("Write", {"file_path": "src/a.qz", "content": "def make -> () -> Void\n  -> { nil }\nend\n"}, "pass"),
    # A signature over several lines.
    ("Write", {"file_path": "src/a.qz", "content": "def run(a: Int,\n        b: Int) -> Void\n  go\nend\n"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": "def run(a: Int,\n        b: Int)\n  go\n  nil\nend\n"}, "deny"),
    ("Write", {"file_path": "src/a.qz", "content": "def run(a: Int,\n        b: Int)\n  go\nend\n"}, "pass"),
    # A setter is not a one-line body.
    ("Write", {"file_path": "src/a.qz", "content": "class A\n  def x=(v: Int)\n    @x = v\n    nil\n  end\nend\n"}, "deny"),
    # Heredoc text is not code (a generator's template).
    ("Write", {"file_path": "src/gen.qz", "content": "T = <<-EOS\n  def run -> Void\n    go\n    nil\n  end\nEOS\n"}, "pass"),
    # Test inputs that pin the explicit form, and other files.
    ("Write", {"file_path": "src/informal/a.qz", "content": VOID_METHOD}, "deny"),
    ("Write", {"file_path": "crates/quarz-cli/tests/fixtures/void.qz", "content": VOID_METHOD + NIL_END}, "pass"),
    ("Write", {"file_path": "test/fixtures/app/src/a.qz", "content": VOID_METHOD}, "pass"),
    ("Write", {"file_path": "docs/a.md", "content": VOID_METHOD}, "pass"),
    ("Write", {"file_path": "src/a.rs", "content": VOID_METHOD}, "pass"),
    ("Bash", {"command": "cat > a.qz"}, "pass"),
]


def run(tool, inp, disk=None):
    with tempfile.TemporaryDirectory() as d:
        inp = dict(inp)
        if "file_path" in inp:
            inp["file_path"] = os.path.join(d, inp["file_path"])
        if disk is not None:
            os.makedirs(os.path.dirname(inp["file_path"]), exist_ok=True)
            with open(inp["file_path"], "w") as f:
                f.write(disk)
        p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True,
                           input=json.dumps({"tool_name": tool, "cwd": d, "tool_input": inp}))
    if p.returncode != 0 or p.stderr:
        return f"error: {p.stderr.strip()[:200]}"
    return "deny" if '"deny"' in p.stdout else "pass"


bad = 0
for case in CASES:
    tool, inp, want = case[0], case[1], case[2]
    got = run(tool, inp, case[3] if len(case) > 3 else None)
    if got != want:
        bad += 1
        print(f"FAIL want {want}, got {got}: {tool} {inp!r}")
# A file on disk that cannot be read: the call passes.
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "src", "a.qz")
    os.makedirs(path)
    p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True,
                       input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": VOID_METHOD}}))
    if '"deny"' in p.stdout or p.returncode != 0:
        bad += 1
        print(f"FAIL unreadable file: {p.stdout!r} {p.stderr!r}")
for raw in ['not json', '{"tool_name": "Write"}', '{"tool_name": "Edit", "tool_input": {"file_path": 3}}']:
    p = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, input=raw)
    if p.returncode != 0 or p.stdout.strip() or p.stderr:
        bad += 1
        print(f"FAIL other input: {raw!r}: {p.stdout!r} {p.stderr!r}")
print(f"{len(CASES) + 4 - bad} passed, {bad} failed")
sys.exit(1 if bad else 0)
