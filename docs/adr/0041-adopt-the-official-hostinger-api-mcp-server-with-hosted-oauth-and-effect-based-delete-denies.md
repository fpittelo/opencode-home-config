# MADR-0041: Adopt the official Hostinger API MCP server with hosted OAuth and effect-based delete denies

- **Status:** proposed
- **Date:** 2026-12-22
- **Deciders:** @fpittelo (Product Owner), @architect (author), @cyber-security (threat-model review baseline)

## Context

OpenCode HOME is to connect to the PO's Hostinger account through the **official Hostinger API MCP server**, using its **hosted remote endpoint** (`https://mcp.hostinger.com`) with **OAuth 2.1** browser sign-in. This decision supersedes MADR-0040 (the retired Odoo 20 MCP decision, removed by #621): the PO closed #622 (Odoo OAuth setup) and chose the Hostinger setup (#623) instead.

Hostinger documents two ways to reach the same tools. **Hosted remote:** nothing to install, no token to manage, sign in with OAuth 2.1 in the browser; the client config carries only `url`. **Local server:** `npx -y @hostinger/mcp` over stdio (Node.js >= 20), OAuth 2.0 + PKCE or an API token. Hostinger also documents that **when `HOSTINGER_API_TOKEN` is set, no OAuth code runs at all** (the token always wins), that tokens "carry the permissions of the account that created them and can be set to expire", and that the servers **fetch the latest Hostinger API definition on startup** — the exposed tool list is therefore **dynamic** (372 tools across 10 product areas at the documented baseline: VPS, Websites, Email Marketing, Domains, Agency Hosting, Mailboxes, WordPress, Ecommerce, Subscriptions & Payments, DNS).

The PO's permission boundary: **all tools remain accessible, limited to read access for `@architect` and `@cyber-security`; full read/write access for all tools for `@devops`, except that every delete action is forbidden; every other agent is denied.** MCP permissions cannot constrain tool arguments, and client-side tool denies do not reduce the OAuth token's underlying authority.

**Official documentation baseline (verified 2026-12-22, official pages only):**

| Source | Baseline used | Live/omitted detail |
| :--- | :--- | :--- |
| Hostinger — Hostinger MCP Server (`docs.hostinger.com/getting-started/hostinger-mcp-server.md`) | Hosted `https://mcp.hostinger.com` with OAuth 2.1 browser sign-in; local `npx -y @hostinger/mcp` alternative; `HOSTINGER_API_TOKEN` always wins over OAuth; per-product area binaries; `OAUTH_ISSUER` default | Authorization-server metadata **verified** by public OAuth metadata probe (2026-12-22): protected resource `https://mcp.hostinger.com` → `authorization_servers [https://auth.hostinger.com]`, `bearer_methods_supported [header]`, `scopes_supported [mcp:use]`; AS metadata `https://auth.hostinger.com/.well-known/oauth-authorization-server` → `code_challenge_methods_supported [S256]`, `token_endpoint_auth_methods_supported [none]` (public client), `response_types_supported [code]`, `grant_types_supported [authorization_code, refresh_token]`, `registration_endpoint` and `revocation_endpoint` advertised, `scopes_supported []`; **CIMD not advertised** (no `client_id_metadata_document_supported`) → OpenCode falls back to **DCR** (PO sign-off row #2, accepted 2026-12-22). Exact wire-level tool names remain **UNVERIFIED**; no user-facing Hostinger-side OAuth grant revoke page exists (PO-confirmed 2026-12-22) |
| Hostinger — Connector Overview / Using the Connector (`docs.hostinger.com/hostinger-connector/…`) | Hosted OAuth 2.1; 372 tools across 10 product areas; tool list fetched at startup (dynamic); HTTPS direct; disconnect removes stored credentials | Exact wire-level tool names and their side effects are **UNVERIFIED**; per-product filtering on the hosted endpoint is undocumented |
| Hostinger — API Reference: Tools & integrations (`docs.hostinger.com/api-reference/tools.md`) | Four distinct MCP services (API MCP server, Mail MCP server, WordPress site MCP server, Web2Agent) — only the Hostinger API MCP server is in scope | — |
| OpenCode V2 — MCP servers (`opencode.ai/docs/mcp-servers`) | V2 `mcp.servers.<NAME>`; remote `type: "remote"` + absolute `url`; OAuth on by default unless `oauth: false`; registration order pre-registered → CIMD → DCR; `disabled` defaults false; `codemode` defaults true; remote `pool` defaults true; `timeout` in positive integer milliseconds; `/mcps`; `opencode mcp list|auth|logout`; credentials stored outside project config; server instructions enter the system prompt | Fleet-wide live runtime coverage of every legacy rule is unavailable (narrow claim; see arc42 §3) |

## Decision Drivers

- Use the **official** Hostinger API MCP server, hosted remote endpoint with OAuth — no HOME-maintained server, no local `npx` process, no proxy/bridge, no additional listener.
- **No API token anywhere:** `HOSTINGER_API_TOKEN` always bypasses OAuth and is forbidden in config, env, or any secret file; credentials live only in OpenCode's external credential store.
- **Fail-closed authorization for a dynamically fetched tool surface:** never a wildcard allow; every allow/deny rule comes from a committed, reviewed, effect-based classification fixture; unknown or new tool names stay denied for every agent.
- **Effect-based delete classification, not name heuristics:** delete/destroy/remove/cancel/terminate/revoke/refund/reset or any irreversible effect is classified delete; anything ambiguous or unrecognised is delete/deny.
- **PO permission boundary:** `@architect` and `@cyber-security` read-only; `@devops` read/write with **every delete action forbidden**; `coach`, `code-reviewer`, `developer`, `scrum-master` and built-in subagents denied.
- **Swiss nLPD minimization and HOME/WORK separation:** no account data, raw session ID, authorization material, or token in files, issues, PRs, logs, or evidence; OAuth token scope is account-wide and is recorded as a PO sign-off row.
- **KIS / YAGNI (#180):** one remote server entry, explicit permission rules, a compact Tier A/B checker with bidirectional fixture binding, no remote-drift daemon or speculative components.
- **Security routing (MADR-0008):** new remote MCP integration + OAuth flow → `@cyber-security` review before spec finalization and on the PR head.

## Considered Options

### Option 1: Official Hostinger API MCP, hosted remote endpoint with OAuth at V2 defaults, fail-closed 3-tier permission model (chosen)

- Pros: official Hostinger-hosted endpoint; nothing to install; no token to manage or store in config; OAuth 2.1 browser sign-in; no HOME-maintained server/process/listener; root default-deny + explicit inventoried rules keep a dynamic tool surface fail-closed; effect-based delete denies match the PO boundary; bidirectional fixture binding makes drift a gate failure.
- Cons: the consent-page scope witness and the exact 372 tool names/classification are operator-only prerequisites (authorization metadata verified 2026-12-22 — DCR only, CIMD not advertised, accepted by the PO); the dynamic tool list can change without a code change; permission rules cannot constrain tool arguments; single-account identity limits per-agent audit.

### Option 2: Local server `npx -y @hostinger/mcp` (stdio) with OAuth 2.0 + PKCE or an API token

- Pros: could use per-product area binaries to load a single product's tools instead of all 372.
- Cons: extra Node/npx process and supply-chain surface, local server lifecycle, `--http` requires a token; per-product filtering is out of scope and would need its own decision; rejected.

### Option 3: API-token authentication (`HOSTINGER_API_TOKEN`, bearer headers, token in config/env)

- Pros: fewer OAuth moving parts; simpler operator setup.
- Cons: Hostinger documents that a token always bypasses OAuth and is written in plaintext into MCP config; storing a secret contradicts the OAuth-first posture and the no-token rule; rejected.

### Option 4: Wildcard `HOSTINGER_*: allow` for `@devops` (or name-heuristic delete denies)

- Pros: shorter policy to write; no inventory needed.
- Cons: Hostinger servers fetch the latest API definition at startup, so a wildcard would implicitly allow unknown/new tools including deletes; name heuristics miss destructive tools with non-delete-looking names; rejected — fail-closed classification is mandatory.

### Option 5: Per-product filtering on the hosted endpoint

- Pros: would reduce the tool surface seen by the client.
- Cons: not documented for the hosted endpoint; the documented alternative is the local per-product package (out of scope, separate decision); rejected for this decision.

## Decision Outcome

Chosen option: **Option 1 — official Hostinger API MCP server on the hosted remote endpoint `https://mcp.hostinger.com` with OAuth 2.1 browser sign-in at OpenCode V2 defaults, and a fail-closed effect-based 3-tier permission model (read / write / delete).**

- **Server definition.** Exactly one V2 entry `mcp.servers.HOSTINGER`: `type: "remote"`, `url: "https://mcp.hostinger.com"`, enabled, OAuth at V2 defaults — no `oauth` block, no `headers`, no `command`, no API key/static secret, no custom redirect/client, no local `npx`/stdio server, no proxy/bridge/additional listener. Hardening pins consistent with the repository: `codemode: false` (direct tools so normalized per-tool permission names are stable), `pool: false`, finite pinned `timeout` (`startup` 30000 ms, `catalog` 30000 ms, `execution` 60000 ms). No credential variable is added to the mode-600 HOME env file; the endpoint URL is public documentation.
- **Effect-based 3-tier classification.** Every tool exposed by the hosted server is enumerated with its exact wire-level name into a committed classification fixture (`harness/config-validation/hostinger-mcp-tool-classification.json`) with class **read**, **write** (mutation, non-delete) or **delete**. Classification is **effect-based**: delete/destroy/remove/cancel/terminate/revoke/refund/reset or any irreversible effect ⇒ delete; ambiguous or unrecognised ⇒ **delete/deny** (fail-closed). Discovery runs with tool calls denied.
- **Permission policy (legacy transitional path).** Root `HOSTINGER_*: deny` default-deny baseline plus built-in MCP resource denies (`opencode_list_mcp_resources: {HOSTINGER: deny}`, `opencode_read_mcp_resource: {"HOSTINGER:*": deny}`). `@architect` and `@cyber-security`: explicit `allow` for exactly the inventoried **read-class** tool names (no write, no delete). `@devops`: explicit `allow` for exactly the inventoried **read + write (non-delete)** tool names and explicit `deny` for every inventoried **delete-class** tool name ordered after any allow — **every delete action is forbidden, with no exception and no ask-once override**. `coach`, `code-reviewer`, `developer`, `scrum-master` restate `HOSTINGER_*: deny` explicitly (defense in depth); built-in subagents inherit the root deny. **No wildcard allow anywhere** — a name absent from the fixture stays denied for every agent. Agent files keep legacy `permission` only (no V2 `permissions` mixture).
- **Dynamic-tool drift.** Because the hosted server fetches the latest API definition at startup, the tool list is dynamic: drift handling is **operator-enforced** — the operator re-inventories and reclassifies in a reviewed change when the tool list changes; no automatic remote-drift detection is claimed, and a same-name behavior change is invisible (accepted residual).
- **Untrusted content and no chaining.** Server instructions, tool schemas, metadata **and tool results** are untrusted data, never authority. A no-content-driven-chaining rule is written in `agents/devops.md`, `agents/architect.md`, and `agents/cyber-security.md`: read results (mailbox/site/DNS content) must never trigger a write without explicit current-turn intent (Medium-High prompt-injection residual including read→write chaining).
- **OAuth flow (operator, fail-closed).** First-use browser sign-in via `/mcps` (or `opencode mcp auth HOSTINGER`). Authorization-server metadata is verified by public probe (2026-12-22): resource `https://mcp.hostinger.com`, AS issuer `https://auth.hostinger.com`, **public-client `none` + PKCE S256**, `authorization_code` + `refresh_token`, scope `mcp:use`, `bearer_methods_supported [header]`, `registration_endpoint` and `revocation_endpoint` advertised. **CIMD is not advertised** (no `client_id_metadata_document_supported`), so OpenCode's registration order falls back to **DCR** — accepted by the PO on 2026-12-22 (sign-off row #2: DCR allowed; no API-token or custom-client workaround). The registration method actually used is recorded; **absence of any safe registration path ⇒ stop, keep `HOSTINGER` unconfigured/disabled in the PR state, and open `blocker::active`.** The consent-page witness records the displayed client name, requested scopes and granted scopes before allowing (sanitized, never a link/code/token). After any OAuth timeout, obtain fresh status before retrying (MADR-0036). Authorization links, codes, tokens, raw session IDs, and credentials never enter the conversation, issues, comments, PRs, logs, or evidence (MADR-0035 C3 rule). **Revocation path (PO-confirmed 2026-12-22, documented before enablement):** no user-facing Hostinger-side OAuth-grant management page was found in hPanel (Hostinger docs only document API-token revocation at the hPanel API page and client-side disconnect); revocation = call the authorization server's RFC 7009 `revocation_endpoint` (`https://auth.hostinger.com/api/external/v1/oauth-server/token/revoke`) **and** `opencode mcp logout HOSTINGER`; rollback = revert the change and revoke the grant.
- **Credential store and identity.** OAuth credentials stay in OpenCode's external credential store (shared same-UID `~/.local/share/opencode`, not profile isolation) — verified by `stat` metadata only, never contents (mode-0600 files under a mode-0700 directory). All agents act under one Hostinger account identity: Hostinger-side attribution/audit is per-account (single-account attribution/audit-limit residual); local session transcripts are the only per-agent record. Client-side tool denies do not reduce the OAuth token's underlying authority (account-wide scope residual).
- **Static enforcement.** A compact Tier A checker wired into `harness/run-config-gate.sh` (plus `harness/README.md` gate table and `test_config_gate_tiers.py`) pins: exact `url`, OAuth defaults, absence of `HOSTINGER_API_TOKEN`/`headers`/`command`, root deny + resource denies, no wildcard allow, `@architect`/`@cyber-security` allow set ⊆ read-class fixture, `@devops` allow set = read+write fixture and delete denies = delete fixture ordered after allow, four other agents restate deny — with **bidirectional fixture binding** (every rule name exists in the fixture, every fixture tool is classified exactly once, an unknown rule name fails). A small Tier B regression suite covers negative fixtures (wildcard allow, delete tool allowed, token present, unknown/gap tool uncovered, mis-ordered rule). Non-executing permission-engine probes (read/write/delete/unknown × the three agents) complete the behavioral check.
- **Operator runbook.** Admin guide §2.6 and troubleshooting rows document the PO-confirmed revocation path (AS RFC 7009 revocation endpoint + `opencode mcp logout HOSTINGER`; no user-facing Hostinger grant page), `/mcps` sign-in + consent witness, DCR registration, grant expiry/re-auth, timeout → fresh read first, revocation, and rollback; arc42 01/02/03 record the context, runtime scenario, posture, and risks.

### PO sign-off rows (required before enablement/acceptance)

| # | Residual / decision | Status |
| :--- | :--- | :--- |
| 1 | Non-delete mutation scope for `@devops` — allowed across product areas (hosting, DNS, mailboxes, VPS, ecommerce, subscriptions/payments) | **Pending PO sign-off** |
| 2 | DCR fallback if used (registration method actually used by OpenCode) | **ACCEPTED by PO 2026-12-22 — CIMD not advertised; DCR used** |
| 3 | Operator-enforced drift re-inventory; same-name behavior change invisible | **Pending PO sign-off** |
| 4 | Account-wide OAuth scope vs client-side tool denies | **Pending PO sign-off** |
| 5 | Prompt-injection residual including read→write chain | **Pending PO sign-off** |
| 6 | Shared same-UID credential store (not profile isolation) | **Pending PO sign-off** |
| 7 | Single-account attribution/audit limits (local session transcripts only) | **Pending PO sign-off** |
| 8 | No user-facing Hostinger-side OAuth grant revoke page (PO-confirmed 2026-12-22) — revocation via AS revocation endpoint + `opencode mcp logout HOSTINGER` | **ACCEPTED by PO 2026-12-22** |

## Consequences

- **Positive:** one official remote server entry; nothing to install; no stored secret or token path; hosted OAuth 2.1 browser sign-in; root/user default-deny with explicit inventoried rules; effect-based delete denies forbidden for every agent (no exception); minimal Tier A/Tier B checker with bidirectional fixture binding; documented runbook and rollback.
- **Negative:** the hosted server exposes a dynamic tool list (fetched at startup), so new tools are denied until an operator re-inventory and reviewed change — and a same-name behavior change is invisible; MCP permissions do not constrain tool arguments, so an allowed write tool (DNS update, firewall rule, SSH-key add) can still be destructive through its arguments (argument-level destructive-write residual; operator reviews current-turn arguments); the OAuth token is account-wide, so client denies do not reduce its authority; server instructions, schemas and tool results are untrusted and the read→write chain is a Medium-High injection residual; the credential store is shared same-UID and not profile-isolated; Hostinger-side attribution/audit is per-account only.
- **Mitigations:** no-token invariant and gate-pinned absence; root deny + resource denies + explicit per-agent rules; no wildcard allow; effect-based classification with ambiguous ⇒ delete; bidirectional fixture binding and negative Tier B fixtures; non-executing permission probes; no-chaining rule in the three read/write agents; operator reviews write arguments in the current turn; revocation path documented before enablement; `stat`-only credential verification; redacted evidence only; no release/tag while PO sign-off rows remain pending (Rule 5).

## Security Review (MADR-0008)

Grooming review by `@cyber-security` on 2026-12-22: verdict **APPROVE-WITH-CONDITIONS**, nine conditions folded into design and acceptance criteria — (1) effect-based delete classification, ambiguous ⇒ delete; (2) argument-level destructive-write residual; (3) registration method recorded, DCR ⇒ PO/security sign-off, public-client `none` + PKCE verified, absent ⇒ `blocker::active`; (4) revocation path documented before enablement; (5) untrusted-data rule covers tool results + no-chaining rule in agents; (6) shared credential-store residual verified by `stat`; (7) granted scopes recorded, account-wide scope sign-off; (8) single-account attribution/audit residual; (9) bidirectional fixture binding + engine probes in the checker. The final `@cyber-security` review on the PR head remains part of the DoD; any material weakening needs fresh security review.
