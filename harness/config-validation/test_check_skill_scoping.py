#!/usr/bin/env python3
"""Regression tests for check_skill_scoping.py (#650 AC4, MADR-0044).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker enforces the fail-closed per-agent ``permission.skill`` allowlists
and the root default-deny skill baseline: root ``"*": deny`` first and
``"HOSTINGER:*": deny`` last, every agent's ``"*": deny`` first / allowlist /
``"HOSTINGER:*": deny`` last, zero wildcard allows, zero INTERVALS skill keys,
bidirectional parity with the pinned per-agent matrix, two-tier skill-name
validation (on-disk ``skills/<name>/SKILL.md`` or the pinned non-repo
allowlist ``grilling``/``opencode``/``report``) and non-executing
last-match-wins probes.

Run:
    python3 harness/config-validation/test_check_skill_scoping.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_skill_scoping.py"
REPO_ROOT = Path(__file__).resolve().parents[2]

ALL_AGENTS = (
    "architect",
    "coach",
    "code-reviewer",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)

# Pinned per-agent skill allowlist matrix (AC3, MADR-0044).
AGENT_SKILL_ALLOWLISTS = {
    "architect": (
        "arc42-documentation",
        "docker-expert",
        "fastmcp-builder",
        "gcp-docs",
        "github-scrum-board",
        "grilling",
        "herdr",
        "home-governance",
        "madr-adr",
        "mermaid-diagrams",
        "opencode",
        "openrouter-benchmarks",
        "openrouter-models",
        "opentofu-iac",
        "release-automation",
        "report",
    ),
    "coach": ("coach",),
    "code-reviewer": (
        "docker-expert",
        "fastmcp-builder",
        "github-scrum-board",
        "home-governance",
        "release-automation",
        "test-driven-development",
    ),
    "cyber-security": (
        "docker-expert",
        "fastmcp-builder",
        "home-governance",
        "test-driven-development",
    ),
    "developer": (
        "docker-expert",
        "fastmcp-builder",
        "github-scrum-board",
        "harness-engineering",
        "herdr",
        "home-governance",
        "test-driven-development",
    ),
    "devops": (
        "docker-expert",
        "gcp-docs",
        "github-scrum-board",
        "harness-engineering",
        "herdr",
        "home-governance",
        "opentofu-iac",
        "release-automation",
    ),
    "scrum-master": (
        "github-scrum-board",
        "home-governance",
        "release-automation",
    ),
}
NON_REPO_SKILLS = ("grilling", "opencode", "report")
REPO_SKILLS = sorted(
    set().union(*(set(names) for names in AGENT_SKILL_ALLOWLISTS.values()))
    - set(NON_REPO_SKILLS)
)


def valid_root_skill() -> dict[str, str]:
    return {"*": "deny", "HOSTINGER:*": "deny"}


def valid_agent_skill(name: str) -> dict[str, str]:
    mapping: dict[str, str] = {"*": "deny"}
    mapping.update({skill: "allow" for skill in AGENT_SKILL_ALLOWLISTS[name]})
    mapping["HOSTINGER:*"] = "deny"
    return mapping


def agent_text(skill_map: dict[str, str]) -> str:
    lines = [
        "---",
        'description: "fixture"',
        "mode: primary",
        "temperature: 0.2",
        "model: openrouter/fixture-model",
        "permission:",
        "  skill:",
    ]
    for key, value in skill_map.items():
        lines.append(f"    {json.dumps(key)}: {value}")
    lines.extend(["---", "", "Fixture agent body.", ""])
    return "\n".join(lines)


def build_repo(
    root: Path,
    *,
    root_skill: dict[str, str] | None = None,
    agent_skills: dict[str, dict[str, str]] | None = None,
    raw_agent_texts: dict[str, str] | None = None,
    skill_dirs: set[str] | None = None,
    include_root_skill: bool = True,
) -> None:
    permission: dict[str, object] = {}
    if include_root_skill:
        permission["skill"] = (
            valid_root_skill() if root_skill is None else root_skill
        )
    (root / "opencode.jsonc").write_text(
        json.dumps({"permission": permission}, indent=2), encoding="utf-8"
    )
    skills_dir = root / "skills"
    skills_dir.mkdir()
    for skill in sorted(skill_dirs if skill_dirs is not None else set(REPO_SKILLS)):
        directory = skills_dir / skill
        directory.mkdir()
        (directory / "SKILL.md").write_text(
            f"---\nname: {skill}\ndescription: fixture\n---\n",
            encoding="utf-8",
        )
    agents_dir = root / "agents"
    agents_dir.mkdir()
    for name in ALL_AGENTS:
        if raw_agent_texts and name in raw_agent_texts:
            text = raw_agent_texts[name]
        else:
            mapping = (
                agent_skills[name]
                if agent_skills and name in agent_skills
                else valid_agent_skill(name)
            )
            text = agent_text(mapping)
        (agents_dir / f"{name}.md").write_text(text, encoding="utf-8")


class SkillScopingGateTests(unittest.TestCase):
    def run_gate(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(root)],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )

    def make_repo(self, **kwargs: object) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        build_repo(root, **kwargs)
        return root

    def assert_gate_fails(
        self, proc: subprocess.CompletedProcess[str], *needles: str
    ) -> None:
        self.assertNotEqual(
            proc.returncode,
            0,
            f"gate must fail closed; stdout={proc.stdout!r} stderr={proc.stderr!r}",
        )
        output = proc.stdout + proc.stderr
        for needle in needles:
            self.assertIn(needle, output)

    def test_real_repo_positive_control(self) -> None:
        proc = self.run_gate(REPO_ROOT)
        self.assertEqual(
            proc.returncode,
            0,
            f"real repo must pass gate 27; stdout={proc.stdout!r} "
            f"stderr={proc.stderr!r}",
        )
        self.assertIn("PASS check_skill_scoping", proc.stdout)

    def test_missing_root_deny_fails(self) -> None:
        root = self.make_repo(root_skill={"HOSTINGER:*": "deny"})
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "must start with", '"*": deny')

    def test_missing_root_skill_mapping_fails(self) -> None:
        root = self.make_repo(include_root_skill=False)
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "opencode.jsonc", "'skill'")

    def test_misordered_hostinger_deny_fails(self) -> None:
        root = self.make_repo(
            root_skill={"HOSTINGER:*": "deny", "*": "deny"}
        )
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "must start with")
        mapping = {"*": "deny", "HOSTINGER:*": "deny", "coach": "allow"}
        root = self.make_repo(agent_skills={"coach": mapping})
        proc = self.run_gate(root)
        self.assert_gate_fails(
            proc, "agents/coach.md", "must end with", '"HOSTINGER:*": deny'
        )

    def test_wildcard_allow_fails(self) -> None:
        mapping = {"*": "deny", "coach*": "allow", "HOSTINGER:*": "deny"}
        root = self.make_repo(agent_skills={"coach": mapping})
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "wildcard allow", "coach*")

    def test_intervals_skill_key_fails(self) -> None:
        mapping = {
            "*": "deny",
            "coach": "allow",
            "INTERVALS:*": "deny",
            "HOSTINGER:*": "deny",
        }
        root = self.make_repo(agent_skills={"coach": mapping})
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "INTERVALS skill rule", "INTERVALS:*")

    def test_unknown_or_unpinned_skill_fails(self) -> None:
        for skill in ("unknown-skill", "grill-me"):
            with self.subTest(skill=skill):
                mapping = valid_agent_skill("developer")
                mapping["HOSTINGER:*"] = "deny"
                mapping = {
                    "*": "deny",
                    **{
                        key: value
                        for key, value in mapping.items()
                        if key not in ("*", "HOSTINGER:*")
                    },
                    skill: "allow",
                    "HOSTINGER:*": "deny",
                }
                root = self.make_repo(agent_skills={"developer": mapping})
                proc = self.run_gate(root)
                self.assert_gate_fails(
                    proc, f"allowed skill '{skill}'", "does not resolve"
                )

    def test_allowlist_drift_fails(self) -> None:
        missing = valid_agent_skill("developer")
        del missing["test-driven-development"]
        root = self.make_repo(agent_skills={"developer": missing})
        proc = self.run_gate(root)
        self.assert_gate_fails(
            proc, "agents/developer.md", "missing skill allow", "test-driven-development"
        )
        extra = valid_agent_skill("developer")
        extra["HOSTINGER:*"] = "deny"
        extra = {
            "*": "deny",
            **{
                key: value
                for key, value in extra.items()
                if key not in ("*", "HOSTINGER:*")
            },
            "grilling": "allow",
            "HOSTINGER:*": "deny",
        }
        root = self.make_repo(agent_skills={"developer": extra})
        proc = self.run_gate(root)
        self.assert_gate_fails(
            proc, "agents/developer.md", "unexpected skill allow", "grilling"
        )

    def test_cross_domain_leak_fails(self) -> None:
        for agent, skill in (
            ("developer", "coach"),
            ("coach", "openrouter-models"),
        ):
            with self.subTest(agent=agent, skill=skill):
                mapping = valid_agent_skill(agent)
                mapping = {
                    "*": "deny",
                    **{
                        key: value
                        for key, value in mapping.items()
                        if key not in ("*", "HOSTINGER:*")
                    },
                    skill: "allow",
                    "HOSTINGER:*": "deny",
                }
                root = self.make_repo(agent_skills={agent: mapping})
                proc = self.run_gate(root)
                self.assert_gate_fails(
                    proc,
                    f"agents/{agent}.md",
                    "unexpected skill allow",
                    skill,
                )

    def test_duplicate_yaml_key_fails(self) -> None:
        raw = (
            "---\n"
            'description: "fixture"\n'
            "mode: primary\n"
            "permission:\n"
            "  skill:\n"
            '    "*": deny\n'
            '    "*": deny\n'
            "    coach: allow\n"
            '    "HOSTINGER:*": deny\n'
            "---\n\nFixture agent body.\n"
        )
        root = self.make_repo(raw_agent_texts={"coach": raw})
        proc = self.run_gate(root)
        self.assert_gate_fails(proc, "duplicate key")

    def test_missing_on_disk_skill_fails(self) -> None:
        root = self.make_repo(skill_dirs=set(REPO_SKILLS) - {"herdr"})
        proc = self.run_gate(root)
        self.assert_gate_fails(
            proc, "allowed skill 'herdr'", "does not resolve"
        )


if __name__ == "__main__":
    unittest.main()
