#!/usr/bin/env python3
"""Regression tests for check_skill_frontmatter.py (#642 AC4).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker validates the YAML front-matter block of every
skills/*/SKILL.md: delimiter structure, YAML parseability (duplicate keys
rejected), mapping root, and the mandatory fields (name equal to the skill
directory name, non-empty non-whitespace description). Unknown keys are
tolerated for forward compatibility. The real-repo positive control pins all
on-disk skills/*/SKILL.md.

Run:
    python3 harness/config-validation/test_check_skill_frontmatter.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_skill_frontmatter.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = REPO_ROOT / "skills"

VALID_FRONTMATTER = (
    "---\n"
    "name: test-skill\n"
    'description: "Test skill"\n'
    "---\n"
    "Body text after the front matter.\n"
)


def build_repo(files: dict[str, str]) -> Path:
    """Materialize a throwaway repo with the given relative files."""
    root = Path(tempfile.mkdtemp())
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    """Run the checker CLI against a repo root."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


class SkillFrontmatterTests(unittest.TestCase):
    """Negative/positive cases for the skill front-matter invariant."""

    def assert_gate_fails(
        self, proc: subprocess.CompletedProcess[str], *fragments: str
    ) -> None:
        output = proc.stdout + proc.stderr
        self.assertEqual(
            proc.returncode,
            1,
            f"expected exit 1, got {proc.returncode}:\n{output}",
        )
        for fragment in fragments:
            self.assertIn(fragment, output)

    def test_valid_fixture_passes(self) -> None:
        proc = run_checker(
            build_repo({"skills/test-skill/SKILL.md": VALID_FRONTMATTER})
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_unknown_keys_allowed(self) -> None:
        """Forward compatibility: extra front-matter keys must not fail."""
        content = VALID_FRONTMATTER.replace(
            "---\n",
            "---\nversion: 1.0.0\ncategory: devops\nrisk: unknown\n"
            "source: community\ndate_added: 2026-12-24\n",
            1,
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_missing_leading_delimiter_fails(self) -> None:
        content = VALID_FRONTMATTER.lstrip("-\n")
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "delimiter")

    def test_missing_closing_delimiter_fails(self) -> None:
        content = VALID_FRONTMATTER.rsplit("---\n", 1)[0]
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "delimiter")

    def test_invalid_yaml_fails(self) -> None:
        content = VALID_FRONTMATTER.replace(
            'description: "Test skill"\n', "description: [unclosed\n"
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "YAML")

    def test_non_mapping_root_fails(self) -> None:
        content = "---\n- name\n- description\n---\nBody.\n"
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "mapping")

    def test_duplicate_key_fails(self) -> None:
        content = VALID_FRONTMATTER.replace(
            "name: test-skill\n", "name: test-skill\nname: test-skill\n"
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "duplicate")

    def test_missing_name_fails(self) -> None:
        content = VALID_FRONTMATTER.replace("name: test-skill\n", "")
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "name")

    def test_empty_name_fails(self) -> None:
        for value in ('""', '"   "'):
            with self.subTest(value=value):
                content = VALID_FRONTMATTER.replace(
                    "name: test-skill\n", f"name: {value}\n"
                )
                proc = run_checker(
                    build_repo({"skills/test-skill/SKILL.md": content})
                )
                self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "name")

    def test_non_string_name_fails(self) -> None:
        content = VALID_FRONTMATTER.replace("name: test-skill\n", "name: [x]\n")
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "name")

    def test_name_not_equal_to_directory_fails(self) -> None:
        content = VALID_FRONTMATTER.replace(
            "name: test-skill\n", "name: other-skill\n"
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "name")

    def test_name_whitespace_is_not_stripped(self) -> None:
        """Exact equality: leading/trailing whitespace in name is a mismatch."""
        for value in ('" test-skill"', '"test-skill "'):
            with self.subTest(value=value):
                content = VALID_FRONTMATTER.replace(
                    "name: test-skill\n", f"name: {value}\n"
                )
                proc = run_checker(
                    build_repo({"skills/test-skill/SKILL.md": content})
                )
                self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "name")

    def test_missing_description_fails(self) -> None:
        content = VALID_FRONTMATTER.replace('description: "Test skill"\n', "")
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(
            proc, "skills/test-skill/SKILL.md", "description"
        )

    def test_whitespace_description_fails(self) -> None:
        for value in ('""', '"   "'):
            with self.subTest(value=value):
                content = VALID_FRONTMATTER.replace(
                    'description: "Test skill"\n', f"description: {value}\n"
                )
                proc = run_checker(
                    build_repo({"skills/test-skill/SKILL.md": content})
                )
                self.assert_gate_fails(
                    proc, "skills/test-skill/SKILL.md", "description"
                )

    def test_non_string_description_fails(self) -> None:
        content = VALID_FRONTMATTER.replace(
            'description: "Test skill"\n', "description: [a, b]\n"
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        self.assert_gate_fails(proc, "skills/test-skill/SKILL.md", "description")

    def test_missing_skills_directory_fails(self) -> None:
        proc = run_checker(build_repo({}))
        self.assert_gate_fails(proc, "skills")

    def test_empty_skills_directory_fails(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "skills").mkdir()
        proc = run_checker(root)
        self.assert_gate_fails(proc, "skills")

    def test_one_bad_skill_fails_and_is_named(self) -> None:
        bad = VALID_FRONTMATTER.replace(
            "name: test-skill\n", "name: wrong-skill\n"
        )
        proc = run_checker(
            build_repo(
                {
                    "skills/test-skill/SKILL.md": VALID_FRONTMATTER,
                    "skills/other-skill/SKILL.md": bad.replace(
                        "test-skill", "other-skill"
                    ).replace("name: other-skill\n", "name: wrong-skill\n"),
                }
            )
        )
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, output)
        self.assertIn("skills/other-skill/SKILL.md", output)
        self.assertNotIn("skills/test-skill/SKILL.md", output)

    def test_error_names_file_and_line(self) -> None:
        """Actionable errors: relative path plus a line reference."""
        content = VALID_FRONTMATTER.replace(
            'description: "Test skill"\n', "description: [unclosed\n"
        )
        proc = run_checker(build_repo({"skills/test-skill/SKILL.md": content}))
        output = proc.stdout + proc.stderr
        self.assertIn("skills/test-skill/SKILL.md", output)
        self.assertRegex(output, r"line \d+")


class RealRepositoryTests(unittest.TestCase):
    """Positive control: every real on-disk skill satisfies the invariant."""

    def test_real_repo_skills_pass(self) -> None:
        proc = run_checker(REPO_ROOT)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )
        skill_files = sorted(SKILLS_DIR.glob("*/SKILL.md"))
        self.assertTrue(skill_files, "expected on-disk skills/*/SKILL.md files")
        for path in skill_files:
            rel = path.relative_to(REPO_ROOT).as_posix()
            self.assertIn(rel, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
