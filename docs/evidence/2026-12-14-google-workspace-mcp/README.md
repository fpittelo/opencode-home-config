# Pin-time evidence — GOOGLE_WORKSPACE MCP (#539, MADR-0035)

- **Date:** 2026-12-14 (Europe/Zurich host `VIDAR`, rootless Podman 5.7.0, uid 1000)
- **Subject:** `ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2` — read-only Gmail/Calendar/Drive vertical slice
- **Outcome:** offline launch/tool-surface evidence **PASS**; supply-chain audit **evidence complete, merge bar NOT met** — one disposition is required (see “Findings” below). No personal account data is contained in this directory.

Everything below is reproducible from the commands shown; the auditor containers are pinned by digest and no Podman socket is used.

## 1. Upstream identity (pinned)

| Item | Value |
| :--- | :--- |
| Release tag | `2.10.2` |
| Upstream source commit | `1c802f46da111eaed4106c2394ae25f41f0714ad` |
| Public multi-arch **index** digest | `sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f` |
| Host-resolved **linux/amd64 platform manifest** digest | `sha256:f10f1760e95f67406cec0c318fea4f962dec33f1e6a3765d332c168a2a9d42c2` |
| Host-resolved image **config** digest (`podman image inspect`) | `sha256:d4f5fbc96741d6ceb9a60e74f2de542328feaaacc4c00fdd73e4a54bea3e45f5` |
| Image user | `uid=1000(app) gid=1000(app)` |
| Entrypoint | `["/bin/sh","-c"]` (hence the ONE-string launch payload) |

```bash
podman pull ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2@sha256:e245aad8…2ca6f
podman image inspect --format 'config-id={{.Id}} digest={{.Digest}} type={{.ManifestType}}' <ref>
podman manifest inspect ghcr.io/taylorwilsdon/google_workspace_mcp@sha256:e245aad8…2ca6f   # OCI index → amd64 manifest digest
```

## 2. Offline launch + tool-surface probe (AC1/AC2)

`harness/probes/google-workspace-tool-surface.py` — the exact pinned image, production hardening, `--network=none`, no Google authentication, throwaway credential mounts:

- `--help` launch smoke: **PASS** — the single `/bin/sh -c` payload is parsed by upstream argparse (proves the one-string contract).
- JSON-RPC `initialize` → `notifications/initialized` → `tools/list`: **PASS — exactly seven tools**, no other tool:
  `search_gmail_messages`, `get_gmail_message_content`, `get_gmail_messages_content_batch`, `search_drive_files`, `get_drive_file_content`, `list_calendars`, `get_events`.
- Disabled tools absent: `get_drive_file_download_url`, `get_drive_shareable_link`.
- Token directory empty after the session (no token, no OAuth state file); no debug log or export artifact (the only writable mount is the token directory; `WORKSPACE_MCP_DISABLE_LOCAL_FILES=true`).
- Tolerated stderr line (expected, startup continues): `CRITICAL: Failed to set up file logging to '<unknown>': [Errno 30] Read-only file system: '/home/app/.google_workspace_mcp'` — `WORKSPACE_MCP_LOG_DIR` is deliberately unset and the default path is unwritable under the read-only rootfs.

Raw transcript: [`tool-surface-probe.txt`](tool-surface-probe.txt) (sha256 `1a4fa641…3951`).

## 3. Runtime/cgroup probe (AC2)

Executed inside the exact container with the production flags:

```
uid=1000(app) gid=1000(app) groups=1000(app)
memory.max=536870912          # --memory=512m
cpu.max=200000 100000         # --cpus=2
pids.max=128                  # --pids-limit=128
/tmp: rw,nosuid,nodev,noexec,relatime,size=65536k   # --tmpfs /tmp:…,size=64m
touch /probe → Read-only file system                # --read-only rootfs
```

**Honest status:** on this host (cgroup v2 + systemd delegation, MADR-0024 C6) the memory/CPU/PID bounds are **actually enforced**. On a host without delegated controllers they are the documented MADR-0024 residual — not a guaranteed DoS bound. The probe measures the enforcing host only.

## 4. Python dependency audit (AC7)

Audited set = the image's **own** `uv.lock`, exported inside the exact image without re-resolution:

```bash
podman run --rm --network=none --userns=keep-id -v /tmp/opencode/audit:/work:rw \
  <exact-ref> \
  'cd /app && uv export --frozen --no-dev --no-emit-project --format requirements-txt \
     --extra disk --extra otel --extra valkey -o /work/requirements.txt'
```

| Item | Value |
| :--- | :--- |
| `uv` version in image | `0.13.15` |
| `uv.lock` sha256 | `b0b2cb76e757839ebe90b8b5710e29b5293e912702e70e7c40c4c9dca0101782` |
| Exported requirements sha256 | `a3eafb470ad80f2032ff0df7c0ed6c3ffc6843e1e74569eaa3cb80df5feba2fb` (1193 lines, incl. hashes) |
| Python runtime in image | `3.13.18` |

Auditor: `docker.io/library/python@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217` (python 3.12-slim), `pip-audit 2.10.0`.

```bash
podman run --rm --network=host -v /tmp/opencode/audit:/work:rw,z \
  --entrypoint /bin/sh docker.io/library/python@sha256:4a68d316…8217 -c \
  'pip install --quiet pip-audit==2.10.0 && \
   pip-audit --strict --requirement /work/requirements.txt --format json --output /work/pip-audit.json'
```

**Outcome: `No known vulnerabilities found` — exit 0. Zero Python-dependency vulnerabilities of any severity. No `--ignore-unfixed`, no waiver, no exception.** A second run with `--vulnerability-service osv` returned the identical empty result (same report content). Report: [`pip-audit.json`](pip-audit.json) (sha256 `bee317f1…480b`).

## 5. Image (OS + language + binaries) audit (AC7)

Auditor: `docker.io/aquasec/trivy@sha256:2549d88efbca87517ad102cbd43e741624b5ecd04cb86fa17798774f5a80844c` (**Trivy 0.77.0**), no Podman socket — the target image was exported with `podman save` and scanned as an archive:

```bash
podman save --format docker-archive -o /tmp/opencode/audit/gw-image.tar <exact-ref>
podman run --rm --network=host -e TRIVY_NO_PROGRESS=true \
  -v /tmp/opencode/audit:/work:rw,z -v trivy-cache:/root/.cache \
  docker.io/aquasec/trivy@sha256:2549d88…844c \
  image --input /work/gw-image.tar --scanners vuln --format json --output /work/trivy.json
```

Archive sha256 (scan input): `032f204dfea54a3165c41d996ae3b3adff7860923ba4029a99678c1cbded7e05`.
Complete retained report: [`trivy-report.json.gz`](trivy-report.json.gz) (sha256 `273ed087…5ccd`; `gzip -d` to read; 2.3 MB JSON) — **no `--ignore-unfixed` filter was applied to the retained report**.

| Scope | LOW | MEDIUM | HIGH | CRITICAL |
| :--- | ---: | ---: | ---: | ---: |
| Debian 13.8 OS packages (114 pkgs) — all **unfixed** in the distro at scan time | 161 | 117 | **51** | **0** |
| Language packages (`python-pkg` / `rustbinary`) — all **fixed** upstream | 1 | 4 | **5** | **0** |

### Findings and disposition

- **Zero CRITICAL findings** (fixed or unfixed) in any scope → “zero unfixed CRITICAL” is met.
- **Unfixed HIGH (OS): 51 instances / 13 CVEs.** These are Debian 13.8 base-OS packages with no distro fix at scan time. Per AC7 they must be **individually accepted by both `@fpittelo` and `@cyber-security`** with compensating controls. They are enumerated below and tracked under the HOME severity matrix; this evidence does **not** claim a zero-vulnerability image.

  | CVE | Affected packages |
  | :--- | :--- |
  | CVE-2025-69720 | libncursesw6, libtinfo6, ncurses-base, ncurses-bin |
  | CVE-2026-119373 | libsqlite3-0 |
  | CVE-2026-119374 | libsqlite3-0 |
  | CVE-2026-119379 | libsqlite3-0 |
  | CVE-2026-12064 | curl, libcurl4t64 |
  | CVE-2026-16742 | libsystemd0, libudev1 |
  | CVE-2026-54369 | libacl1 |
  | CVE-2026-76642 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
  | CVE-2026-78408 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
  | CVE-2026-78409 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
  | CVE-2026-78410 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
  | CVE-2026-8458 | curl, libcurl4t64 |
  | CVE-2026-9538 | perl-base |

- **Fixable HIGH: 5 instances — MERGE BAR NOT MET (blocking disposition required).** All five are **`pip`'s vendored copies** inside the image's *system* Python, not the application runtime:

  | Finding | Package | Installed | Fixed |
  | :--- | :--- | :--- | :--- |
  | CVE-2026-114613 (DoS, map deserialization) | `msgpack` (vendored by pip) | 1.1.2 | 1.2.3 |
  | GHSA-6v7p-g79w-8964 (OOB read / crash) | `msgpack` (vendored by pip) | 1.1.2 | 1.2.1 |
  | CVE-2025-47273 (path traversal, `PackageIndex`) | `setuptools` (vendored by pip) | 70.3.0 | 78.1.1 |
  | CVE-2026-97687 (HTTPS proxy TLS override) | `urllib3` (vendored by pip) | 2.7.0 | 2.8.0 |
  | CVE-2026-97689 (chunk parser DoS) | `urllib3` (vendored by pip) | 2.7.0 | 2.8.0 |

  Provenance: `/usr/local/lib/python3.13/site-packages/pip/_vendor/vendor.txt` lists exactly `msgpack==1.1.2`, `urllib3==2.7.0`, `setuptools==70.3.0`. The **application** venv is clean and different: `/app/.venv/…/urllib3-2.8.0.dist-info` (fixed version), and neither `msgpack` nor `setuptools` is present in `/app/.venv` (so the AC7 Python audit on the uv-locked runtime correctly reports zero). `pip` is never invoked by the server — the container executes `/app/.venv/bin/python main.py` only, under a read-only rootfs.

  **Why this blocks:** AC7 requires *zero fixable HIGH/CRITICAL* and allows no waiver for fixable findings. Remediating them means a newer upstream image → a new pin → the stated “upstream image/tool-surface change” reopen condition (new full diff + audit + PO/security consent). This evidence therefore reports the finding instead of bumping around it.

- **Fixable MEDIUM/LOW (4 + 1)**: `setuptools` CVE-2026-59890 (MEDIUM), urllib3 CVE-2026-97688 (MEDIUM), setuptools GHSA-xmj3-9gf7-h52w (LOW) — same vendored-pip provenance; `rsa 0.9.10` → 0.10.0 (MEDIUM) inside the `uv`/`uvx` binaries. Below the AC7 merge bar; recorded for completeness.

## 6. Configuration and permission witnesses (AC2)

**Fresh-process resolution** (`opencode debug config`, a new process that reads the installed
symlink `~/.config/opencode/opencode.jsonc` at startup) resolves, in order:

```
read   /home/frede/.config/**                                  deny
read   /home/frede/projects/**                                 allow
read   /home/frede/.config/opencode/**                         allow
read   /home/frede/.config/opencode/.secrets-*.env             deny
read   /home/frede/.config/**/*.env|*.pem|*.key|*token*        deny
read   /home/frede/.config/opencode/google-workspace-mcp/**    deny   ← #539
edit   /home/frede/.config/opencode/**                         allow
edit   /home/frede/.config/opencode/.secrets-*.env             deny
edit   /home/frede/.config/opencode/google-workspace-mcp/**    deny   ← #539
```

and the `GOOGLE_WORKSPACE` server block, plus the root `GOOGLE_WORKSPACE_*: deny` baseline.

**Live tool witnesses** (this session, opencode v2.5.1), on credential material that *exists*:

| Witness | Command / call | Result |
| :--- | :--- | :--- |
| `read` file tool | read `/home/frede/.config/opencode/.secrets-home.env` | `permission.rejected: Permission denied: read` |
| `edit` file tool | edit `/home/frede/.config/opencode/.secrets-home.env` | `permission.rejected: Permission denied: edit` |
| Bash | any command containing `.config/opencode` (e.g. `ls ~/.config/opencode/…`) | `permission.rejected: Permission denied: shell` |

**Honest scope of these witnesses:** the Google credential tree is created by `install.sh` / PO-only
steps and **did not exist** at witness time, so a file-tool call on a path inside it returns
`File not found` (ENOENT) rather than a permission decision — there is nothing to deny yet. The
witnesses above prove the deny *mechanism* is live on existing credential material governed by the
same `read`/`edit`/`bash` blocks; the Google-specific entry and its last-match-wins order are pinned
by `harness/config-validation/check_google_workspace_contract.py` and appear in a freshly resolved
config. A running OpenCode session holds the configuration snapshot it loaded at startup, so a rule
added mid-session only takes effect in the next session — this is also why no in-session call can
be used to claim the new deny is enforced.

This is **accidental-disclosure** defense, not OS isolation: a same-UID principal can still reach
the tree by other means (disclosed residual, arc42/03 §3).

## 7. Reproduction hygiene

- Auditor containers are digest-pinned; the host has no Podman socket mounted into either auditor.
- Image exports and auditor caches stayed in `/tmp/opencode` and are not committed (only the reports above are).
- **No personal account data**: no Google client ID/secret, token, message/file/event identifier, subject, body, or account address appears in this directory.
