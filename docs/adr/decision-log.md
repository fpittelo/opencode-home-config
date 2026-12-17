# Decision Log

One-line record for **reversible, low-blast-radius** decisions that do not warrant a MADR. The log right-sizes decision recording: it keeps the MADR index for decisions that are hard to reverse, cross-repo, or security-impacting, and gives everything else a cheap, greppable record.

## Decision-class rubric

| Class | Recorded where |
| :--- | :--- |
| Model roster assignment changes; permission-line tweaks without security impact; image/pin bumps; workflow-cosmetic changes; doc structure moves | **Decision log** — one line: `YYYY-MM-DD — <title> — <one-sentence rationale> — <ref>` |
| Hard to reverse, cross-repo, security impact (MADR-0008 routing: new MCP tools, API integrations, permission changes, auth flows), lifecycle/policy changes | **MADR** — unchanged bar, unchanged `madr-adr` workflow |

Security-impact decisions always take the MADR path (MADR-0008 routing unchanged): the log never weakens that bar.

## Entry format

`YYYY-MM-DD — <title> — <one-sentence rationale> — <ref>`

## Entries

- 2026-11-21 — Introduce the one-line decision log — Reversible documentation-structure change that right-sizes decision recording without touching the security-impact MADR bar — #480
- 2026-11-22 — Bump Rust harness runner to rust:1.100.0-slim-bookworm and pin cargo-audit@0.23.0 / cargo-deny@0.22.0 — Resolves cargo-deny 0.22.0 MSRV >= 1.95.0 build failure and eliminates unpinned crates.io drift in Dockerfile.rust — #477
- 2026-11-22 — Bump pinned github-mcp-server native binary v2.1.0 -> v2.2.0 — Adopts upstream v2.2.0 (completion/validation bugfixes and secret-scanning hide_secret option; opt-in skills and copilot_automations remain inactive) under MADR-0002 D3 / MADR-0026 — #495
- 2026-12-08 — Retire the #83/#107 dev→qa→main Coach image toggle; converge to a single enabled COACH_MAIN server on coach:latest — Reversible, capability-neutral topology simplification that reduces the canonical COACH key surface 3 → 1 with the @coach-only SoD posture unchanged (the qa staging lane disappears — a bad main image reaches live Intervals.icu data with no buffer; residual accepted by the PO on 2026-12-08 under MADR-0002 D3 / MADR-0024 D1-D2) — #500
- 2026-12-08 — Keep the GITHUB_SECURITY MCP server with changes (KEEP-with-changes, PO-approved 2026-12-08): gate 9 now pins `--read-only` + the exact toolset set (MADR-0011 C8) and the dormant surface is recorded in arc42 — closes an accepted-ADR acceptance criterion, so no new MADR (MADR-0022 addendum carries the annotation) — #507
- 2026-12-08 — Rename the OpenRouter MCP server key `openrouter` → `OPENROUTER` (PO directive 2026-12-08) — Reversible identifier rename, posture unchanged: the key is the `/mcps` display name and the tool namespace, so the deny baseline and per-agent rules are renamed in the same commit (case-sensitive globs on Linux, #510); no MADR (executes a naming directive, precedent #500/#507) — #510
- 2026-12-08 — Move @code-reviewer from `z-ai/glm-5.3-flash` to `anthropic/claude-sonnet-5.5` (P3 of #513, PO-approved 2026-12-08) — Quality-gate capability uplift (II 55 / DA code ELO 1414 vs <36 / unranked) at near-zero absolute cost given review volume; catalog entry added, glm-5.3-flash retained for three agents (assignment change = decision-log class; MADR-0025 addendum carries the annotation) — #515
- 2026-12-08 — Move @architect from `google/gemini-4-carbon` to `google/gemini-4-neon` (P2 of #513, PO-approved 2026-12-08) — Strict dominance: II 62 vs 60, DA code ELO 1433 vs 1431, exactly −25% at every routing tier, same 1M ctx; carbon pruned from the roster as an orphan (assignment change = decision-log class; MADR-0031 addendum carries the annotation) — #514
- 2026-12-13 — Move @architect from `google/gemini-4-neon` to `moonshotai/kimi-k3.1-pro` (open-weight) — #1 open-weight on AA Intelligence 47 / Engineering 51 / Strategy & Ops 58 / Cyber 64 (DA code 1406) at −56% to −74% real 10–49-turn session cost (implicit caching + non-mandatory reasoning); gemini-4-neon pruned from the roster as an orphan (assignment change = decision-log class; MADR-0031 2026-12-13 addendum carries the annotation) — #522
- 2026-12-13 — Add the `issues` toolset to the reviewer server and deny all four issue-write tools at the tool level (PO-approved 2026-12-13, comment 7670833174) — Reviewer AC reads need `issue_read`; the pinned v2.2.0 `issues` toolset also ships `issue_write`/`add_issue_comment`/`sub_issue_write`/`update_issue_comment`, so the four are denied after the namespace allow and gate 9 pins the set/order/flags (security-impact permission change = MADR class; the MADR-0022 2026-12-13 addendum carries the annotation, cross-referencing MADR-0011 and MADR-0002 D1) — #526
- 2026-12-14 — Consolidate the @coach persona onto `skills/coach/SKILL.md` as the coaching doctrine SSOT — Reversible documentation move that separates immutable methodology from standing personal defaults and slims the agent wrapper without changing model, temperature, or permissions; no new MADR (architecture approved in fpittelo/coach-web#437) — #494
- 2026-12-17 — Apply #543 P1–P5 accuracy, efficiency, and performance improvements to the @developer agent spec (MADR-0009 browser guardrails, gate parity, branch/CI-triage hygiene, pre-code AC grounding, workflow deduplication) — Reversible Markdown-body prompt refinement that leaves model, temperature, and permissions byte-for-byte unchanged; no new MADR (source spike #543) — #544
- 2026-12-17 — Apply #547 P1–P6 accuracy, efficiency, and performance improvements to the @code-reviewer agent spec (executable PR metadata/head-SHA/diff completeness, SSOT language-gate corrections, atomic body-only reviews, controlled TDD config exception, reciprocal KIS + finding contract, bounded MCP retry with caller-side fallback) — Reversible Markdown-body prompt refinement that leaves model, temperature, and permissions byte-for-byte unchanged; no new MADR (source spike #547) — #551
- 2026-12-17 — Define the `status::review` → `status::in-progress` rework transition after a formal `REQUEST_CHANGES` in the canonical board contract (PR author as sole owner, same issue/sprint, WIP=1 slot retained, return to review only with `main` + green current-head CI, merge only under a current-head `APPROVE`; reviewer never labels) — Clarifies MADR-0013's existing five-state lifecycle without a new status, dispatch path, or role ownership, so no new MADR (routed from #547) — #550
