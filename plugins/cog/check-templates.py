#!/usr/bin/env python3
"""Checks the new-cog skill's templates: every file the skill names
exists, the placeholders it tells the reader to fill are there, and
nothing of a particular cog was left in (a name, a version constant)."""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parent / "skills" / "new-cog"
TEMPLATES = ROOT / "templates"

# File -> the placeholders it must hold (the skill's table).
EXPECTED = {
    "Cog.toml": {"COG", "MODULE"},
    "README.md": {"COG", "ONE_LINE", "DESIGN_ISSUE"},
    "CLAUDE.md": {"COG", "MODULE", "WHAT_IT_IS", "TESTS_NOTE", "SECRETS"},
    ".github/workflows/ci.yml": {"CI_NOTE"},
    ".github/workflows/docs.yml": {"COG"},
    ".claude/settings.json": set(),
    "gitattributes": set(),
    "gitignore": set(),
    "LICENSE": set(),
}

# Names of existing cogs, and what a skeleton must not define.
FORBIDDEN = re.compile(
    r"\b(otel|OTel|OTLP|aws|AWS|rotor|Rotor|divider|Divider|bezel|Bezel)\b|VERSION\s*="
)


def main() -> int:
    errors = []
    found = {
        str(p.relative_to(TEMPLATES))
        for p in TEMPLATES.rglob("*")
        if p.is_file()
    }
    for name in sorted(set(EXPECTED) - found):
        errors.append(f"{name}: missing")
    for name in sorted(found - set(EXPECTED)):
        errors.append(f"{name}: not in the skill's list (add it to EXPECTED and SKILL.md)")
    skill = (ROOT / "SKILL.md").read_text()
    for name in sorted(found & set(EXPECTED)):
        text = (TEMPLATES / name).read_text()
        holes = set(re.findall(r"\{\{([A-Z_]+)\}\}", text))
        if holes != EXPECTED[name]:
            errors.append(f"{name}: placeholders {sorted(holes)}, expected {sorted(EXPECTED[name])}")
        for n, line in enumerate(text.splitlines(), 1):
            if FORBIDDEN.search(line):
                errors.append(f"{name}:{n}: a cog's own name or a version constant: {line.strip()}")
        if f"templates/{name}" not in skill:
            errors.append(f"{name}: SKILL.md does not name templates/{name}")
    for e in errors:
        print(e)
    print(f"{len(found)} templates, {len(errors)} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
