#!/usr/bin/env python3
"""Skill-inventory drift + vendored-content integrity regression suite (#502).

Two invariants, both Tier B (regression fixtures + document parsing):

1. **Inventory drift**: the gate-4 ``for skill in …`` list in
   ``harness/run-config-gate.sh`` MUST equal the on-disk
   ``skills/*/SKILL.md`` set, and the documented counts (README, arc42 §5,
   Admin guide) MUST equal that set size. Adding or removing a skill without
   updating every consumer fails here.
2. **Vendored-content integrity**: ``check_vendor_integrity.py`` (Tier A,
   gate 19) rejects a tampered vendored file, a missing file and an
   unmanifested ``skills/openrouter-*`` directory.

stdlib unittest only, no network, < 1 s.
"""

from __future__ import annotations

import hashlib
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_SCRIPT = REPO_ROOT / "harness" / "run-config-gate.sh"
README = REPO_ROOT / "README.md"
ARC42_01 = REPO_ROOT / "docs" / "architecture" / "arc42" / "01-context-and-building-blocks.md"
ADMIN_GUIDE = REPO_ROOT / "docs" / "Admin-and-User-Guide.md"

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_vendor_integrity  # noqa: E402


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def disk_skills() -> set[str]:
    return {path.parent.name for path in (REPO_ROOT / "skills").glob("*/SKILL.md")}


class SkillInventoryDriftTest(unittest.TestCase):
    """Every skill consumer must agree with the on-disk inventory."""

    def test_gate_4_list_equals_on_disk_skills(self) -> None:
        script = read(GATE_SCRIPT)
        match = re.search(r"^for skill in ([^;\n]+); do$", script, re.MULTILINE)
        self.assertIsNotNone(match, "gate-4 `for skill in …` loop not found")
        assert match is not None
        self.assertEqual(set(match.group(1).split()), disk_skills())

    def test_readme_count_equals_on_disk_skills(self) -> None:
        counts = re.findall(r"Personal Skills \((\d+)\)", read(README))
        self.assertEqual(len(counts), 1, "README must state the skill count once")
        self.assertEqual(int(counts[0]), len(disk_skills()))

    def test_arc42_counts_equal_on_disk_skills(self) -> None:
        text = read(ARC42_01)
        documented = [int(n) for n in re.findall(r"Skills \((\d+)\)", text)]
        documented += [
            int(n) for n in re.findall(r"`skills/\*/SKILL\.md` \((\d+)\)", text)
        ]
        self.assertTrue(documented, "arc42 must state the skill count")
        for count in documented:
            self.assertEqual(count, len(disk_skills()))

    def test_admin_guide_count_equals_on_disk_skills(self) -> None:
        counts = re.findall(r"tracked (\d+)-skill inventory", read(ADMIN_GUIDE))
        self.assertEqual(len(counts), 1, "Admin guide must state the skill count once")
        self.assertEqual(int(counts[0]), len(disk_skills()))


class VendorIntegrityFixtureTest(unittest.TestCase):
    """Negative fixtures for the Tier A vendor-integrity checker."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "docs" / "vendor").mkdir(parents=True)
        (self.root / "skills").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_skill(self, name: str, content: str) -> str:
        directory = self.root / "skills" / name
        directory.mkdir(exist_ok=True)
        (directory / "SKILL.md").write_text(content, encoding="utf-8")
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def write_manifest(self, rows: list[tuple[str, str]]) -> None:
        lines = [
            "# Vendored skills",
            "",
            "| File | SHA-256 |",
            "| :--- | :--- |",
        ]
        lines += [f"| `{path}` | `{digest}` |" for path, digest in rows]
        (self.root / "docs" / "vendor" / "openrouter-skills.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )

    def test_clean_vendor_passes(self) -> None:
        digest = self.write_skill("openrouter-models", "content\n")
        self.write_manifest([("skills/openrouter-models/SKILL.md", digest)])
        self.assertEqual(check_vendor_integrity.check(self.root), [])

    def test_tampered_file_fails(self) -> None:
        digest = self.write_skill("openrouter-models", "content\n")
        self.write_manifest([("skills/openrouter-models/SKILL.md", digest)])
        self.write_skill("openrouter-models", "tampered\n")
        errors = check_vendor_integrity.check(self.root)
        self.assertTrue(any("hash mismatch" in error for error in errors), errors)

    def test_missing_file_fails(self) -> None:
        self.write_manifest(
            [("skills/openrouter-models/SKILL.md", "0" * 64)]
        )
        errors = check_vendor_integrity.check(self.root)
        self.assertTrue(any("missing" in error for error in errors), errors)

    def test_unmanifested_skill_directory_fails(self) -> None:
        digest = self.write_skill("openrouter-models", "content\n")
        self.write_manifest([("skills/openrouter-models/SKILL.md", digest)])
        self.write_skill("openrouter-extra", "content\n")
        errors = check_vendor_integrity.check(self.root)
        self.assertTrue(any("unmanifested" in error for error in errors), errors)

    def test_missing_manifest_fails(self) -> None:
        errors = check_vendor_integrity.check(self.root)
        self.assertTrue(any("manifest" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
