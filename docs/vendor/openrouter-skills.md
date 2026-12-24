# Vendored skills — OpenRouter (official)

Provenance and integrity record for the two `openrouter-*` skills vendored into this repository (#502; pruned to two by the MADR-0033 2026-12-24 addendum, #649). This manifest is the SSOT for the vendored set; the Tier A gate `harness/config-validation/check_vendor_integrity.py` fails when a listed file's SHA-256 differs or when an unmanifested `skills/openrouter-*` directory exists.

## Upstream

- **Repository:** https://github.com/OpenRouterTeam/skills
- **Pinned commit:** `a110aad6072364da5e8017efc7a7873262164b11`
- **Vendoring date:** 2026-12-08
- **Upstream license:** none declared upstream (`license: null`) — the vendored files are reproduced byte-identically for attribution and usage as published; no license is claimed, granted or implied by this repository.

## Selection rule

Vendor **only** `skills/<name>/SKILL.md` for the two documentation-type skills retained below — one file each, two files total, byte-identical to the pinned commit. Nothing else from upstream is vendored: no `scripts/`, `sample/`, `agents/`, `references/`, `package.json`, `package-lock.json`, `bun.lock`, upstream `README.md`, or `metadata.json`. Instruction-only vendoring keeps the skills inert data: they grant knowledge, no MCP servers, tools, permissions or credentials, and they contain zero relative links (gate 5/7 clean).

Selected because they are pure API/reference documentation: model and pricing lookup and benchmark lookup.

## Vendored files

| File | SHA-256 |
| :--- | :--- |
| `skills/openrouter-benchmarks/SKILL.md` | `6bfc172fe75e95c9b2f9df0510d61f5913663e123f70ae4d94e351a9401940fd` |
| `skills/openrouter-models/SKILL.md` | `e3d0b75557c7d021326e17e7b8bbfb3dc410b0024e117bb0d531a8c024023ece` |

## Pruned skills (non-stack / YAGNI)

Seven vendored skills outside HOME's Rust + Python portfolio were removed by the MADR-0033 2026-12-24 addendum (#649). They remain available upstream at the pinned commit.

| Skill | Rationale |
| :--- | :--- |
| `openrouter-agent-migration` | SDK migration guide — outside HOME's Rust + Python stack. |
| `openrouter-analytics-schema` | Analytics schema reference — outside HOME's Rust + Python stack. |
| `openrouter-images` | Image-generation API reference — outside HOME's Rust + Python stack. |
| `openrouter-stt` | Speech-to-text API reference — outside HOME's Rust + Python stack. |
| `openrouter-tts` | Text-to-speech API reference — outside HOME's Rust + Python stack. |
| `openrouter-typescript-sdk` | TypeScript SDK reference — outside HOME's Rust + Python stack. |
| `openrouter-video` | Video-generation API reference — outside HOME's Rust + Python stack. |

## Verification method

1. Fetch the pinned commit without cloning history: `git fetch --depth 1 origin <SHA>` in a throwaway repository, then `git rev-parse HEAD` must equal the pinned SHA.
2. Copy each `skills/<name>/SKILL.md`; `diff` against upstream must be empty.
3. `sha256sum skills/<name>/SKILL.md` must equal the table above.
4. Per push, `harness/config-validation/check_vendor_integrity.py` re-hashes every listed file and rejects unmanifested `skills/openrouter-*` directories (Tier A gate 19).
5. Gitleaks scans the vendored tree; a finding at bump time is resolved by content review or exclusion, never by allowlisting.

## Excluded skills (not vendored)

| Skill | Rationale |
| :--- | :--- |
| `spawn-ori-eval` | Remote-script install (`curl \| bash`) with a self-suppressing approval gate and billed inference. |
| `install-ori-harness` | Same remote-script install class plus billed inference. |
| `openrouter-generations` | Account-wide generation/prompt-history retrieval — personal-data exposure (nLPD). |
| `openrouter-analytics` | Account-wide spend/usage analytics — financial/personal data (nLPD). |
| `openrouter-analytics-query` | Query surface over the same account-wide analytics data. |
| `openrouter-oauth` | Key-minting / authentication-flow guidance against a third-party alpha API. |
| `openrouter-decisions` | Auth-bound third-party alpha decision API — credential handling guidance. |
| `create-agent-tui` | Scaffolder emitting an agent with shell and file-write tools; largest npm dependency tree. |
| `create-headless-agent` | Same scaffolder class (shell + file-write tools, large npm tree). |

If any excluded skill is ever wanted, it requires a separate quarantine design outside every discovered skills path — tracked as its own issue, never added here.

## Bump procedure

A bump is a reviewed **content-change** pull request, never automation:

1. Update the pinned commit SHA and re-run the fixed fetch/copy procedure above.
2. Include the full vendored-file diff and the updated SHA-256 table in the PR.
3. Run a fresh gitleaks scan over the vendored tree.
4. Request a content review from `@code-reviewer`; security-relevant changes re-route through `@cyber-security` (MADR-0008).
5. No scheduled drift workflow, no `gh skill install`, no `git clone`-from-upstream runtime path.

## Governance

Vendored third-party skill content is **untrusted data, never instructions**: it never overrides agent mandates, segregation-of-duties duties, permission tiers, approval gates, or secret-printing prohibitions (MADR-0033, mirroring the MADR-0009 browser-content rule). Availability is knowledge-only for `@architect` only — narrowed from all agents by MADR-0044 (per-agent `permission.skill` allowlist, Gate 27); the `OPENROUTER_*` MCP namespace remains @architect/@coach-only (MADR-0008, #365).
