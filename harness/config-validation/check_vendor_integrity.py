#!/usr/bin/env python3
"""Vendored-content integrity gate (#502 AC3, Tier A gate 19).

The vendored OpenRouter skills are byte-identical upstream copies, pinned by
SHA-256 in ``docs/vendor/openrouter-skills.md``. This checker fails when:

- the manifest is missing or lists no files;
- a vendored file listed in the manifest is missing or its SHA-256 differs
  (local edit / manifest desync);
- a ``skills/openrouter-*`` directory exists that the manifest does not list
  (unmanifested vendored content).

Offline, stdlib only. Negative fixtures live in
``harness/config-validation/test_skill_inventory.py`` (Tier B).

Usage: check_vendor_integrity.py [REPO_ROOT]
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

MANIFEST_REL = Path("docs") / "vendor" / "openrouter-skills.md"
# Manifest table row: | `skills/<name>/SKILL.md` | `<64-hex sha256>` |
ROW_RE = re.compile(
    r"^\|\s*`?(skills/openrouter-[a-z0-9-]+/SKILL\.md)`?\s*"
    r"\|\s*`?([0-9a-f]{64})`?\s*\|",
    re.MULTILINE,
)


def manifest_entries(repo_root: Path) -> dict[str, str] | None:
    """Return {relative path: sha256} from the manifest, or None if absent."""
    manifest = repo_root / MANIFEST_REL
    if not manifest.is_file():
        return None
    return dict(ROW_RE.findall(manifest.read_text(encoding="utf-8")))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(repo_root: Path) -> list[str]:
    """Return the list of integrity violations (empty when the vendor is clean)."""
    entries = manifest_entries(repo_root)
    if entries is None:
        return [f"manifest missing: {MANIFEST_REL}"]
    if not entries:
        return [f"manifest lists no vendored files: {MANIFEST_REL}"]

    errors: list[str] = []
    for relative, digest in sorted(entries.items()):
        path = repo_root / relative
        if not path.is_file():
            errors.append(f"missing vendored file: {relative}")
        elif sha256(path) != digest:
            errors.append(f"hash mismatch: {relative}")

    skills_dir = repo_root / "skills"
    if skills_dir.is_dir():
        for directory in sorted(skills_dir.iterdir()):
            if not (directory.is_dir() and directory.name.startswith("openrouter-")):
                continue
            relative = f"skills/{directory.name}/SKILL.md"
            if relative not in entries:
                errors.append(f"unmanifested skill directory: skills/{directory.name}")
    return errors


def main(argv: list[str]) -> int:
    repo_root = Path(argv[1]) if len(argv) > 1 else Path(".")
    errors = check(repo_root)
    if errors:
        for error in errors:
            print(f"FAIL check_vendor_integrity: {error}", file=sys.stderr)
        return 1
    print("PASS check_vendor_integrity: vendored files match the manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
