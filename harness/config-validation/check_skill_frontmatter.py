#!/usr/bin/env python3
"""Enforce YAML front-matter validity for skills/*/SKILL.md (#642 AC2).

Mirrors check_agent_frontmatter.py: structurally parses the front-matter
block of every on-disk ``skills/<dir>/SKILL.md`` (scope derived dynamically
from disk; a missing or empty ``skills/`` directory fails closed):

  1. Delimiter structure: the file must start with a ``---`` line and contain
     a closing ``---`` line (missing/malformed delimiters fail).
  2. YAML validity: the block must parse as a YAML mapping (PyYAML
     safe_load); parse errors fail with the offending line number.
  3. Duplicate keys: rejected (PyYAML silently overwrites duplicates by
     default, so a duplicate-key-rejecting loader is used).
  4. Mandatory fields:
       - ``name``: non-empty string, exactly equal to the parent directory
         name (no implicit whitespace stripping)
       - ``description``: non-empty, non-whitespace string
     Unknown keys are allowed (forward compatibility) — only structure and
     the listed fields are enforced.

Usage: check_skill_frontmatter.py [REPO_ROOT]
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

MANDATORY_FIELDS = ("name", "description")


class _DuplicateKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys with their line number."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[object, object]:
        seen: set[object] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.YAMLError(
                    f"duplicate key {key!r} at line {key_node.start_mark.line + 1}"
                )
            seen.add(key)
        mapping: dict[object, object] = super().construct_mapping(node, deep=deep)
        return mapping


def extract_frontmatter(text: str) -> tuple[str | None, int | None, str | None]:
    """Extract the front-matter block.

    Returns ``(block_text, block_start_line, error)`` — exactly one of
    ``block_text``/``error`` is set. ``block_start_line`` is the 1-based line
    number of the first content line (for error reporting).
    """
    lines = text.splitlines()
    if not lines or lines[0].rstrip("\r") != "---":
        return None, None, "missing leading '---' delimiter on line 1"
    for index in range(1, len(lines)):
        if lines[index].rstrip("\r") == "---":
            block = "\n".join(lines[1:index])
            return block, 2, None
    return None, None, "missing closing '---' delimiter"


def check_field(
    name: str, value: object, expected_name: str, failures: list[str]
) -> None:
    """Validate one mandatory field against the #642 AC2 schema."""
    if name == "name":
        if not isinstance(value, str) or not value:
            failures.append(
                f"  'name' must be a non-empty string (got {value!r})"
            )
        elif value != expected_name:
            failures.append(
                f"  'name' must equal the parent directory name "
                f"{expected_name!r} (got {value!r})"
            )
    elif name == "description":
        if not isinstance(value, str) or not value.strip():
            failures.append(
                "  'description' must be a non-empty, non-whitespace string "
                f"(got {value!r})"
            )


def check_skill_file(path: Path, failures: list[str]) -> None:
    """Validate one skill markdown file, appending actionable failures."""
    rel = path.relative_to(path.parents[2])
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"{rel}: unreadable ({exc})")
        return
    block, start_line, error = extract_frontmatter(text)
    if error is not None or block is None or start_line is None:
        failures.append(f"{rel}: {error}")
        return
    try:
        data = yaml.load(block, Loader=_DuplicateKeyLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            line_no = mark.line + 1 + (start_line - 1)
        else:
            line_no = start_line
        failures.append(f"{rel}: invalid YAML near line {line_no}: {exc}")
        return
    if not isinstance(data, dict):
        failures.append(f"{rel}: front matter must be a YAML mapping")
        return
    for field in MANDATORY_FIELDS:
        if field not in data:
            failures.append(f"{rel}: missing mandatory field '{field}'")
            continue
        field_failures: list[str] = []
        check_field(field, data[field], path.parent.name, field_failures)
        failures.extend(f"{rel}:{failure}" for failure in field_failures)


def main(argv: list[str]) -> int:
    root = (
        Path(argv[1]).resolve()
        if len(argv) > 1
        else Path(__file__).resolve().parents[2]
    )
    if not root.is_dir():
        print(f"error: REPO_ROOT is not a directory: {root}", file=sys.stderr)
        return 1
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        print("FAIL check_skill_frontmatter: skills/ directory not found")
        return 1
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    if not skill_files:
        print("FAIL check_skill_frontmatter: no skills/*/SKILL.md files found")
        return 1
    failures: list[str] = []
    for path in skill_files:
        check_skill_file(path, failures)
    if failures:
        print(
            "FAIL check_skill_frontmatter: skills/*/SKILL.md front-matter "
            "validity violated:"
        )
        for failure in failures:
            print(failure)
        return 1
    names = ", ".join(str(p.relative_to(root)) for p in skill_files)
    print(
        "PASS check_skill_frontmatter: all "
        f"{len(skill_files)} skills/*/SKILL.md front-matter blocks are valid "
        "YAML with the mandatory fields (name equal to the skill directory, "
        f"non-empty description) — #642 [{names}]"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
