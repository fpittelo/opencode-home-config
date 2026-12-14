# MADR-0034: Enable selective EPFL AI inference in HOME profile

- **Status:** accepted
- **Date:** 2026-12-14
- **Deciders:** @fpittelo (PO scope and data-egress decisions), @architect (author), @cyber-security (APPROVE-WITH-CONDITIONS)

## Context

The HOME profile currently routes every configured model through OpenRouter. The separately maintained WORK profile on `itsentarch0009.xaas.epfl.ch` also provides EPFL AI inference through an OpenAI-compatible API. @fpittelo requested a prudent transfer of that capability to `oc-home`, then narrowed the roster to four models: Kimi K3.1 Pro, GLM 5.3, GLM 5.3 Flash and DeepSeek V4.1 Flash.

This is a provider-only exception to the documented HOME/WORK decoupling. No WORK agents, MCP servers, permissions, data stores or configuration defaults are imported. The EPFL service is an on-premise, shared, multi-tenant inference platform operated by EPFL RCP; selecting its models sends the request content to a different processor from OpenRouter.

## Decision Drivers

- **Explicit user choice with minimal scope:** expose only the four selected models, not the complete WORK roster.
- **No silent provider change:** existing default models and every agent assignment stay on OpenRouter.
- **Swiss nLPD and informed data egress:** the PO must decide which HOME content may be sent to EPFL; WORK/professional content remains excluded.
- **Secret hygiene:** only `{env:EPFL_AI_API_KEY}` is committed; the value stays in the mode-600 HOME secrets file and is never printed or copied by agents.
- **Native runtime trust:** use OpenCode's bundled `@opencode/ai/providers/openai-compatible` package rather than introducing an external npm dependency.
- **Reversibility:** removing the provider stanza and its enabled-provider membership restores the previous behavior.

## Considered Options

### Option 1: Keep EPFL AI exclusive to the WORK profile

- Pros: preserves the strictest profile boundary and adds no credential or provider to HOME.
- Cons: does not deliver the explicitly requested HOME model choice.

### Option 2: Copy the complete WORK provider roster and legacy provider shape

- Pros: reproduces the WORK catalog with little selection effort.
- Cons: imports ten unrequested models and uses the legacy external-package specifier; unnecessarily expands catalog, credential and review scope.

### Option 3: Add four EPFL models through the native V2 provider shape

- Pros: exactly matches the PO selection; keeps OpenRouter and all defaults unchanged; uses the bundled provider runtime and environment-based credential lookup.
- Cons: HOME can send content to EPFL when explicitly selected; a second provider and credential require documentation and operational care.

## Decision Outcome

Chosen option: **Option 3 — add four EPFL models through the native V2 provider shape**, because it satisfies the PO request with the smallest provider and credential surface.

The enabled provider is `epfl-ai`, using `https://inference.rcp.epfl.ch/v1`. This is the same route proven by the WORK profile and documented by EPFL DCSM. An unauthenticated TLS request to `/models` returns HTTP 401 at that URL without redirect. The configured model IDs are exactly:

- `moonshotai/Kimi-K3.1-Pro`
- `zai-org/GLM-5.3`
- `zai-org/GLM-5.3-Flash`
- `deepseek-ai/DeepSeek-V4.1-Flash-1017`

The root `model`, `small_model`, agent assignments, OpenRouter roster and credential, MCP servers and permissions remain unchanged. EPFL models are available only through deliberate model selection.

**PO data-egress acceptance (2026-12-14).** @fpittelo explicitly selected **Allow all HOME content**. Any HOME repository content, prompt, tool output or attachment included in a request may be sent to EPFL infrastructure when an EPFL model is selected. WORK/professional content remains excluded. This is an informed usage decision, not automated content inspection or DLP.

**Credential operation.** The key must be a dedicated personal, non-admin credential with an appropriate quota. A server-side allowlist restricted to the four model IDs is required where the RCP portal supports it; the client-side four-model roster is not represented as a key-privilege boundary. The key lives only in `~/.config/opencode/.secrets-home.env`; it is not placed in the WORK secrets file or systemd user environment.

**Profile overlap.** The WORK configuration already defines `epfl-ai` independently. The shared global-base merge may therefore expose the provider in both profiles when both are installed; this is intentional overlap, not a claim that the provider is HOME-only. No local WORK checkout exists on the current machine.

**Missing-key behavior.** OpenCode v2.5.1 model discovery and the OpenRouter default remain healthy with `EPFL_AI_API_KEY` absent. An isolated loopback probe proved that explicitly selecting an EPFL model without the key still attempts an unauthenticated connection, retries and fails; it does not fall back to another model. This upstream lack of a local missing-key guard is recorded as a residual. Normal operation requires the provisioned key and a service started with the sourced HOME environment.

**Security verdict.** @cyber-security returned **APPROVE-WITH-CONDITIONS** on 2026-12-14. The endpoint, PO data boundary, intentional WORK overlap, native package and operational key requirements resolve the initial blockers. The conditions are the exact native V2 shape, unchanged defaults and assignments, secret hygiene, accurate documentation, isolated runtime evidence and one non-sensitive credentialed synthetic request tracked by #535.

## Consequences

- **Positive:** the four requested EPFL models become selectable in HOME without changing any existing default or importing the WORK profile; the provider uses OpenCode's bundled runtime and an environment-only secret reference.
- **Negative:** deliberate EPFL selection can export any HOME content to EPFL under the PO's risk acceptance. The key adds a second inference credential to protect. Without the key, an explicit EPFL request is attempted unauthenticated before failing. The client roster does not constrain what an over-broad key could call outside OpenCode.
- **Mitigations:** exact four-model configuration checks; no default or agent reassignment; explicit MADR/arc42/Admin Guide data-egress and missing-key documentation; dedicated quota-limited key; native bundled package; existing secret-file permissions and systemd scrub; no credentialed probe in CI and no secret output in logs.
