# MADR-0040: Configure the official Odoo 20 MCP server with CIMD OAuth and metadata-only access

- **Status:** superseded (superseded by MADR-0041)
- **Date:** 2026-12-20
- **Deciders:** @fpittelo (Product Owner), @architect (author), @cyber-security (threat-model review baseline)

## Context

OpenCode HOME is to connect to the **official Odoo 20 MCP server** built into an Odoo database at the remote endpoint `<database_url>/mcp` — not a community connector, local bridge, or HOME-maintained server. The slice must be tightly bounded: metadata lookup only, no business-record retrieval, no writes, no extra server actions, and no broad Odoo access.

The secure activation order is mandatory: **configure disabled → verify CIMD/OAuth metadata, internal account/ACL, token storage, and exact tool inventory → obtain PO/security acceptance → enable → PO interactive `/mcps` grant with a finite expiry → one redacted `Get Fields` on `res.partner`**. Any failed prerequisite keeps `ODOO` disabled and opens `blocker::active`; it never triggers a weaker fallback. Odoo documents OAuth only for internal users (portal users require an API key) and warns that Dynamic Client Registration (DCR) lets any MCP client register; this slice has **no API-key or DCR fallback**. Only OpenCode's official CIMD metadata URL `https://opencode.ai/oauth/opencode/client.json` is approved on the Odoo side.

**Official documentation baseline (verified 2026-12-20, official pages only):**

| Source | Baseline used | Live/omitted detail |
| :--- | :--- | :--- |
| Odoo 20 — AI MCP server (`odoo.com/documentation/20.0/applications/productivity/ai/mcp_server.html`) | Remote `<database_url>/mcp` endpoint; OAuth recommended and internal-users-only; Settings → Integrations → MCP OAuth CIMD allowlist and DCR warning; grant expiry selection; five default tools; `Available in MCP`; revocation via My Preferences → Security key deletion | Live authorization-server metadata, exact grant-expiry choices, and Odoo server instructions are **UNVERIFIED** |
| Odoo 20 — Available MCP tools (`.../ai/mcp_server/mcp_tools.html`) | Purposes and suggested Readonly labels for the five default tools (Readonly is a client hint, not a security boundary) | Exact wire-level MCP tool identifiers for the five defaults are **UNVERIFIED** |
| Odoo 20 — AI server actions (`.../ai/server-actions.html`) | `Available in MCP` exposure and tool execution without additional user approval | Server-action inventory beyond the five defaults is **UNVERIFIED** |
| Odoo 20 — Access rights (`.../general/users/access_rights.html`) | Internal User/Administrator/Light roles; model ACLs and record rules; administrator/superuser risk | Selected account role/ACL/record-rule reach is **UNVERIFIED** |
| OpenCode V2 — MCP servers (`opencode.ai/docs/mcp-servers`) | V2 `mcp.servers`; `disabled` not `enabled`; `codemode` defaults true; remote `pool` defaults true; `timeout` in positive integer milliseconds; OAuth defaults on; CIMD vs DCR vs pre-registered client registration order; `/mcps`; `opencode mcp list/auth/logout`; raw session-ID metadata; server instructions enter the system prompt when tools are allowed/asked; `list_mcp_resources`/`read_mcp_resource` actions | `<database_url>` host, live OAuth discovery and real tool/resource/prompt inventory are **UNVERIFIED** |
| OpenCode V2 — Permissions (`opencode.ai/docs/permissions`) | Ordered last-match-wins rules; legacy `permission` vs V2 `permissions` distinction; `opencode_list_mcp_resources` / `opencode_read_mcp_resource` actions and resources | Fleet-wide live runtime coverage of every legacy rule is unavailable (narrow claim; see arc42 §3) |

## Decision Drivers

- Use the official Odoo-hosted remote MCP endpoint with fail-closed CIMD-only OAuth; no community connector, bridge, proxy, container, listener, API key, static secret, or DCR.
- Keep the server disabled-by-default and preserve unrelated legacy MCP entries and permissions; mix legacy MCP entries with V2 `mcp.servers` without migrating other servers or mixing V2 `permissions` into legacy agent files.
- Least authority: root and all agents deny `ODOO_*` and Odoo MCP resources; only exact metadata identifiers may become `ask` (once) for `@architect` after operator discovery; Search/Read group/MCP Retrieve initial context/writes/navigation/generated actions/unknown tools stay denied everywhere.
- Swiss nLPD minimization and HOME/WORK separation: no real domain/user/business payload/session ID/authorization material/token in files or evidence; OAuth credentials stay in OpenCode's external credential store, never the HOME env file.
- KIS / YAGNI (#180): one disabled-by-default server entry, narrow legacy permission rules, deterministic fixture and Tier A/B gates, no speculative components.

## Considered Options

### Option 1: Official Odoo 20 remote MCP with CIMD-only OAuth, disabled until staged acceptance (chosen)

- Pros: official server hosted by Odoo; no HOME-maintained server; no stored API key; CIMD identifies OpenCode without DCR; default-off plus exact tool policy keeps the slice bounded; Odoo-side revocation and local logout exist.
- Cons: live prerequisites (CIMD metadata, PO OAuth grant, internal-user ACL evidence) are operator-only; exact wire IDs require discovery; server instructions remain a Medium residual until accepted/remediated.

### Option 2: API-key authentication

- Pros: fewer OAuth moving parts; simpler operator setup.
- Cons: requires copying/storing a secret and contradicts the OAuth-first, no-API-key-fallback requirement; Odoo documents portal users only for API keys but the selected HOME account is internal; rejected.

### Option 3: Community Odoo MCP connector, local `npx`/`mcp-remote` bridge, proxy, or custom HOME server

- Pros: could work with older deployments or simulate features.
- Cons: out of scope, supply-chain and listener/process surface, not the official Odoo-hosted endpoint; rejected.

### Option 4: Allow DCR or enable the server/API-key path while verifying prerequisites

- Pros: shorter path to a live connection.
- Cons: DCR lets any MCP client register; enabling before CIMD/account/ACL/store/inventory acceptance violates the mandatory activation order; rejected — failure remains disabled and blocked.

## Decision Outcome

Chosen option: **Option 1 — official Odoo 20 remote MCP with CIMD-only OAuth, configured disabled-by-default and activated only through the mandatory staged sequence**.

- **Server definition.** Exactly one V2 entry `mcp.servers.ODOO`: `type: "remote"`, `url: "{env:ODOO_DATABASE_URL}/mcp"` (only the HTTPS database base URL, without trailing slash, is provided by the PO in the mode-600 HOME profile environment file; no real domain/database identifier is committed), `disabled: true`, `codemode: false`, `pool: false`, and a finite pinned timeout (`startup` 30000 ms, `catalog` 30000 ms, `execution` 60000 ms). No `oauth`, custom `redirect_uri`, `client_id`/`client_secret`, static bearer `headers`, local `command`/`environment`/`cwd`, proxy, container, or additional listener is configured. Unrelated legacy MCP entries stay unchanged; no other V2 server is added or migrated.
- **Permission scope (legacy transitional path).** Root `permission` and every committed agent deny `ODOO_*` (built-in subagents inherit the root deny) and explicitly deny the built-in MCP resource list/read actions for ODOO using the legacy nested resource map (`opencode_list_mcp_resources: {ODOO: deny}`, `opencode_read_mcp_resource: {"ODOO:*": deny}`). Agent files keep legacy `permission` only (no V2 `permissions` mixture). Exact tool-level wire IDs are **not invented**: while the committed fixture has `wire_ids_verified: false`, any `ODOO_<id>` key fails the gate. After operator discovery with calls denied maps all five default tools and marks the fixture verified, only `@architect` may hold exact `ask` rules (approval once) for the exact `Get Models` and `Get Fields` identifiers after `ODOO_*: deny`; no standing `allow` or saved Always rule is permitted. `Search`, `Read group`, `MCP Retrieve initial context`, all writes, navigation, generated/server actions, unknown tools, and Odoo resource list/read remain deny for every agent, including `@architect`. MCP permissions cannot constrain model/record/domain/field arguments; the operator reviews each model argument and current-turn intent, with no content-driven chaining or implicit follow-on authorization. No additional `Available in MCP` server action is enabled; prompts are unused and elicitation is rejected/cancelled.
- **Fail-closed CIMD-only OAuth.** While disabled, the operator verifies that the discovered authorization metadata supports CIMD and a public client (`token_endpoint_auth_methods_supported` includes `none`; sanitized facts only), approves only `https://opencode.ai/oauth/opencode/client.json` in Odoo Settings → Integrations → MCP OAuth, keeps DCR off, and confirms no dynamic client was created. PO sign-in uses `/mcps` with a finite grant expiry; after any timeout, fresh status is read (`opencode mcp list` or `/mcps`) before retrying. If CIMD cannot negotiate without DCR, a custom redirect, or an API key, `ODOO` stays disabled with `blocker::active`. Authorization links, callback URLs, codes, tokens, secrets, and credentials never enter the conversation, issue, comments, PR, logs, or evidence.
- **Identity, storage and privacy.** The PO selects a dedicated or explicitly accepted named internal Odoo user; only sanitized role/company/ACL/record-rule classification is recorded. An administrator/superuser account or unestablished reach requires explicit PO acceptance or a stop. Token scope beyond the selected user's Odoo ACLs/record rules is **UNVERIFIED** and is not probed outside MCP; OpenCode tool denies do not reduce the token's underlying authority. OAuth credentials stay in OpenCode's external credential store (never the HOME env file); the mode-600 files under a mode-700 directory fail-closed baseline is verified by metadata/stat only, never contents. The shared same-UID `~/.local/share/opencode/auth.json` / `mcp-auth.json` HOME/WORK residual is recorded (not profile isolation). V2 may send raw session-ID metadata to Odoo and Odoo may log it; raw IDs are excluded from evidence.
- **Metadata-only validation.** This slice retrieves no actual business records. After prerequisites and PO/security residual acceptance, the only live data-plane call is one operator-approved `Get Fields` invocation for the standard `res.partner` model returning schema metadata only — no `Search`, `Read group`, record read/export, or write. The canonical validation route is `@architect` on `openrouter/mistralai/mistral-5-flash`; OpenRouter and its selected inference provider(s) process returned metadata under their policies (no fixed-provider, zero-retention, or Swiss-residency claim). A runtime model override is an operator-enforced stop until privacy review; no automatic model-conditional enforcement is claimed.
- **Drift handling.** Any tool/resource/prompt/server-instruction/elicitation-support/schema drift disables `ODOO` and opens `blocker::active`. Detection and disablement are operator-enforced (no automatic enforcement is claimed) unless a separate technical mechanism is demonstrated.
- **Revocation and rollback.** Revoke through both Odoo → My Preferences → Security → delete the corresponding key and `opencode mcp logout ODOO`. Rollback disables `ODOO` and removes only its new configuration/rules/fixture/docs; the delivered integration need not remain revoked.

## Consequences

- **Positive:** one official remote server entry; no HOME-maintained server or stored secret; CIMD-only OAuth with DCR/API-key/static-secret fallbacks forbidden; default-off fail-closed posture; root/all-agent denial with narrow legacy rules; deterministic fixtures and Tier A/B gates; documented operator runbook for activation, validation, revocation and rollback.
- **Negative / residual (Medium, requires PO/security acceptance before enablement and release):** Odoo server instructions may enter the system prompt when a tool is allowed/asked (they and all returned metadata/schemas/server actions are untrusted data, never authority). The residual must be remediated, or `ODOO` must remain disabled, before any release/tag; acceptance is not yet recorded. Live OAuth metadata, account ACL reach, credential-store contents and exact wire-level inventory remain **UNVERIFIED** until the operator runs the documented prerequisites; token scope beyond Odoo ACL/record rules is **UNVERIFIED**; drift/model controls and the same-UID shared auth store residual are **operator-enforced**; raw session-ID metadata may reach Odoo.
- **Mitigations:** disabled-by-default gate-pinned config; exact endpoint/fields/timeout pin; legacy-only narrow permission path; fail-closed wire-ID fixture (null until verified, exact mapping required for all five defaults once verified); resource list/read denies; no extra `Available in MCP` exposure; metadata-only one-call validation; no business records; no release/tag while the Medium server-instruction residual is unremediated and `ODOO` is enabled; redacted evidence only; arc42 §1/§3 and Admin guide runbooks; full revert/disable rollback.

## Security Review (MADR-0008)

The issue's security-groomed STRIDE baseline (Spoofing / Tampering-injection / Repudiation / Information disclosure / Denial of service / Elevation of privilege) binds this decision. Final `@cyber-security` review is required against arc42/03 §1/§3 before the slice closes; any material weakening needs fresh security review. PO/security acceptance of the Medium server-instruction residual is a prerequisite before enablement and any release/tag.
