#!/usr/bin/env bash
set -euo pipefail

DEST="$HOME/.config/opencode"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$DEST"

# Shared temp workspace for the pinned-binary downloads below: created once,
# cleaned once by a single EXIT trap. Per-block traps overwrite each other,
# leaking every TMP_DIR but the last (#168).
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 1. Symlink runtime configuration, agents, and skills
ln -sf "$SCRIPT_DIR/opencode.jsonc" "$DEST/opencode.jsonc"
ln -sfn "$SCRIPT_DIR/agents" "$DEST/agents"
ln -sfn "$SCRIPT_DIR/skills" "$DEST/skills"

# 2. Install pinned native github-mcp-server binary (MADR-0002 decision point 3, #109)
#    Replaces the Docker transport for GITHUB/GITHUB_CODE_REVIEWER: native startup
#    is milliseconds vs ~0.6 s per container spawn (2x per session, #106 baseline).
#    Supply-chain posture: version pinned + SHA256 verified against the release's
#    published checksums file — fail hard on any mismatch. No curl|bash: the
#    artifact is downloaded, verified, then extracted. Idempotent: skipped when
#    the pinned version is already installed (trusted on --version alone —
#    deliberate: anyone able to write ~/.local/bin already has code execution).
GITHUB_MCP_VERSION="2.2.0"
GITHUB_MCP_TARBALL_SHA256="157c5664b273e5070126d414f88cbab765630acde588f75dafdf9998c2235c51" # github-mcp-server_Linux_x86_64.tar.gz, per github-mcp-server_2.2.0_checksums.txt
BIN_DIR="$HOME/.local/bin"
BIN_PATH="$BIN_DIR/github-mcp-server"
mkdir -p "$BIN_DIR"

if [ -x "$BIN_PATH" ] && "$BIN_PATH" --version 2>/dev/null | grep -qF "Version: $GITHUB_MCP_VERSION"; then
    echo "✅  github-mcp-server $GITHUB_MCP_VERSION already installed at $BIN_PATH (skipping)."
else
    echo "⏳  Installing github-mcp-server $GITHUB_MCP_VERSION (native binary, checksum-verified)..."
    # Platform guard: the pinned artifact is Linux x86_64 only (VIDAR target).
    [ "$(uname -s)/$(uname -m)" = "Linux/x86_64" ] || { echo "❌  Unsupported platform $(uname -s)/$(uname -m) — pinned artifact github-mcp-server_Linux_x86_64.tar.gz requires Linux x86_64." >&2; exit 1; }
    ARTIFACT="github-mcp-server_Linux_x86_64.tar.gz"
    RELEASE_URL="https://github.com/github/github-mcp-server/releases/download/v$GITHUB_MCP_VERSION"
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$TMP_DIR/$ARTIFACT" "$RELEASE_URL/$ARTIFACT"
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$TMP_DIR/checksums.txt" "$RELEASE_URL/github-mcp-server_${GITHUB_MCP_VERSION}_checksums.txt"
    # Verify against the published checksums file first (release integrity),
    # then against our pinned hash (pin-drift detection). Fail hard on mismatch.
    PUBLISHED_SHA256="$(awk -v f="$ARTIFACT" '$2 == f {print $1}' "$TMP_DIR/checksums.txt")"
    if [ -z "$PUBLISHED_SHA256" ]; then
        echo "❌  $ARTIFACT missing from published checksums file — aborting." >&2
        exit 1
    fi
    if [ "$PUBLISHED_SHA256" != "$GITHUB_MCP_TARBALL_SHA256" ]; then
        echo "❌  Published checksum $PUBLISHED_SHA256 differs from pinned $GITHUB_MCP_TARBALL_SHA256 — aborting (pin drift or compromised release)." >&2
        exit 1
    fi
    if ! echo "$PUBLISHED_SHA256  $TMP_DIR/$ARTIFACT" | sha256sum -c --quiet - >/dev/null 2>&1; then
        echo "❌  SHA256 mismatch for downloaded $ARTIFACT — aborting." >&2
        exit 1
    fi
    tar -xzf "$TMP_DIR/$ARTIFACT" -C "$TMP_DIR"
    install -m 0755 "$TMP_DIR/github-mcp-server" "$BIN_PATH"
    echo "✅  github-mcp-server $GITHUB_MCP_VERSION installed at $BIN_PATH (SHA256 verified)."
fi

# 3. Install pinned Herdr agent-runtime binary (MADR-0005, #148)
#    Herdr hosts the OpenCode TUI as real PTY panes and reports agent lifecycle
#    state (working/blocked/idle); sessions survive terminal detach and Herdr
#    server restarts. Supply-chain posture: version pinned + SHA256 verified —
#    fail hard on any mismatch. No curl|bash: the artifact is downloaded,
#    verified, then installed. Idempotent: skipped when the pinned version is
#    already installed (trusted on --version alone — deliberate: anyone able to
#    write ~/.local/bin already has code execution).
#    Pin source: upstream publishes no checksums file; the SHA256 below is the
#    asset digest published by the GitHub release API for herdr-linux-x86_64
#    (api.github.com/repos/herdrdev/herdr/releases/tags/v0.9.5, `assets[].digest`).
HERDR_VERSION="0.9.5"
HERDR_BINARY_SHA256="14d9e8bc8b4a9e0118d77c32266f76d461f09b40342eb23752960bd89f59929d"
BIN_DIR="$HOME/.local/bin"
BIN_PATH="$BIN_DIR/herdr"
mkdir -p "$BIN_DIR"

# Token-boundary match instead of grep -qF: a bare "0.9.5" pin must not
# substring-match a future "0.9.51" --version output and freeze a stale
# binary in the skip path (github-mcp-server avoids this via its full
# "Version: X" line format; herdr's output format is not line-anchored).
HERDR_VERSION_RX="$(printf '%s' "$HERDR_VERSION" | sed 's/\./\\./g')"
if [ -x "$BIN_PATH" ] && "$BIN_PATH" --version 2>/dev/null | grep -qE "(^|[^0-9.])${HERDR_VERSION_RX}([^0-9.]|$)"; then
    echo "✅  herdr $HERDR_VERSION already installed at $BIN_PATH (skipping)."
else
    echo "⏳  Installing herdr $HERDR_VERSION (checksum-verified)..."
    # Platform guard: the pinned artifact is Linux x86_64 only (VIDAR target).
    [ "$(uname -s)/$(uname -m)" = "Linux/x86_64" ] || { echo "❌  Unsupported platform $(uname -s)/$(uname -m) — pinned artifact herdr-linux-x86_64 requires Linux x86_64." >&2; exit 1; }
    ARTIFACT="herdr-linux-x86_64"
    RELEASE_URL="https://github.com/herdrdev/herdr/releases/download/v$HERDR_VERSION"
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$TMP_DIR/$ARTIFACT" "$RELEASE_URL/$ARTIFACT"
    # Verify the downloaded artifact against our pinned hash (pin-drift and
    # corrupted/tampered-download detection). Fail hard on mismatch.
    if ! echo "$HERDR_BINARY_SHA256  $TMP_DIR/$ARTIFACT" | sha256sum -c --quiet - >/dev/null 2>&1; then
        echo "❌  SHA256 mismatch for downloaded $ARTIFACT — aborting (expected $HERDR_BINARY_SHA256)." >&2
        exit 1
    fi
    install -m 0755 "$TMP_DIR/$ARTIFACT" "$BIN_PATH"
    echo "✅  herdr $HERDR_VERSION installed at $BIN_PATH (SHA256 verified)."
fi

# 4. Verify the pinned @playwright/mcp package (MADR-0009, #207)
#    The BROWSER MCP server runs via `npx @playwright/mcp@<version>` (stdio,
#    opencode.jsonc). npx itself re-verifies every download against the
#    registry's published dist.integrity on each launch; this check closes
#    the remaining gap — registry metadata for the pinned version drifting
#    from what we pinned (pin-drift / compromised-registry detection). The
#    SHA512 below is the dist.integrity of playwright-mcp-<version>.tgz as
#    published by the npm registry for @playwright/mcp@<version>, captured
#    at pin time (npm view @playwright/mcp@<version> dist.integrity) and
#    re-verified against the freshly downloaded registry tarball. Read-only
#    and idempotent: nothing is installed here — npx resolves the pinned
#    version at session start. Fail hard on any mismatch.
PLAYWRIGHT_MCP_VERSION="0.0.83"
PLAYWRIGHT_MCP_INTEGRITY="sha512-oNcl+Ae2/IAjhfPeP46BfIkSakfmprY+aOtkv5MjrQ4lPav4/yNtPhL0iq8SlIM90oApWgBDUxaNKvktazUKOg==" # dist.integrity of playwright-mcp-0.0.83.tgz, per registry.npmjs.org metadata for @playwright/mcp@0.0.83
# BROWSER MCP runtime guard (issue #435): the BROWSER MCP server is spawned
# via `npx @playwright/mcp@<pinned>` (opencode.jsonc, MADR-0009) — without
# node AND npx it cannot start, and the MCP fleet reports the silent
# per-session absence that prompted #435. Presence check only: installing
# Node needs root and this script's bash posture denies sudo, so the tool
# is verified, never provisioned (the #416 podman-guard pattern). No
# version pin: node is distro-managed OS toolchain — the pin philosophy
# applies to our artifacts (MADR-0002), not the OS toolchain.
# System-wide, NOT nvm: the `opencode serve --service` daemon spawns MCP
# servers from its boot-environment PATH — an nvm-managed node lives off
# that PATH (the #423 boot-chain failure mode), so an nvm install passes
# this guard in a login shell yet still fails the daemon spawn.
if ! command -v node >/dev/null 2>&1 || ! command -v npx >/dev/null 2>&1; then
    echo "❌  node or npx not found — required to run the BROWSER MCP via npx @playwright/mcp ${PLAYWRIGHT_MCP_VERSION} (opencode.jsonc, MADR-0009)." >&2
    echo "   Remediate (WSL2 side on VIDAR): sudo apt-get install -y nodejs npm — system-wide, NOT nvm (nvm-managed node is off the service daemon's boot PATH, #423)." >&2
    exit 1
fi
if ! command -v openssl >/dev/null 2>&1; then
    echo "❌  openssl not found — required to verify @playwright/mcp ${PLAYWRIGHT_MCP_VERSION}." >&2
    exit 1
fi
# 4b. Git identity guard (#422). Same posture as the guards above — verify,
#     never provision (MADR-0024 D4): a fresh clone carries no identity, so
#     every commit dies with "empty ident name (for <...>) not allowed", far
#     from its cause. Resolution is repo-local or global (whatever git would
#     use for a commit here); no identity VALUE is asserted, only presence —
#     and the installer never writes one, since setting a personal identity
#     from a repo bootstrap would be intrusive and unverifiable (#422 AC1).
if ! command -v git >/dev/null 2>&1; then
    echo "❌  git not found — required to resolve the commit identity and to work in this repository." >&2
    echo "   Remediate (WSL2 side on VIDAR): sudo apt-get install -y git" >&2
    exit 1
fi
if [ -z "$(git config --get user.name 2>/dev/null)" ] || [ -z "$(git config --get user.email 2>/dev/null)" ]; then
    echo "❌  git author identity is incomplete — commits will fail with 'empty ident name (for <...>) not allowed'." >&2
    echo "   Remediate (repo-local or global — your choice; this installer never sets it):" >&2
    echo '     git config --global user.name  "<Your Name>"' >&2
    echo '     git config --global user.email "<you@example.com>"' >&2
    exit 1
fi
echo "⏳  Verifying pinned @playwright/mcp ${PLAYWRIGHT_MCP_VERSION}..."
PLAYWRIGHT_MCP_ARTIFACT="mcp-${PLAYWRIGHT_MCP_VERSION}.tgz"
curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$TMP_DIR/$PLAYWRIGHT_MCP_ARTIFACT" "https://registry.npmjs.org/@playwright/mcp/-/$PLAYWRIGHT_MCP_ARTIFACT"
PLAYWRIGHT_MCP_ACTUAL_INTEGRITY="sha512-$(openssl dgst -sha512 -binary "$TMP_DIR/$PLAYWRIGHT_MCP_ARTIFACT" | openssl base64 -A)"
if [ "$PLAYWRIGHT_MCP_ACTUAL_INTEGRITY" != "$PLAYWRIGHT_MCP_INTEGRITY" ]; then
    echo "❌  Registry tarball integrity $PLAYWRIGHT_MCP_ACTUAL_INTEGRITY differs from pinned $PLAYWRIGHT_MCP_INTEGRITY — aborting (pin drift or compromised registry)." >&2
    exit 1
fi
echo "✅  @playwright/mcp ${PLAYWRIGHT_MCP_VERSION} verified (registry tarball SHA512 matches pin)."

# 5. Owned container runtime and pre-pull (MADR-0024 D1/D2/D4, C7, #416). This
#    script owns and verifies the runtime that the Coach MCP servers and the
#    harness/run.sh fallback are migrated onto (opencode.jsonc #417,
#    harness/run.sh #418) — as of #416 both still spawn docker, so the guard and
#    pre-pull below are the runtime's owner, not yet its only consumer.
#    The fail-closed guard below comes FIRST — before the pre-pull — and names
#    podman specifically, never "any container runtime": a generic presence
#    check would let a stray docker satisfy it on another host while the
#    migrated MCP config demands podman, and it would diverge from the pre-pull.
#    The runtime is verified, never provisioned: installing it needs root and
#    the profile's bash posture denies sudo (MADR-0024 D4).
#    The pre-pull stays idempotent — --policy=missing skips the registry
#    round-trip when the image is already present locally, so session start
#    never waits on a registry fetch (MADR-0002 decision point 3, #107). Coach
#    stays containerized (#109): the github-mcp-server Docker image is no longer
#    used (native binary above). The runtime token is the one the guard
#    verified. MADR-0024 D2's `--pull=missing` is the run-time spelling of this
#    policy (opencode.jsonc MCP commands, #417); `podman pull` spells the same
#    policy `--policy=missing` (podman 5.7.0 rejects `--pull`).
#    #500: COACH_MAIN is the single canonical COACH server (the #83/#107
#    dev→qa→main toggle retired), so exactly one image is pre-pulled.
CONTAINER_RUNTIME="podman"
if ! command -v "$CONTAINER_RUNTIME" >/dev/null 2>&1; then
    echo "❌  $CONTAINER_RUNTIME not found — required by install.sh to verify and pre-pull the Coach MCP image (MADR-0024)." >&2
    echo "   Remediate (WSL2 side on VIDAR): sudo apt-get install -y podman" >&2
    exit 1
fi
COACH_MAIN_IMAGE="ghcr.io/fpittelo/coach:latest"
echo "⏳  Pre-pulling pinned coach image..."
"$CONTAINER_RUNTIME" pull --policy=missing "$COACH_MAIN_IMAGE"
echo "✅  Coach image pre-pulled (coach:latest)."

# 5b. Google Workspace credential tree + exact-digest pre-pull (#539, MADR-0035).
#     Idempotent: creates the dedicated owner-only directories and NEVER reads,
#     overwrites or prints the client JSON or the token material. The PO places
#     the downloaded Desktop OAuth client JSON at
#     ~/.config/opencode/google-workspace-mcp/client_secret.json with mode 600
#     (hand-off documented in the Admin guide §2.11; this script never writes it).
#     Like the runtime and every other external prerequisite, the client JSON
#     is verified when present — verify, never provision (MADR-0024 D4).
#     The image is pre-pulled by tag AND digest under the missing-only policy,
#     so session start never waits on a registry fetch (MADR-0002 D3) and the
#     pinned digest can never be silently refreshed (no `latest`, no implicit
#     update — check_google_workspace_contract.py pins the same reference).
GOOGLE_WORKSPACE_DIR="$DEST/google-workspace-mcp"
GOOGLE_WORKSPACE_CLIENT="$GOOGLE_WORKSPACE_DIR/client_secret.json"
GOOGLE_WORKSPACE_IMAGE="ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2@sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f"
umask 077
mkdir -p "$GOOGLE_WORKSPACE_DIR/credentials"
chmod 700 "$GOOGLE_WORKSPACE_DIR" "$GOOGLE_WORKSPACE_DIR/credentials"
umask 022
if [ -f "$GOOGLE_WORKSPACE_CLIENT" ]; then
    if [ -n "$(find "$GOOGLE_WORKSPACE_CLIENT" -perm /077 -print 2>/dev/null)" ]; then
        echo "❌ FATAL: $GOOGLE_WORKSPACE_CLIENT must be owner-only (mode 600) — run: chmod 600 $GOOGLE_WORKSPACE_CLIENT" >&2
        exit 1
    fi
    echo "✅  Google Workspace client JSON present (owner-only, contents not read)."
else
    echo "⚠️  Google Workspace client JSON not present yet — place the downloaded Desktop OAuth client at $GOOGLE_WORKSPACE_CLIENT (mode 600). @architect's GOOGLE_WORKSPACE MCP stays unusable until then (Admin guide §2.11)."
fi
echo "⏳  Pre-pulling pinned Google Workspace MCP image (exact digest)..."
"$CONTAINER_RUNTIME" pull --policy=missing "$GOOGLE_WORKSPACE_IMAGE"
echo "✅  Google Workspace MCP image pre-pulled (2.10.2 by digest)."

# 6. Per-pane profile selection snippet (issue #244, MC1/F1).
#    Sourced from .bashrc/.profile. Defines shell functions only: nothing
#    here exports secrets into the pane shell — the wrapper sources the
#    profile-scoped secrets file inside a subshell (set -a / set +a around
#    the source so {env:} interpolation and MCP servers see the values) and
#    ends in exec opencode "$@" so no subshell lingers and no secret
#    persists in the pane environment.
#    CONVERGENCE INVARIANT (MC3/F9): the WORK profile installer (#177) may
#    already have provisioned profiles.sh with oc-work(). oc-home() is
#    appended only when absent — existing content (oc-work) is never
#    clobbered. Re-runs are idempotent (no duplicate oc-home).
PROFILES_SH="$DEST/profiles.sh"
if ! grep -q "^oc-home()" "$PROFILES_SH" 2>/dev/null; then
    cat >> "$PROFILES_SH" << 'EOF'

# profiles.sh — per-pane profile selection for the HOME profile (issue #244).
# Shell functions only; secrets are never exported into the pane shell.
oc-home() {
    (
        set -a
        if [ -f "$HOME/.config/opencode/.secrets-home.env" ]; then
            # shellcheck disable=SC1090
            source "$HOME/.config/opencode/.secrets-home.env"
        fi
        set +a
        OPENCODE_CONFIG="$HOME/projects/opencode-home-config/opencode.jsonc" \
        OPENCODE_CONFIG_DIR="$HOME/projects/opencode-home-config" \
            exec opencode "$@"
    )
}
EOF
    echo "✅  Added oc-home() to $PROFILES_SH (per-pane HOME profile, issue #244)."
fi

# 7. Profile-scoped secrets (issue #244, MC2/MC9). The shared .secrets.env is
#    RETIRED: HOME secrets live in .secrets-home.env (mode 600), sourced only
#    by the oc-home wrapper. The shared file is no longer created, sourced,
#    or imported into the systemd user environment.
SECRETS_FILE="$DEST/.secrets-home.env"
OLD_SECRETS_FILE="$DEST/.secrets.env"

umask 077

# 7a. Migrate a populated shared .secrets.env into the home-scoped file,
#     then remove it. Populated = at least one assignment with a non-empty
#     value. Mode 600 is preserved via install -m 600; secret values are
#     never printed.
migrate_shared_secrets() {
    local old="$OLD_SECRETS_FILE" new="$SECRETS_FILE"
    [ -f "$old" ] || return 0
    if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*=("[^"]|[^[:space:]#"])' "$old"; then
        rm -f "$old"
        echo "🧹 Removed the unpopulated shared secrets template $old (retired, issue #244)."
        return 0
    fi
    if [ ! -f "$new" ]; then
        install -m 600 "$old" "$new"
    else
        # Name-anchored append: never overwrite populated values in the home file.
        while IFS= read -r line; do
            case "$line" in '' | '#'*) continue ;; esac
            var="$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=.*/\2/')"
            if [ -n "$var" ] && ! grep -qE "^(export[[:space:]]+)?${var}=" "$new"; then
                printf '%s\n' "$line" >> "$new"
            fi
        done < "$old"
        chmod 600 "$new"
    fi
    : > "$old"
    rm -f "$old"
    echo "🔁 Migrated populated secrets into $new (mode 600); shared file removed (issue #244)."
}
migrate_shared_secrets

# 7b. Fresh home secrets template (created only if the migration above did
#     not already produce one). Note: a pre-existing .secrets-home.env is
#     never overwritten — populate the variable by hand on established hosts.
#     MADR-0022 (#400): the GITHUB_TOKEN_PROJECTS secret retired with the
#     GITHUB_PROJECTS MCP server (Projects v2 roadmap view removed; the
#     `project`-scope PAT must be revoked at the GitHub account — PO action).
if [ ! -f "$SECRETS_FILE" ]; then
    cat << 'EOF' > "$SECRETS_FILE"
export OPENROUTER_HOME_API_KEY=""
export EPFL_AI_API_KEY=""
export GITHUB_PERSONAL_ACCESS_TOKEN=""
export GITHUB_TOKEN_CODE_REVIEWER=""  # token for @devfpittelo machine account — @code-reviewer identity
export INTERVALS_API_KEY=""
export INTERVALS_ATHLETE_ID=""
export GOOGLE_OAUTH_CLIENT_ID=""  # public Desktop OAuth client ID for the @architect Google Workspace MCP (#539) — never the client secret
EOF
    chmod 600 "$SECRETS_FILE"
    echo "⚠️  Created $SECRETS_FILE. Please populate your secrets."
fi

# 7c. Host-side scrub of the retired GITHUB_TOKEN_PROJECTS secret (MADR-0022,
#     #400, C3): the template edit above only helps fresh hosts, so an
#     existing .secrets-home.env is cleaned line-wise — idempotent, and the
#     stale `project`-scope PAT would otherwise stay `set -a`-exported into
#     every pane and readable via /proc/<pid>/environ.
if [ -f "$SECRETS_FILE" ] && grep -qE '^export GITHUB_TOKEN_PROJECTS=' "$SECRETS_FILE"; then
    tmp_secrets="$(mktemp)"
    chmod 600 "$tmp_secrets"
    grep -vE '^export GITHUB_TOKEN_PROJECTS=' "$SECRETS_FILE" > "$tmp_secrets" \
        && cat "$tmp_secrets" > "$SECRETS_FILE" && rm -f "$tmp_secrets"
    chmod 600 "$SECRETS_FILE"
    echo "🧹 Scrubbed the retired GITHUB_TOKEN_PROJECTS export from $SECRETS_FILE (MADR-0022, #400)."
fi

umask 022

# 8. Shell integration — retire the shared-secrets sourcing from BOTH rc
#    files (MC2/F2), remove the legacy /AI_OS_ROOT switcher dead code
#    (AC4/MC6), then source the per-pane profiles snippet instead.
for rc in "$HOME/.bashrc" "$HOME/.profile"; do
    if [ -f "$rc" ] && grep -qF ".secrets.env" "$rc" 2>/dev/null; then
        sed -i '/\.secrets\.env/d' "$rc"
    fi
done

# Legacy switcher removal (AC4/MC6): the block spans from its banner comment
# through the closing brace of opencode-status(). Handles both the live
# uncommented variant and a commented-out variant. Idempotent.
if [ -f "$HOME/.bashrc" ] && grep -q "opencode-switch-context" "$HOME/.bashrc" 2>/dev/null; then
    tmp_rc="$(mktemp)"
    awk '
        /^# OPENCODE UNIFIED STORAGE & PROFILE MANAGER/ { skip = 1 }
        /^# OpenCode Dynamic Context Switcher/ { skip = 1 }
        skip && /^function opencode-status\(\)/ { seen_status = 1 }
        skip && seen_status && /^\}/ { skip = 0; next }
        skip && seen_status && /^# \}/ { skip = 0; next }
        skip { next }
        { print }
    ' "$HOME/.bashrc" > "$tmp_rc" && cat "$tmp_rc" > "$HOME/.bashrc" && rm -f "$tmp_rc"
fi
# Defensive second pass: any residual switcher references (e.g. stray
# commented lines outside the block) are dropped line-wise.
if [ -f "$HOME/.bashrc" ] && grep -qE "opencode-switch-context|opencode-status|/AI_OS_ROOT" "$HOME/.bashrc" 2>/dev/null; then
    tmp_rc="$(mktemp)"
    grep -vE "opencode-switch-context|opencode-status|/AI_OS_ROOT" "$HOME/.bashrc" > "$tmp_rc" \
        && cat "$tmp_rc" > "$HOME/.bashrc" && rm -f "$tmp_rc"
fi

for rc in "$HOME/.bashrc" "$HOME/.profile"; do
    if ! grep -qF "source $PROFILES_SH" "$rc" 2>/dev/null; then
        echo "[ -f $PROFILES_SH ] && source $PROFILES_SH" >> "$rc"
    fi
done

# 9. Systemd user session — the GUI-launcher secret-var import is RETIRED
#    (issue #244, MC2): importing secret variables into the systemd user
#    environment was a broader export surface than the shell sourcing and
#    stale values persisted across installs. Previously imported secret
#    variables are unset instead, then verified absent (post-migration
#    verification).
if command -v systemctl >/dev/null 2>&1 && systemctl --user is-system-running >/dev/null 2>&1; then
    systemctl --user unset-environment OPENROUTER_HOME_API_KEY EPFL_AI_API_KEY GITHUB_PERSONAL_ACCESS_TOKEN GITHUB_TOKEN_CODE_REVIEWER GITHUB_TOKEN_PROJECTS INTERVALS_API_KEY INTERVALS_ATHLETE_ID || true
    if systemctl --user show-environment 2>/dev/null | grep -qE '^(OPENROUTER_HOME_API_KEY|EPFL_AI_API_KEY|GITHUB_PERSONAL_ACCESS_TOKEN|GITHUB_TOKEN_CODE_REVIEWER|GITHUB_TOKEN_PROJECTS|INTERVALS_API_KEY|INTERVALS_ATHLETE_ID)='; then
        echo "❌ FATAL: the systemd user environment still carries secret variables." >&2
        echo "   Remediate with: systemctl --user unset-environment <VARIABLE>" >&2
        exit 1
    fi
fi

# 10. Fail-closed permission assertion (issue #244, MC9): no secrets file
#     may ever be group/world-readable.
LEAKED_FILES="$(find "$DEST" -maxdepth 1 -name '.secrets-*.env' -perm /044 -print 2>/dev/null)"
if [ -n "$LEAKED_FILES" ]; then
    echo "❌ FATAL: secrets files must never be group/world-readable:" >&2
    echo "$LEAKED_FILES" >&2
    exit 1
fi

# 11. Idempotent config-dir hardening (issue #244, MC9): the OpenCode config
#     directory holds the profile-scoped secrets files — owner-only access.
chmod 700 "$DEST"

echo "✅ VIDAR Home OpenCode configured successfully (per-pane profile selection, issue #244)."
echo "   Launch OpenCode with the HOME profile via: oc-home (coexists with oc-work)."
