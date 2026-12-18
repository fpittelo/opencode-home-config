# MADR-0035: Add GITHUB_OAUTH MCP server on the pinned binary

- **Status:** accepted
- **Date:** 2026-12-17
- **Deciders:** @fpittelo (Product Owner decisions 2026-12-17), @architect (author), @cyber-security (MADR-0008 review — **APPROVE-WITH-CONDITIONS**, 2026-12-17, conditions C1–C6)

## Context

The primary `GITHUB` MCP server authenticates with the static `@fpittelo` personal access token (`GITHUB_PERSONAL_ACCESS_TOKEN`). On 2026-12-17 that token returned `404 Not Found` for the private repository `kvasir-inc/koachy`, while the same `@fpittelo` identity reads it over SSH: the token carries no grant for the `kvasir-inc` organization. An OAuth login authorizes as the user who signs in and reaches the organizations granted on the consent page.

The upstream `github-mcp-server` (pinned native binary, `install.sh` `GITHUB_MCP_VERSION`) supports an OAuth login mode: no token is configured, the official release binary carries a registered OAuth application, the first tool call opens the authorization page, and the token is kept in memory only. OpenCode adds a local server's `environment` block to the inherited host environment, where the exported PAT would make the binary skip OAuth entirely; the pinned binary takes the OAuth path only when `GITHUB_PERSONAL_ACCESS_TOKEN` is empty, so the server configuration must override it with an empty value.

The Product Owner constraint is binding: the existing servers `GITHUB`, `GITHUB_CODE_REVIEWER` and `GITHUB_SECURITY` are critical and stay untouched. This decision adds a **new** fourth GitHub server, `GITHUB_OAUTH`, next to them; replacing the token-based `GITHUB` is a separate later decision.

Relation to **MADR-0022** (three GitHub servers): that decision consolidated the topology to `GITHUB`, `GITHUB_CODE_REVIEWER` and `GITHUB_SECURITY` and is not reversed. MADR-0035 adds one evaluation server — the GitHub MCP topology becomes **four servers** — and a dated addendum in MADR-0022 points here.

## Decision Drivers

- Reach organization repositories the static PAT cannot reach (`kvasir-inc/koachy` returned 404 through `GITHUB`), without storing a long-lived token for that server.
- Preserve the three production GitHub servers byte-identically (PO constraint) and keep `@devfpittelo` as the separate reviewer identity (separation of duties).
- Least privilege: root default-deny baseline, a single allowed agent, machine-enforced argv and environment pins, and no silent fallback to the static PAT.
- Swiss nLPD: no token file on disk, no secret in the repository, no authorization link or code in evidence.
- KIS / YAGNI (#180): one pinned binary, one new server, one evaluation agent (`@architect`), no new OAuth application, no WORK-profile change.

## Considered Options

### Option 1: Add `GITHUB_OAUTH` next to the three untouched servers (chosen)

- Pros: satisfies the PO constraint; reuses the pinned native binary and its embedded official OAuth application; no new secret in the shell profile; can be evaluated by `@architect` alone; leaves the production servers and their identities intact.
- Cons: a fourth process and a new namespace to scope; the `repo` grant is write-capable; WORK panes can reach the server through the global base layer; a per-process login is required after each restart.

### Option 2: Replace `GITHUB` with an OAuth server

- Pros: no fourth server; removes the static PAT from the primary path.
- Cons: contradicts the binding PO constraint (the three existing servers are critical); couples evaluation of the OAuth path to the production board surface; no fallback path if login fails. Rejected — routed to a later switch issue.

### Option 3: Register a HOME OAuth application or GitHub App

- Pros: full control over client configuration and scopes.
- Cons: new credential to register and protect, new review surface, and the embedded official application already provides the path without any HOME registration; registering an application (`--oauth-client-id`) is explicitly out of scope. Rejected.

### Option 4: Status quo (no OAuth server)

- Pros: zero change.
- Cons: organization repositories the PAT cannot reach remain unreachable through GitHub MCP. Rejected — removes no risk, leaves the driver unresolved.

## Decision Outcome

Chosen option: **Option 1 — add `GITHUB_OAUTH` on the pinned binary**, because it resolves the organization-access driver while honoring the PO constraint that the three existing servers stay untouched.

- **Server definition.** `opencode.jsonc` declares `GITHUB_OAUTH`: `type: local`, command `{env:HOME}/.local/bin/github-mcp-server stdio --oauth-scopes=repo,read:org`, `enabled: true`, and an `environment` block holding **exactly one key**, `"GITHUB_PERSONAL_ACCESS_TOKEN": ""`. No new environment variable is introduced in the shell profile and no token file is written. The scope set `repo,read:org` is the starting proposal; the AC3 tool-inventory comparison lets the Product Owner settle the final set, and a deliberate change updates the fixture and gate together.
- **Permission scope.** Root `permission` denies `GITHUB_OAUTH_*`; only `agents/architect.md` re-allows it; the other six agent files (including the two that deny `GITHUB_*`) carry an explicit `GITHUB_OAUTH_*: deny`. In the five files that allow `GITHUB_*`, the `GITHUB_OAUTH_*` rule is written **after** `GITHUB_*` (last-match-wins). `agents/architect.md` also carries the rule that an authorization link or code received in a tool response is never copied into the conversation, an issue, a comment, a pull request, or evidence.
- **Machine control (gate 9, `check_coach_exclusivity.py` + Tier B suite).** `NAMESPACE_POLICIES` covers `GITHUB_OAUTH_*` (sole allow `architect.md`); the gate asserts the agent rule order after `GITHUB_*` in the five allow files, rejects a root `GITHUB_*` wildcard, pins the exact `GITHUB_OAUTH` argv (pinned binary path, `stdio`, one `--oauth-scopes` argument; every other flag rejected, in particular `--oauth-client-id`, `--oauth-client-secret`, `--oauth-callback-port`, `--read-only`, `--toolsets`, `--features`, `--log-file`, `--enable-command-logging`), and pins the one-key empty-override `environment` block. The committed fixture `harness/config-validation/github-mcp-servers.json` pins the command and environment of `GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_SECURITY` and `GITHUB_OAUTH`; negative fixtures cover each mutation. The gate runs in Tier A on every push.
- **Evidence model.** Deterministic evidence (scope-filtered `initialize` + `tools/list` without login, gate fixtures) runs on every push; the first-call login and the `get_me` / `kvasir-inc/koachy` reads are operator-run by `@fpittelo` and recorded as login names, scope names and call status only.

## Consequences

- **Positive:** organization repositories the PAT cannot reach become reachable through an interactive OAuth login; no long-lived token is stored for the new server; the three existing servers, their tokens, toolsets and identities remain byte-identical; the permission and configuration contract is machine-pinned on every push.
- **Negative:** the topology grows from three to four GitHub MCP processes; the OAuth grant is write-capable; each OpenCode process needs a fresh login after restart; the server is visible from WORK panes through the shared base layer.
- **Mitigations / residuals (required by the @cyber-security verdict C4):**
  - **Write-capable grant.** The `repo` scope grants read **and write** access to public and private repositories and includes organization-resource capabilities (projects, invitations, team memberships, webhooks); there is no read-only variant for private repositories. The grant is narrower than the binary's default scope set (only requested when `--oauth-scopes` is absent), and `GITHUB_OAUTH` runs without `--read-only`; the Product Owner accepted the write-capable evaluation server on 2026-12-17. Mitigation is permission scoping (root deny + only `@architect`) plus the gate. Comparison: `GITHUB`/`GITHUB_SECURITY` use the static `@fpittelo` PAT (`GITHUB_SECURITY` stays `--read-only`), `GITHUB_CODE_REVIEWER` keeps `@devfpittelo`.
  - **Public embedded client secret, PKCE only.** Official builds embed the registered app client ID/secret, which upstream states is public and not confidential. PKCE (`S256`) is the binding control for the loopback authorization code; it does not authenticate the client or protect an already-issued token. `--oauth-client-id` and `--oauth-client-secret` are rejected by the gate.
  - **In-memory token.** The access token (and refresh token, when issued) live in a process-local token source, never on disk; a same-UID process can read the running process's memory while the server runs (RR1 class). GitHub may issue 8-hour expiring access tokens (refresh token 6 months without use); local lifetime is process lifetime while the GitHub-side grant remains until revoked.
  - **Per-process login.** The OAuth manager is created per stdio process: the first tool call blocks while the login completes (up to a 5-minute auth timeout), and every restart requires a fresh login. Before login, tools fail with an authentication message and work continues through `GITHUB`.
  - **WORK profile exposure (accepted by the PO, 2026-12-17).** HOME is the base layer WORK merges over; `GITHUB_OAUTH` needs no secret to obtain personal GitHub access, so it is reachable from WORK panes and can initiate a personal-account login there (extension of MADR-0010 RR3). No WORK-side override is shipped in #573; a WORK-side deny/disable is a separate decision.
  - **Authorization link fallback.** The binary's channel order is browser auto-open → URL elicitation → tool-response message. Installed OpenCode v2.6.0 supports URL elicitation, so the link normally stays out of the model context. If the last-resort tool-response fallback is observed, the authorization URL (containing `state` and `code_challenge`, not a token) enters the model context and local session transcript; it must never be copied into an issue, comment, pull request, or evidence (rule in `agents/architect.md`, C3), and the observation is recorded as a residual here.
  - **Silent fallback to the static PAT — the gate is the fail-closed control.** Removing `"GITHUB_PERSONAL_ACCESS_TOKEN": ""` does **not** fail closed: the server silently reverts to the inherited non-empty token and becomes a second static-PAT server with no error (same `@fpittelo` identity — not a privilege escalation, but it defeats the OAuth design and hides the OAuth path). The control is therefore the gate's fixture/argv/environment pin (fail-closed) plus the AC2 runtime proof that the empty override wins over the exported token.
- **Operator-run evidence pending on #573:** first-call login (AC2), login channel and `get_me` / `kvasir-inc/koachy` reads, token-file search (AC3), and the AC3 missing-tool list decision. Merge waits for that evidence.

## Security Review (MADR-0008)

`@cyber-security` verdict **APPROVE-WITH-CONDITIONS** (2026-12-17, comment 7808109776), conditions C1–C6: C1 exact argv pin; C2 environment override fixture + fail-open statement (recorded above); C3 login-channel evidence and no-leak rule (rule in `agents/architect.md`); C4 arc42 §3 residual rows (recorded in `03-cross-cutting-and-security.md`); C5 Admin guide login, revocation and organization prerequisites; C6 all-agent namespace gate and rule order. Residuals and unverified items remain as stated in the verdict; the operator-run AC2/AC3 evidence is posted on issue #573.

## Addendum — 2026-12-17 (#576, MADR-0036)

The evaluation server leaves the `@architect`-only evaluation posture: #576 / MADR-0036 grants `GITHUB_OAUTH` to five agents (`architect`, `cyber-security`, `developer`, `devops`, `scrum-master`) with an ordered per-agent tool deny table (2 / 11 / 13) in one gate-9 shared table bound to the pinned v2.2.0 inventory, and strengthens the rule-order check to cover `GITHUB_OAUTH_*`, `GITHUB_CODE_REVIEWER_*` and `GITHUB_SECURITY_*` after `GITHUB_*`. The write-capable `repo` reach, WORK-pane exposure, in-memory token and per-process login residuals now apply to five agents; the no-leak rule and the timeout-then-verify rule are extended to the five specs and the scrum-board skill; `GITHUB` remains enabled as the fallback during step 1. Step 2 (disable `GITHUB`, retire `GITHUB_SECURITY`) is a separate issue to be groomed once the AC4 evidence exists.

## Addendum — 2026-12-18 (#581, MADR-0037)

`GITHUB_OAUTH` is now one of the **two enabled GitHub MCP servers** (with `GITHUB_CODE_REVIEWER`) after **MADR-0037** (#581): the token-based `GITHUB` entry is disabled (`enabled: false`, kept as the rollback entry; its `GITHUB_*` allow rules became `GITHUB_*: deny` in all seven agents) and `GITHUB_SECURITY` is retired. The `github-mcp-servers.json` fixture is reduced to three entries (GITHUB, GITHUB_CODE_REVIEWER, GITHUB_OAUTH). `GITHUB_OAUTH`'s argv, `repo,read:org` scopes, empty `GITHUB_PERSONAL_ACCESS_TOKEN` override, five-agent access and ordered tool deny table are unchanged; the per-process login is now the sole credential model for board MCP work (no MCP fallback and no standing identity probe for the in-memory token — see MADR-0037 R2/R12), and the identity probe no longer names the disabled `GITHUB` server or the retired security namespace.
