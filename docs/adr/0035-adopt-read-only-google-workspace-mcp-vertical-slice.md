# MADR-0035: Adopt a read-only Google Workspace MCP vertical slice

- **Status:** accepted
- **Date:** 2026-12-14
- **Deciders:** @fpittelo (Product Owner — retained the seven-tool read-only MVP and rejected the bespoke ZDR/privacy gate, 2026-12-14), @architect (author), @cyber-security (**ACCEPT**, 2026-12-14 — standard provider processing terms suffice for this single-user read-only MVP)
- **Supersedes:** nothing. **Cross-references:** MADR-0024 (rootless Podman runtime), MADR-0009 (container MCP hardening precedent), MADR-0002 D3 (image pin/pré-pull freshness), MADR-0008 (security-impact routing), MADR-0033 (untrusted third-party content)

## Context

`@fpittelo` asked for `@architect` to retrieve **explicitly requested** information from his own Gmail, Calendar, and Drive accounts through a local MCP integration — a narrow read-only vertical slice, not a fork, a vendor drop, or a new HOME-maintained server.

The candidate is the public upstream [`taylorwilsdon/google_workspace_mcp`](https://github.com/taylorwilsdon/google_workspace_mcp) at release `v2.10.2`, source commit `1c802f46da111eaed4106c2394ae25f41f0714ad`, published as the multi-architecture GHCR index `ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2@sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f` (index digest; the host-resolved platform digest is recorded as evidence).

Design reconciliation on 2026-12-14 evaluated a create/update variant and a bespoke ZDR-only privacy gate. The PO **retained the original seven-tool read-only MVP** and **rejected the ZDR gate** in favor of standard OpenRouter/provider processing terms; @cyber-security returned a final **ACCEPT** (issue `#539` design-revision comment). That verdict records product/processing-boundary/risk decisions — it is **not** a legal certification of unseen provider terms.

Residuals accepted with this decision (issue `#539` §Security & Privacy): plaintext tokens at rest under modes 700/600 with direct-path tool denies but no same-UID isolation; broad all-account read grants used query-specifically; a single-user callback that permits a missing OAuth `state` while the listener lives; unrestricted container egress; conditional rootless cgroup enforcement; stale third-party image risk; manual revocation; local transcript retention; prompt injection mitigated behaviourally only; and standard provider-side processing/retention/logging.

## Decision Drivers

- **Explicit read-only request** — Gmail/Calendar/Drive **reads only**; no write, download/export, share, attachment, or auth-bootstrap surface, and no other Google service.
- **Pin, never float** — one release tag **and** multi-arch index digest; no `latest`, fork, vendor copy, or custom build; `install.sh` pre-pulls the exact digest under a missing-only policy.
- **Single-agent scope (nLPD / SoD)** — Gmail/Calendar/Drive content is personal data: the namespace is `@architect`-only (root deny + sole allow), and raw content never leaves the architect turn.
- **Bounded blast radius on the existing runtime** — rootless Podman (MADR-0024), read-only rootfs, dropped capabilities, no-new-privileges, memory/CPU/PID bounds, a hardened `/tmp`, one loopback publication.
- **No secret in the environment** — the Desktop OAuth client JSON is mounted read-only; only the public client ID is interpolated.
- **Behaviour stated honestly** — behavioural prompt-injection rules are documented as behavioural; machine enforcement covers the MCP allowlist, read-only scopes/tool filtering, and configured permission rules.
- **KIS & YAGNI** — seven tools, six scopes, one account, one image, no HTTP service, no sidecar, no new CI subsystem.

## Considered Options

### Option 1: Create/update-capable Google Workspace integration

- Pros: covers drafting, event creation and file updates.
- Cons: adds Google write scopes and tools, a materially larger blast radius, new consent surface, and a capability nobody asked to use; rejected by the PO on 2026-12-14.

### Option 2: Read-only MVP behind a bespoke ZDR-only privacy gate

- Pros: the strongest available provider-retention posture.
- Cons: ZDR is stronger than Google API Services User Data ("Limited Use") requires for this use case, and the gate would turn routine provider routing into a recurring attestation burden; rejected by the PO on 2026-12-14 after @cyber-security's assessment.

### Option 3: Read-only MVP on standard OpenRouter/provider processing terms (chosen)

- Pros: exactly the requested capability; seven read tools; six read-only scopes; one account; one pinned image; ordinary interactive OAuth by the PO; standard provider policies disclosed verbatim rather than replaced by an unverifiable guarantee.
- Cons: provider-side processing/retention/logging may occur under standard policies; tokens are plaintext at rest; broad read grants with query-specific use; behavioural-only prompt-injection control.

### Option 4: Fork or vendor the upstream server, or run a local build

- Pros: maximum control over tool surface and patching.
- Cons: creates a HOME-maintained MCP server (out of scope), destroys upstream provenance, and adds a build/supply-chain pipeline; rejected.

### Option 5: Persistent streamable-HTTP service, OAuth 2.1, or multi-user deployment

- Pros: could serve several clients or hosts.
- Cons: adds a listening service, a broader callback/state surface, and a long-lived process for a single-user stdio need; rejected as YAGNI.

## Decision Outcome

Chosen option: **Option 3 — read-only MVP on standard OpenRouter/provider processing terms**, because it delivers precisely the requested capability at the smallest defensible blast radius, keeps a pinned, independently maintained upstream image, and states its residual risk in standard provider terms instead of an unverifiable guarantee.

Concretely:

- **Identity:** image `ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2@sha256:e245aad8…2ca6f`, source `1c802f46…`; anonymous pre-pull by exact digest, `--pull=missing` at run time.
- **Tool surface (seven, offline-verified):** `search_gmail_messages`, `get_gmail_message_content`, `get_gmail_messages_content_batch`, `search_drive_files`, `get_drive_file_content`, `list_calendars`, `get_events`; `get_drive_file_download_url` and `get_drive_shareable_link` are explicitly disabled.
- **Launch contract:** one `/bin/sh -c` argument string — `exec /app/.venv/bin/python main.py --transport stdio --single-user --read-only --tool-tier core --tools gmail calendar drive --disabled-tools get_drive_file_download_url get_drive_shareable_link`.
- **Scopes (six):** `gmail.readonly`, `drive.readonly`, `calendar.readonly`, `openid`, `userinfo.email`, `userinfo.profile` — granted by ordinary interactive PO OAuth to a **Personal-mode** Google Auth Platform app with a **Desktop** OAuth client.
- **Runtime:** on-demand stdio container on rootless Podman, `--read-only`, `--userns=keep-id`, `--cap-drop=ALL`, `no-new-privileges`, `--memory=512m`, `--cpus=2`, `--pids-limit=128`, `--tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m`; only `127.0.0.1:8765:8765` published.
- **Credential boundary:** client JSON read-only at `/run/secrets/google-oauth-client.json`; token directory read-write at `/app/store_creds`; exactly one account token; `GOOGLE_OAUTH_CLIENT_ID` is the only interpolated variable and the OAuth client secret never enters the environment.
- **Environment:** `WORKSPACE_MCP_PORT=8765`, `WORKSPACE_MCP_PORT_FALLBACK_COUNT=0`, `WORKSPACE_MCP_BASE_URI=http://0.0.0.0`, `GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8765/oauth2callback`, `OAUTHLIB_INSECURE_TRANSPORT=1` (loopback only), `WORKSPACE_MCP_DISABLE_LOCAL_FILES=true`, `WORKSPACE_MCP_MAX_FILE_BYTES=10485760`, `WORKSPACE_MCP_MAX_OFFICE_XML_BYTES=10485760`, `PYTHONDONTWRITEBYTECODE=1`, `WORKSPACE_MCP_LOG_LEVEL=INFO`; **no** `WORKSPACE_MCP_LOG_DIR`, **no** OTel exporter, **no** stateless mode.
- **Authorization:** root `GOOGLE_WORKSPACE_*: deny`; sole allow in `agents/architect.md`; explicit deny in every other agent spec (gate 9). Root `read`/`edit` deny on `/home/frede/.config/opencode/google-workspace-mcp/**`, plus the existing Bash path deny (server-contract gate).
- **Enforcement:** `harness/config-validation/check_google_workspace_contract.py` (Tier A gate 20) pins the whole contract with negative fixtures; `harness/probes/google-workspace-tool-surface.py` is the offline launch/tool-surface witness.

## Consequences

- **Positive:** the PO gets a precisely scoped, digest-pinned read path into his own Google data for explicitly requested questions; no write/export/share surface exists to misuse; one agent holds the namespace; the container inherits the already-accepted rootless-Podman posture (MADR-0024); the contract is machine-pinned rather than prose-pinned.
- **Negative (mandatory honesty):** Google content becomes part of the local `@architect` transcript and is processed through OpenRouter and its selected inference provider(s) under **standard** provider policies — provider-side processing and retention may occur, including abuse screening, legal/security retention, and technical logging. No Swiss-residency, zero-retention, no-logging, no-training, fixed-provider-route, or confidentiality guarantee is claimed. Tokens are plaintext at rest; same-UID principals are not isolated; the OAuth grants are broad all-account reads even though use is query-specific; the callback listener lives for the container's lifetime once OAuth starts and single-user mode tolerates a missing `state`; container egress has no allowlist; cgroup bounds are host-dependent; the third-party image can go stale; revocation is manual; prompt-injection control is behavioural because OpenCode has no taint-aware enforcement.
- **Mitigations:** root default-deny plus sole-agent allow; direct-path read/edit/bash denies on the credential tree; modes 700/600; one-account token store with forced re-auth verification; minimum-output tool defaults (`include_headers=false`, `detailed=false`, `corpora` unset, named-ID-only batches); mandatory current-turn PO intent with no derived expansion; a verbatim standard provider-processing disclosure in the Admin guide and `arc42/03` §1.1/§3; a dated supply-chain audit (pip-audit on the image's own `uv.lock`, Trivy on the exact digest) with unfixed HIGH/CRITICAL disposition; behaviour classified as behavioural in every artifact.

## Links

- Issue `#539` (normative specification + AC1–AC9 + PO decisions and @cyber-security **ACCEPT**, design-revision comment 2026-12-14)
- `docs/architecture/arc42/01-context-and-building-blocks.md` §3/§5, `02-runtime-and-delivery.md`, `03-cross-cutting-and-security.md` §1/§3
- `docs/Admin-and-User-Guide.md` §2.6 (setup, first-use disclosure, minimum-output usage, troubleshooting, revocation)
- `harness/config-validation/check_google_workspace_contract.py`, `harness/probes/google-workspace-tool-surface.py`, `install.sh`
- Pin-time evidence (audits, probes, witnesses): [`docs/evidence/2026-12-14-google-workspace-mcp/`](../evidence/2026-12-14-google-workspace-mcp/README.md)
- Upstream: <https://github.com/taylorwilsdon/google_workspace_mcp/tree/1c802f46da111eaed4106c2394ae25f41f0714ad>, <https://workspacemcp.com/docs>
- Google: Personal mode/audience <https://support.google.com/cloud/answer/15549945?hl=en#user-type-personal>, unverified apps <https://support.google.com/cloud/answer/7454865?hl=en#unverified-app-screen>, OAuth expiration <https://developers.google.com/identity/protocols/oauth2#expiration>, API Services User Data policy <https://developers.google.com/terms/api-services-user-data-policy#limited-use-requirements>
- OpenRouter: data collection <https://openrouter.ai/docs/guides/privacy/data-collection>, provider logging <https://openrouter.ai/docs/guides/privacy/provider-logging>, optional ZDR controls <https://openrouter.ai/docs/guides/features/zdr>
