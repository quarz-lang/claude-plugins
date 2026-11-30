#!/usr/bin/env python3
"""The shell scanner the two guards share is one text: a plugin cannot
import another's files, so plugins/workflow/hooks/shellscan.py holds a
copy of the part of plugins/long-jobs/hooks/long-jobs-guard.py between
its `HEREDOC` pattern and its pgrep options. Exits 1 when they differ."""
import os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(ROOT, "long-jobs/hooks/long-jobs-guard.py")).read()
copy = open(os.path.join(ROOT, "workflow/hooks/shellscan.py")).read()
a, b = "# `<<WORD`", "# The options of pgrep/pkill"
begin, end = "# --- shared with long-jobs-guard.py: begin ---\n", "# --- shared with long-jobs-guard.py: end ---\n"
try:
    want = src[src.index(a):src.index(b)].rstrip() + "\n"
    got = copy[copy.index(begin) + len(begin):copy.index(end)]
except ValueError as e:
    print(f"check-shared: a marker is missing: {e}")
    sys.exit(1)
if want != got:
    print("check-shared: plugins/workflow/hooks/shellscan.py differs from the scanner in "
          "plugins/long-jobs/hooks/long-jobs-guard.py: copy the changed text over")
    sys.exit(1)
print("check-shared: the scanner is the same in both")
