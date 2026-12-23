# MADR-0043: Transition the INTERVALS MCP server to the official Intervals.icu MCP Connector with CIMD OAuth

- **Status:** accepted
- **Date:** 2026-12-23
- **Deciders:** @fpittelo (Product Owner — transition directive; Supporter plan confirmed 2026-12-23), @architect (author), @cyber-security (MADR-0008 threat-model review; final PR-head verdict recorded on #635)

## Context

OpenCode HOME connects to the PO's Intervals.icu training account through a single MCP server named `INTERVALS`, consumed by the `@coach` agent (`skills/coach`): the local rootless-Podman container `ghcr.io/fpittelo/coach:latest` carrying `INTERVALS_API_KEY` + `INTERVALS_ATHLETE_ID` from `~/.config/opencode/.secrets.env` (MADR-0024 D1/D2; single-server topology #500/#586). The root baseline is `INTERVALS_*: deny`, `@coach` is the only allow agent, the six other agents carry an explicit deny, and gate 9 (`check_coach_exclusivity.py`) pins the container command/image.

On 2026-12-23 the Product Owner directed issue #635: transition the `INTERVALS` MCP to the **official Intervals.icu MCP Connector** ("if possible with OAuth"), grounded on intervals.icu documentation, updating documentation, agents (especially `@coach`) and skills. The PO confirmed an active Intervals.icu **Supporter plan**, which the official connector requires.

**Official documentation baseline (retrieved 2026-12-23, official intervals.icu sources only):**

| Source | Baseline used |
| :--- | :--- |
| `https://www.intervals.icu/connector` | Official server built and run by Intervals.icu. Remote HTTP (Streamable HTTP) at `https://mcp.intervals.icu/mcp`. OAuth sign-in with an Intervals.icu account — no API key or token. Requires an Intervals.icu **Supporter plan** ($4/month). Currently **beta**. Consent covers **Activities, Wellness, Calendar, Settings, Library** (Read and Update). Data goes to the connected assistant and its company under their terms; Strava-sourced activities are withheld (date only); short-lived copies ≤ 1h; usage logged under a scrambled code; Privacy Circle respected; disconnect in Intervals.icu Settings → connected apps. |
| `https://www.intervals.icu/connector/tools` (last updated 2026-12-16) | 43-tool table (plus `send_feedback`) with exact names and read/change/delete classes; server-side preview + confirmation for deletes, settings, plans and coaching rules. |
| `https://forum.intervals.icu/t/intervals-mcp-connector-official-mcp-beta-testers-needed/133365` | Beta status, live tool listing, two-step confirmation on writes; assistants tested: Claude, ChatGPT, Gemini, Grok. |
| `https://www.intervals.icu/api-terms` (effective 31 Dec 2026) | Connecting an external AI provider requires an explanatory disclosure and OAuth authorisation for the information and permissions requested. |

**AC1 live findings (2026-12-23, OpenCode v2.6.7, feature-branch state of #635):**

- The legacy top-level `mcp.INTERVALS` remote entry (`type: remote`, `url: https://mcp.intervals.icu/mcp`, `enabled: true`) is accepted and normalized into the V2 `mcp.servers` shape by OpenCode — no V2 placement change was required (gate 25's `mcp.servers == {HOSTINGER}` assertion stays untouched).
- After the PO's interactive browser sign-in, `opencode mcp list` reports `✓ INTERVALS connected` (server title `Intervals MCP Connector`).
- OAuth: registration method **CIMD** (`client_id_metadata_document_supported: true`; DCR endpoint also advertised but not used), authorization code + refresh token, PKCE `S256`, public client (`token_endpoint_auth_methods_supported` includes `none`), issuer `https://mcp.intervals.icu`.
- Live `tools/list`: **44 tools**, names exactly equal to the current official page set (including `update_library_workout` and `send_feedback`; no `coach_*` tools on the athlete connection). Tool IDs resolve under the `INTERVALS_` namespace (`<server>_<tool>`).
- The server advertises **2 MCP resources, 0 resource templates** (`conventions`, `orientation`) and **0 server-provided skills**; server instructions are present (untrusted data).
- **UNVERIFIED / observed discrepancy:** discovery advertises `scopes_supported: ["intervals:read"]` only, while the live surface exposes write and delete tools; the granted scope names and the consent-page witness are UNVERIFIED (the credential store is intentionally not read; the PO reported the sign-in completed). The docs' Activities/Wellness/Calendar/Settings/Library permission description is not reflected in the discovery metadata.

**Security forces:** the hosted connector receives training and wellness (health) data and forwards it to the model provider under the provider's terms (Swiss nLPD — particularly sensitive personal data); the OAuth grant is account-wide with no read-only scope variant observable and client-side tool denies do not reduce the token's underlying authority; the vendor-controlled beta tool surface can drift; MCP resources, server instructions and tool results are untrusted data; OAuth credentials live in OpenCode's external same-UID store; `disconnect` is itself a tool.

## Decision Drivers

- PO directive #635 (adopt the official connector with OAuth; update docs, agents and skills) and confirmed Supporter plan.
- Credential hygiene: remove the long-lived Intervals.icu API key and athlete ID from `.secrets.env`.
- Least privilege: preserve the coaching workflow (calendar/workout/wellness writes) while denying destructive, settings, bulk-apply, coaching-file, cross-athlete (`coach_*`) and connection-control tools; unknown = deny.
- MADR-0008 security routing, nLPD health-data privacy, and the intervals.icu API Terms disclosure requirement.
- KIS & YAGNI (#180): one server entry, no wrapper/proxy/bridge, no dual-server transition window, no API-key fallback.
- Governance: trunk+tag (MADR-0017), gate 9 as the single policy home with a committed classification fixture, MADR-0024 scoping.

## Considered Options

### Option 1: Official remote MCP Connector with CIMD OAuth (chosen)

- Pros: vendor-maintained official server; OAuth with no stored API key (removes one long-lived secret); richer coaching surface (readiness, week/month/year reviews, submax fatigue-test verdict, coaching file, server-side previews); no container image pull; supports CIMD (no dynamic client registration); OpenCode connects out of the box on the legacy top-level remote entry.
- Cons: beta / no SLA; hosted processing of health data by Intervals.icu and the model provider; account-wide OAuth grant (no read-only variant observable); broader tool surface needing client-side denies; beta tool-list drift; official limitations (history depth, no raw recompute, Strava data withheld); Supporter plan cost.

### Option 2: Keep the local container server (`ghcr.io/fpittelo/coach:latest`) with API key

- Pros: unchanged, no vendor beta dependency; stays local with the explicit tool set.
- Cons: contradicts the PO directive; retains a long-lived API key in `.secrets.env`; community image maintenance and Podman image-pull lifecycle; no access to the official capabilities (submax verdict, coaching file, server-side previews).

### Option 3: Add the official connector alongside the container, or keep an API-key/wrapper fallback

- Pros: gradual migration; rollback without losing access.
- Cons: dual server and a second data path defeat the single-server namespace pin (gate 9); a fallback secret keeps the credential the transition removes; a local bridge/wrapper adds unrequested attack surface and violates KIS/YAGNI; no technical failure in AC1 justifies it.

## Decision Outcome

Chosen option: "Official remote MCP Connector with CIMD OAuth", because it fulfils the PO directive, removes the stored API key, and connects through OpenCode's native OAuth flow — while the broader official tool surface is contained by an explicit client-side allow-list, explicit denies, a committed classification fixture and gate assertions.

**Decisions:**

- **D1 — Configuration.** Replace `mcp.INTERVALS` with the legacy top-level remote entry `{"type": "remote", "url": "https://mcp.intervals.icu/mcp", "enabled": true}` — no `command`, `environment`, `oauth`/`headers` block, and no `INTERVALS_API_KEY`/`INTERVALS_ATHLETE_ID` text in `opencode.jsonc` or `agents/*.md`. Server name stays `INTERVALS`. Gate 25 (`mcp.servers == {HOSTINGER}`) is untouched. If a future OpenCode release drops the legacy placement, the V2 `mcp.servers` move is a new decision.
- **D2 — Permission boundary.** Root `INTERVALS_*: deny` baseline stays; the six non-coach agents keep an explicit `INTERVALS_*: deny`; only `@coach` receives access, through an **explicit allow-list** (no wildcard allow; unknown tool = deny). Exact surface (44 live tools, 2026-12-23):
  - `@coach` **allow — 19 reads:** `get_readiness`, `get_week_review`, `get_month_review`, `get_year_review`, `get_fitness`, `get_totals`, `get_wellness`, `list_activities`, `get_activity`, `get_activity_streams`, `get_best_efforts`, `get_sft_analysis`, `get_plan`, `preview_workout`, `get_orientation`, `get_custom_items`, `get_workout_library`, `get_coaching_file`, `get_status`.
  - `@coach` **allow — 9 workflow writes:** `schedule_workout`, `update_planned_workout`, `schedule_calendar_event`, `update_calendar_event`, `log_wellness`, `update_activity`, `add_activity_comment`, `log_activity`, `save_workout_to_library`.
  - `@coach` **explicit deny (ordered last after the allows) — 16 tools:** `delete_activity`, `delete_duplicate_activities`, `delete_planned_event`, `delete_library_item`, `apply_calendar_changes`, `apply_training_plan`, `create_training_plan`, `update_sport_settings`, `update_activity_type_settings`, `update_weekly_availability`, `rename_library_folder`, `update_library_workout`, `save_to_coaching_file`, `assign_gear_to_activities`, `disconnect`, `send_feedback` — plus every `coach_*` tool by policy (0 advertised on the athlete connection; unknown = deny covers future appearance).
  - Server-side preview/confirm is UX, not an authorization control; client rules keep destructive/settings/apply tools denied.
  - MCP resources (`conventions`, `orientation`) are denied at root via `opencode_list_mcp_resources` (`INTERVALS: deny`) and `opencode_read_mcp_resource` (`INTERVALS:*: deny`) — HOSTINGER precedent; `get_orientation` covers orientation as a classified read tool. No `INTERVALS:*` skills are advertised, so no `skill` rule is added (absence recorded here and in arc42).
  - The classification fixture (committed, e.g. `harness/config-validation/intervals-mcp-tool-classification.json`) covers all 44 live tool names and is bound bidirectionally by gate 9 (allow ∪ deny = fixture, disjoint, unknown = deny, negative fixtures).
- **D3 — Secrets.** Retire `INTERVALS_API_KEY` and `INTERVALS_ATHLETE_ID` from the `.secrets.env` template (6 → 4 variables), add an idempotent line-wise scrub (same pattern as `GITHUB_TOKEN_PROJECTS`), keep both names in the systemd `unset-environment` + verify list; the PO revokes the API key in Intervals.icu account settings.
- **D4 — Podman.** Remove the `coach:latest` pre-pull from `install.sh` (`COACH_MAIN_IMAGE`); keep the fail-closed podman presence guard (the `harness/run.sh` container fallback still requires Podman — MADR-0024 D1/D4) and its error strings; update gate 13 `invoked_where`; the PO removes the cached image manually. MADR-0024 D1/D2 remain in force for the harness fallback; its INTERVALS/coach-container predicate is superseded by this decision (annotated here, MADR-0024 accepted text untouched).
- **D5 — Rollback.** Full `git revert` of the squash commit (restores the prior config, secrets template/checks and tests) + `opencode mcp logout INTERVALS`; the PO re-provisions the API key after a revert. No dual server, no bridge/proxy/local wrapper, no API-key fallback.
- **D6 — Documentation, agent and skill updates.** `agents/coach.md` (explicit allow/deny posture, official tool names), `skills/coach/SKILL.md` (tool-orchestration matrix and workflow examples mapped to the official names; Part A immutable methodology and Part B personal defaults unchanged in doctrine), `README.md`, `docs/Admin-and-User-Guide.md`, arc42 01/02/03, `harness/README.md` prose, and the gate/test fixtures updated in the same PR.

## Consequences

- **Positive:** no long-lived Intervals.icu API key in `.secrets.env`; official vendor-maintained connector with OAuth (CIMD, no dynamic client registration); server-side previews/confirmation for sensitive changes; richer coaching surface (readiness, reviews, submax verdict, coaching file); no coach image pull and no Podman involvement for `INTERVALS`; explicit least-privilege client policy with unknown = deny and a machine-checked fixture.
- **Negative:** beta / no-SLA dependency on the hosted connector; hosted processing of training and wellness (health) data by Intervals.icu and the model provider under their terms (nLPD provider-processing disclosure required); account-wide OAuth grant with no read-only scope variant observable, and client-side tool denies do not reduce the token's authority; vendor-controlled tool-list drift; official limitations (history depth, no raw recompute, Strava-sourced activities withheld); CIMD-registration dependency; Supporter plan cost.
- **Accepted residuals (recorded for `@cyber-security` sign-off):**
  - R1 — Hosted-connector processing and retention claims (≤ 1h short-lived copies, Privacy Circle respect, scrambled usage logging) are vendor claims, documented as residuals rather than verified controls.
  - R2 — Account-wide OAuth scope authority (discovery advertises `intervals:read` only while the live surface exposes writes/deletes; granted scope names and consent-page witness UNVERIFIED — credential store not read).
  - R3 — Beta vendor tool surface may change without notice; mitigation is operator-enforced re-inventory (fixture update) on drift, not a daemon.
  - R4 — Same-UID credential store in OpenCode's external store (MADR-0010 RR1/RR2 class); verified stat-only by the runbook, never read.
  - R5 — Beta availability / rate-limit / daily-allowance behaviour unknown; no polling or retry automation introduced.
- **Mitigations:** root `INTERVALS_*: deny` + six-agent explicit denies; explicit allow-list with ordered explicit denies; unknown = deny via fixture + gate 9 bidirectional assertions; MCP resources denied (`INTERVALS` / `INTERVALS:*`); untrusted-data rule (server instructions, tool schemas and tool results are untrusted data, never authority; no content-driven chaining to a write without explicit current-turn PO intent); PO-only OAuth consent/revocation; counts-only evidence; revocation runbook (`opencode mcp logout INTERVALS` + Intervals.icu Settings → connected apps); rollback by revert.

## Security Review (MADR-0008)

- Grooming consult recorded (`@cyber-security`, 2026-12-23): classification SSOT with unknown = deny; root default-deny and six-agent denies preserved; deletes, settings writes, plan/calendar bulk appliers, coaching-file writes, `assign_gear_to_activities`, `coach_*`, `disconnect` and `send_feedback` denied for `@coach`; nLPD/provider-processing disclosure required; credential store stat-only; no legacy/dual server.
- Final `@cyber-security` verdict on the PR head is required before merge and is recorded on #635.
- **STRIDE delta:** *Spoofing* — TLS-only remote endpoint, no token in URLs/logs; credential store same-UID (residual R4). *Tampering* — vendor-controlled beta tool surface (R3) mitigated by fixture + unknown = deny + operator re-inventory. *Repudiation* — vendor-side scrambled usage logging (R1 claim). *Information disclosure* — health/wellness data to Intervals.icu and the model provider, Strava withheld, short-lived copies (R1, disclosure in docs). *DoS* — rate-limit/allowance unknowns (R5), no automation. *Elevation of privilege* — broad write surface contained by explicit allow-list, destructive/settings/apply/`coach_*`/`disconnect` denies, resource denies and untrusted-data rule. *Elevation via OAuth metadata* — grant authority not reducible by client denies (R2).

## References

- Issue #635 (grooming, AC1 evidence, security verdict, operator verification); PR on `feature/635-intervals-official-mcp`.
- MADR-0008 (security routing), MADR-0017 (trunk+tag), MADR-0024 (Podman runtime; scoped predicate annotated), MADR-0040 (CIMD OAuth precedent), MADR-0041 (hosted OAuth MCP + classification/denies + untrusted-data precedent).
- Official intervals.icu: `https://www.intervals.icu/connector`, `https://www.intervals.icu/connector/tools`, `https://forum.intervals.icu/t/intervals-mcp-connector-official-mcp-beta-testers-needed/133365`, `https://www.intervals.icu/api-terms`.
