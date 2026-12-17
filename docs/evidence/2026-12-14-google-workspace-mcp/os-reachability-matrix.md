# OS reachability matrix — 51 unfixed HIGH instances / 13 CVE groups

*Evidence artifact for #539 / PR #541 (MADR-0035). Scan date 2026-12-14 (Trivy 0.77.0); assessment date 2026-12-15.*

**Scope and status.** This document assesses **reachability** of the unfixed HIGH base-OS findings of the pinned
Google Workspace MCP image: whether any of them can be reached from the **seven production read-only tool paths**.
It is decision *input* for the dual acceptance required by AC7 (`@fpittelo` + `@cyber-security`, with compensating
controls). It is **not** an approval, not a severity waiver, and not a claim that the image is vulnerability-free.
No source, pin, harness or label change accompanies it.

**Verified counts** (recomputed from the retained report, not transcribed): **51** HIGH instances, **13** CVE groups,
**114** OS packages, **0** CRITICAL. They match `README.md` §5 of this evidence directory.

## 1. Exact digests this assessment applies to

| Item | Value |
| :--- | :--- |
| Public multi-arch **index** digest | `sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f` |
| Host-resolved **linux/amd64 platform manifest** digest | `sha256:f10f1760e95f67406cec0c318fea4f962dec33f1e6a3765d332c168a2a9d42c2` |
| Host-resolved **image config** digest (Trivy `Metadata.ImageID`) | `sha256:d4f5fbc96741d6ceb9a60e74f2de542328feaaacc4c00fdd73e4a54bea3e45f5` |
| Upstream source commit (inspected) | `1c802f46da111eaed4106c2394ae25f41f0714ad` (tag `v2.10.2`) |
| Base OS | Debian **13.8** (`trixie`), image built 2026-12-13 |
| Retained report | `trivy-report.json.gz` (sha256 `273ed0878bd57660c9060a9d3dee36b1cf3b9f11147e03e2713595028cd95ccd`; unpacked JSON sha256 `5caf9a23326d65c304ee2c1f7a34df460d1d89fc7d5b21e3c8a02c2e78f865be`), gzip → `gzip -dc` |

Index → platform resolution re-read on 2026-12-15 (`podman manifest inspect`): the index lists
`linux/amd64` → `sha256:f10f1760…a9d42c2`, `linux/arm64` → `sha256:651a5f5c…26db92`, plus two attestation
manifests (`baef8c03…`, `dec7982c…`). The image `Id` reported by `podman image inspect` equals the config digest above.

## 2. Runtime reachability context (unchanged evidence)

From `README.md` §3 and §6 of this directory (reproduced here as the assessment baseline, not re-measured):

- process runs as **uid/gid 1000** (`app`), `--userns=keep-id`; effective capabilities **`CapEff: 0000000000000000`** (`--cap-drop=ALL`), `--security-opt no-new-privileges`;
- **read-only rootfs** (`touch /probe` → `Read-only file system`); the only writable mounts are `/tmp` (`rw,noexec,nosuid,nodev,size=64m`) and the 0700 token directory;
- cgroup bounds `memory.max=536870912`, `cpu.max=200000 100000`, `pids.max=128` — **measured enforced on this host** (cgroup v2 + systemd delegation); on a host without delegated controllers these are the MADR-0024 residual, not a guaranteed DoS bound;
- the container is **ephemeral and non-interactive**: it starts `exec /app/.venv/bin/python main.py … --transport stdio` and exits with the MCP session; no shell, no daemon, no service manager;
- no package manager path (read-only rootfs) and — as shown in §5 — **no subprocess creation** in the application runtime.

## 3. All 51 instance rows (grouped by CVE)

| Group | CVE | Package | Installed version | Vulnerable primitive | Reachability verdict in this container |
| :--- | :--- | :--- | :--- | :--- | :--- |
| G1 | CVE-2025-69720 | `libncursesw6` | `6.5+20250216-2` | `infocmp` CLI — stack buffer overflow in `analyze_string` (crafted terminfo entry) | Not reachable — no exec path (§4 G1) |
| G1 | CVE-2025-69720 | `libtinfo6` | `6.5+20250216-2` | `infocmp` CLI — stack buffer overflow in `analyze_string` (crafted terminfo entry) | Not reachable — no exec path (§4 G1) |
| G1 | CVE-2025-69720 | `ncurses-base` | `6.5+20250216-2` | `infocmp` CLI — stack buffer overflow in `analyze_string` (crafted terminfo entry) | Not reachable — no exec path (§4 G1) |
| G1 | CVE-2025-69720 | `ncurses-bin` | `6.5+20250216-2` | `infocmp` CLI — stack buffer overflow in `analyze_string` (crafted terminfo entry) | Not reachable — no exec path (§4 G1) |
| G2 | CVE-2026-119373 | `libsqlite3-0` | `3.46.1-7+deb13u2` | SQLite **FTS5** — heap overflow in `fts5MergeRowidLists()` (detail=none prefix doclists) | Not reachable — SQLite never imported (§4 G2) |
| G3 | CVE-2026-119374 | `libsqlite3-0` | `3.46.1-7+deb13u2` | SQLite **FTS5** — heap overflow in `fts5DoSecureDelete()` (corrupted FTS5 index) | Not reachable — SQLite never imported (§4 G3) |
| G4 | CVE-2026-119379 | `libsqlite3-0` | `3.46.1-7+deb13u2` | SQLite **session extension** — heap overflow in `sqlite3changeset_apply()` (crafted changesets) | Not reachable — SQLite never imported (§4 G4) |
| G5 | CVE-2026-12064 | `curl` | `8.14.1-2+deb13u7` | **curl CLI** — schemeless URL + `--proto-default sftp/scp` bypasses SSH host verification | Not reachable — curl never executed (§4 G5) |
| G5 | CVE-2026-12064 | `libcurl4t64` | `8.14.1-2+deb13u7` | **curl CLI** — schemeless URL + `--proto-default sftp/scp` bypasses SSH host verification | Not reachable — curl never executed (§4 G5) |
| G6 | CVE-2026-16742 | `libsystemd0` | `257.13-1~deb13u1` | **systemd-homed** — local privilege escalation via arbitrary group addition to a homed-managed user | Not reachable — daemon absent (§4 G6) |
| G6 | CVE-2026-16742 | `libudev1` | `257.13-1~deb13u1` | **systemd-homed** — local privilege escalation via arbitrary group addition to a homed-managed user | Not reachable — daemon absent (§4 G6) |
| G7 | CVE-2026-54369 | `libacl1` | `2.3.2-2+b1` | **libacl** — symlink traversal in `acl_get_file()`/`acl_set_file()`/`acl_extended_file()`/`acl_delete_def_file()` | Not reachable — no caller, no privilege (§4 G7) |
| G8 | CVE-2026-76642 | `bsdutils` | `1:2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `libblkid1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `liblastlog2-2` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `libmount1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `libsmartcols1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `libuuid1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `login` | `1:4.16.0-2+really2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `mount` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G8 | CVE-2026-76642 | `util-linux` | `2.41.5-0+deb13u1` | **util-linux `mount`** — helper exit status unchecked before `X-mount.idmap`/`X-mount.owner` post-mount hooks run | Not reachable — no mount workflow, zero caps (§4 G8) |
| G9 | CVE-2026-78408 | `bsdutils` | `1:2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `libblkid1` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `liblastlog2-2` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `libmount1` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `libsmartcols1` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `libuuid1` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `login` | `1:4.16.0-2+really2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `mount` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G9 | CVE-2026-78408 | `util-linux` | `2.41.5-0+deb13u1` | **util-linux `nsenter --join-cgroup`** — leaked root-opened `cgroup.procs` descriptor grants cgroup migration authority | Not reachable — nsenter never executed (§4 G9) |
| G10 | CVE-2026-78409 | `bsdutils` | `1:2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `libblkid1` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `liblastlog2-2` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `libmount1` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `libsmartcols1` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `libuuid1` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `login` | `1:4.16.0-2+really2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `mount` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G10 | CVE-2026-78409 | `util-linux` | `2.41.5-0+deb13u1` | **util-linux `mount` `X-mount.subdir`** — intermediate symlink traversal escapes the detached tree (Linux ≥ 6.15) | Not reachable — no X-mount entries (§4 G10) |
| G11 | CVE-2026-78410 | `bsdutils` | `1:2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `libblkid1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `liblastlog2-2` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `libmount1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `libsmartcols1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `libuuid1` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `login` | `1:4.16.0-2+really2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `mount` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G11 | CVE-2026-78410 | `util-linux` | `2.41.5-0+deb13u1` | **util-linux `mount`** — restricted bind mounts do not pin the source; SUID mount(8) can be redirected (`X-mount.owner/group/mode`) | Not reachable — no SUID mount workflow (§4 G11) |
| G12 | CVE-2026-8458 | `curl` | `8.14.1-2+deb13u7` | **libcurl** — wrong connection reuse for Negotiate-authenticated requests with different service names | Not reachable — no libcurl linkage (§4 G12) |
| G12 | CVE-2026-8458 | `libcurl4t64` | `8.14.1-2+deb13u7` | **libcurl** — wrong connection reuse for Negotiate-authenticated requests with different service names | Not reachable — no libcurl linkage (§4 G12) |
| G13 | CVE-2026-9538 | `perl-base` | `5.40.1-6+deb13u1` | **Perl `Archive::Tar`** — unbounded allocation from a crafted tar header size field (`_read_tar`) | Not reachable — module absent (§4 G13) |

Totals: **51 rows** across **13 groups** (G1–G13); `Status` in the report is `affected` for G1–G12 and
`fix_deferred` for G13; `FixedVersion` is empty for every one (no Debian 13.8 fix at scan time).

## 4. CVE-group disposition and fixed-version status

| Group | CVE(s) | Debian source / trixie (13.8) status | Fixed version where available | Debian tracker & upstream advisory | Instances |
| :--- | :--- | :--- | :--- | :--- | ---: |
| G1 | CVE-2025-69720 | `ncurses` — vulnerable (`no-dsa`, minor) | forky/sid `6.6+20260608-2` (unstable first `6.6+20251231-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2025-69720) · [ncurses NEWS t20251213](https://invisible-island.net/ncurses/NEWS.html#index-t20251213) · [reproducer](https://github.com/Cao-Wuhui/CVE-2025-69720) | 4 |
| G2 | CVE-2026-119373 | `sqlite3` — vulnerable (`no-dsa`, minor) | forky `3.54.1-2`, sid `3.55.0-1` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-119373) · [SQLite bug/info](https://sqlite.org/bugs/info/2026-08-04T08:49:27Z) · fix `e1c9934f` (3.54.0) | 1 |
| G3 | CVE-2026-119374 | `sqlite3` — vulnerable (`no-dsa`, minor) | forky `3.54.1-2`, sid `3.55.0-1`; bookworm not affected (function added in 3.42) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-119374) · [SQLite src/info](https://sqlite.org/src/info/9cd4f9e920) · fix `d9de6eed` (3.54.0) | 1 |
| G4 | CVE-2026-119379 | `sqlite3` — vulnerable (`no-dsa`, minor) | forky `3.54.1-2`, sid `3.55.0-1` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-119379) · [SQLite bug/info](https://sqlite.org/bugs/info/2026-08-16T10:15:25Z) · fix `64459c87` (3.54.0) | 1 |
| G5 | CVE-2026-12064 | `curl` — vulnerable (`no-dsa`, minor) | forky `8.24.0~rc2-1`, sid `8.24.0-1` (unstable first `8.21.0~rc3-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-12064) · [curl advisory](https://curl.se/docs/CVE-2026-12064.html) · fix `ab3bb8cd` (curl-8_21_0) | 2 |
| G6 | CVE-2026-16742 | `systemd` — vulnerable (`no-dsa`, minor) | forky `262.2-1`, sid `263~rc3-1` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-16742) · [GHSA-jm29-p7hh-vjhv](https://github.com/systemd/systemd/security/advisories/GHSA-jm29-p7hh-vjhv) | 2 |
| G7 | CVE-2026-54369 | `acl` — vulnerable (`no-dsa`; fix adds an `acl_*_at()` ABI, not individually backportable) | forky/sid `2.4.0-1` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-54369) · [oss-security](https://www.openwall.com/lists/oss-security/2026/06/29/1) · fix `5906d2868e` (v2.4.0) | 1 |
| G8 | CVE-2026-76642 | `util-linux` — vulnerable (`no-dsa`, minor) | forky/sid `2.42.4-1` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-76642) · [GHSA-m25x-3hj9-m26f](https://github.com/util-linux/util-linux/security/advisories/GHSA-m25x-3hj9-m26f) | 9 |
| G9 | CVE-2026-78408 | `util-linux` — vulnerable (`no-dsa`, minor) | forky/sid `2.42.4-1` (unstable `2.42.4-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-78408) · [GHSA-55fx-f4gg-cfhj](https://github.com/util-linux/util-linux/security/advisories/GHSA-55fx-f4gg-cfhj) · fix `286dd3ff` (v2.42.4) | 9 |
| G10 | CVE-2026-78409 | `util-linux` — vulnerable (`no-dsa`, minor) | forky/sid `2.42.4-1` (unstable `2.42.3-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-78409) · [GHSA-8f2p-47x3-43mv](https://github.com/util-linux/util-linux/security/advisories/GHSA-8f2p-47x3-43mv) | 9 |
| G11 | CVE-2026-78410 | `util-linux` — vulnerable (`no-dsa`, minor) | forky/sid `2.42.4-1` (unstable `2.42.3-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-78410) · [GHSA-rh77-686x-2f2m](https://github.com/util-linux/util-linux/security/advisories/GHSA-rh77-686x-2f2m) | 9 |
| G12 | CVE-2026-8458 | `curl` — vulnerable (`no-dsa`, minor) | forky `8.24.0~rc2-1`, sid `8.24.0-1` (unstable first `8.21.0~rc2-1`) | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-8458) · [curl advisory](https://curl.se/docs/CVE-2026-8458.html) · fix `5e99b73c` (curl-8_21_0) | 2 |
| G13 | CVE-2026-9538 | `perl` — vulnerable, `postponed` (minor; waiting on upstream regressions) | forky/sid `5.44.0-3` | [tracker](https://security-tracker.debian.org/tracker/CVE-2026-9538) · [MetaCPAN CVE announce](https://lists.security.metacpan.org/cve-announce/msg/40396448/) · fix `f9af0142` (Archive::Tar 3.10) | 1 |

**Fixed-version status summary:** at scan time **no** group has a fixed package in Debian 13.8 (`trixie`); Debian
marks them `no-dsa` — mostly "minor issue", with G13 explicitly `postponed` pending upstream regressions. Every
group already has a fix in `forky`/`sid` (and in some cases an earlier unstable upload), i.e. a future base-image
refresh would resolve them without any configuration change on our side.

**Reachability verdicts and their basis** — for all 13 groups the verdict is *not reachable from the seven tool
paths*; **no group is marked "NOT approvable"** because the source inspection (§5) found **no unexpected call path**
to any listed primitive. Per group:

| Group | CVE | Reachability verdict and basis |
| :--- | :--- | :--- |
| G1 | CVE-2025-69720 | **Not reachable — no exec path** — `/usr/bin/infocmp` (ncurses-bin) exists, but the application spawns **no process at all** and no dependency invokes it; exploitation needs a crafted terminfo file passed to `infocmp`. |
| G2 | CVE-2026-119373 | **Not reachable — SQLite never imported** — `libsqlite3` 3.46.1 is present **with** `ENABLE_FTS5`, but `sqlite3` is imported by **zero** files in the app *and* in all installed site-packages; storage is a file-tree key-value store. Exploitation needs application code that builds/runs FTS5 tables. |
| G3 | CVE-2026-119374 | **Not reachable — SQLite never imported** — Same as G2: no `sqlite3` import anywhere; needs an application using FTS5 secure-delete on an attacker-supplied database file. |
| G4 | CVE-2026-119379 | **Not reachable — SQLite never imported** — Same as G2/G3: `ENABLE_SESSION` is compiled in, but no code imports `sqlite3`; needs an application applying untrusted changesets. |
| G5 | CVE-2026-12064 | **Not reachable — curl never executed** — `/usr/bin/curl` exists, but no app code or dependency spawns it (the only `curl` occurrence is a **documentation hint string** in a write-only upload result). The app's HTTP transport is `httpx`/`httplib2`. Precondition is a *tool-layer* CLI invocation with a schemeless URL. |
| G6 | CVE-2026-16742 | **Not reachable — daemon absent** — The `systemd` package (and `systemd-homed`) is **not installed**; only the `libsystemd0`/`libudev1` shared libraries are present, and systemd is not PID 1 in the container. Exploitation requires a running homed daemon managing a local user. |
| G7 | CVE-2026-54369 | **Not reachable — no caller, no privilege** — `libacl1` is present but the `acl` CLI package (`setfacl`) is **absent**; the app has **no `ctypes`** binding and no `acl_*` usage, and the process runs uid 1000 with **zero capabilities** (`CapEff: 0`). The CVE needs a *privileged* caller resolving an attacker-controlled path. |
| G8 | CVE-2026-76642 | **Not reachable — no mount workflow, zero caps** — `/usr/bin/mount` (util-linux) exists, but the app spawns **no process**, holds **no capabilities**, and there is no fstab entry, mount helper or `X-mount.*` configuration in the container. Exploitation needs a privileged mount with an attacker-influenced helper. |
| G9 | CVE-2026-78408 | **Not reachable — nsenter never executed** — `/usr/bin/nsenter` exists, but it is never invoked: no subprocess use in the runtime, `CapEff: 0`, and no privileged operator runs `--join-cgroup` inside this ephemeral container. Exploitation needs that privileged invocation plus an attacker-controlled target. |
| G10 | CVE-2026-78409 | **Not reachable — no X-mount entries** — Same as G8: no privileged mount use, no fstab, no `X-mount.subdir` entry, zero capabilities. |
| G11 | CVE-2026-78410 | **Not reachable — no SUID mount workflow** — Same as G8/G10: the app never invokes `mount`, the container has zero capabilities and no fstab; the CVE needs a SUID `mount(8)` plus an fstab-authorized, replaceable source. |
| G12 | CVE-2026-8458 | **Not reachable — no libcurl linkage** — The app does not link or call libcurl (Python `httpx`/`httplib2` transport) and performs no Negotiate authentication; the only `libcurl` strings in site-packages are **comment URLs** in `httpx/_utils.py`. |
| G13 | CVE-2026-9538 | **Not reachable — module absent** — Trivy attributes the finding to `perl-base`, but **`Archive/Tar.pm` is not installed** in this image (`perl -MArchive::Tar` fails: module not found) and the app never executes Perl. The vulnerable module is not present, let alone invoked. |

## 5. Source-path inspection at upstream `1c802f46` (read-only)

Cloned the public repository at the pinned commit and inspected it read-only (no build, no execution):

```bash
git clone https://github.com/taylorwilsdon/google_workspace_mcp.git /tmp/opencode/gw-src
git -C /tmp/opencode/gw-src checkout 1c802f46da111eaed4106c2394ae25f41f0714ad   # "chore: release v2.10.2"
```

**5.1 Primitive greps in the source (excluding `tests/`)**

| Pattern (case-insensitive, `*.py`) | Hits | Result |
| :--- | ---: | :--- |
| `infocmp` | 0 | ncurses CLI never referenced |
| `sqlite3` / `fts5` / `changeset` | 0 / 0 / 0 | no SQLite usage of any kind |
| `subprocess` / `Popen` / `os.system` / `pty.spawn` (runtime dirs: `core auth gmail gdrive gcalendar main.py`) | 0 | the server never spawns a process |
| `ctypes` / `CDLL` | 0 | no C-library bindings (no libacl/infocmp path) |
| `homed` / `nsenter` / `Archive::Tar` / `setfacl` / `posix_acl` / `libcurl` / `tarfile` | 0 | primitives never referenced |
| `proxy=` / `HTTP_PROXY` / `proxies=` (runtime dirs) | 0 | no proxy configuration |
| `curl ` | 1 | **doc-string only**: `gdrive/drive_helpers.py:991` renders a `curl --upload-file …` hint in an upload result (write path, excluded by `--read-only`); never executed |
| `acl_` | 15 | **different concept and not in the read surface**: Google Calendar **API ACL** (calendar-sharing) helpers in `calendar_helpers.py` (`_ACL_ROLES`, `_resolve_acl_role`, `_build_acl_scope`), used only by the calendar *write* tools — not POSIX `libacl`, and not called by any of the seven read tools |

**5.2 The seven tool call graphs** (AST callee extraction of each tool body at the pinned commit)

| Tool | Resolved call surface | Listed primitives touched |
| :--- | :--- | :--- |
| `search_gmail_messages` | `require_google_service` → `users().messages().list()`; header formatting; `handle_http_errors` | none |
| `get_gmail_message_content` | `users().messages().get()`; MIME/body decoding; attachment/body extraction; `read_gmail_message_page` | none |
| `get_gmail_messages_content_batch` | `new_batch_http_request()`; `users().messages().get()`; per-message extraction/formatting | none |
| `search_drive_files` | `files().list()`; query escaping/normalisation; MIME resolution | none |
| `get_drive_file_content` | `files().get()`, `_read_drive_file_body` → `download_media_bytes` (`MediaIoBaseDownload` into memory); in-memory Office/XML text extraction | none |
| `list_calendars` | `calendarList().list().execute()` | none |
| `get_events` | `events().list().execute()`; time/meeting-link formatting | none |

The registered server surface is **exactly these seven tools** (`--tool-tier core --tools gmail calendar drive`,
offline `tools/list` probe in `tool-surface-probe.txt`): every other upstream tool module — including all
write/upload/share/download-url code paths — is **not registered**, so those paths are unreachable even in
principle, not merely unused. Transitive imports of the seven modules are `httpx`, `httplib2`, `googleapiclient`, `email`/`mimetypes`/`html` parsing,
`zipfile`/`zlib` (in-memory Office text), `tempfile`, `pathlib`. No `subprocess`, `sqlite3`, `ctypes`, `tarfile`,
`perl`, mount or systemd surface appears in that closure.

**5.3 Dependency-tree greps inside the exact image** (`/app/.venv/lib/python3.13/site-packages`)

| Pattern | Files | Result |
| :--- | ---: | :--- |
| `import sqlite3` / `from sqlite3` | **0** | no dependency uses SQLite at all |
| `infocmp` | 0 | — |
| `acl_set_file` / `acl_get_file` | 0 | no libacl usage |
| `nsenter` | 0 | — |
| `Archive::Tar` | 0 | — |
| `libcurl` | 2 | **comment URLs only** (`httpx/_utils.py`, `httpx2/_utils.py` — `CURLOPT_NOPROXY` documentation links) |
| `"curl"` / `'/usr/bin/curl'` invocation | 0 | no code spawns curl (remaining matches are SPDX license data / Pygments keyword lists) |

**5.4 In-image presence of each primitive surface**

| Primitive surface | Present in the image? | Invoked by the seven tool paths? |
| :--- | :--- | :--- |
| `infocmp` (ncurses-bin) | yes, `/usr/bin/infocmp` | **no** — zero process creation |
| SQLite (libsqlite3 3.46.1, `ENABLE_FTS5` + `ENABLE_SESSION`) | library yes; `sqlite3` importable from the system interpreter | **no** — zero `sqlite3` imports (app **and** site-packages) |
| curl CLI / libcurl | yes (`/usr/bin/curl`, `libcurl4t64`) | **no** — `httpx`/`httplib2` transport; no curl execution |
| systemd-homed | **no** — `systemd` package absent, `systemd-homed` binary/unit absent, systemd not PID 1 | n/a |
| libacl (`acl_*_file`) | library yes (`libacl1`); `acl` package / `setfacl` **absent** | **no** — no `ctypes`, no `acl_*` calls |
| `mount` / `nsenter` (util-linux) | yes (`/usr/bin/mount`, `/usr/bin/nsenter`) | **no** — zero subprocess, `CapEff: 0`, no fstab/X-mount entries |
| Perl + `Archive::Tar` | `perl-base` yes, **`Archive/Tar.pm` absent** (`perl -MArchive::Tar` → module not found) | **no** — Perl never executed |

## 6. Limits of this assessment (stated explicitly)

- **Presence ≠ reachability, and reachability ≠ risk acceptance.** Several affected **binaries and libraries are
  present**; the finding is that no production call path reaches them. Any future change that introduces
  `subprocess`, SQLite usage, Perl execution, privileged mount/ACL operations, or a shell inside this container
  invalidates the corresponding verdict and requires a new assessment.
- **Third-party image.** The code is upstream's at a pinned commit; the verdicts bind to that commit and to the
  digests in §1. An image/tool-surface change is a stated PO/security **reopen condition** and re-triggers the full
  audit (`README.md` §4–§5).
- **Capability/rootfs controls are the compensating controls.** `--cap-drop=ALL` + `no-new-privileges` +
  read-only rootfs + non-root uid + ephemeral process are what bound the exploitability of the present-but-unused
  primitives; cgroup enforcement is host-conditional (MADR-0024 residual).
- **No severity waiver.** The 5 **fixable** HIGH findings (`pip` vendored `msgpack`/`setuptools`/`urllib3`) are
  outside this matrix — they belong to the AC7 blocker tracked on the PR, and are **not** dispositioned by this
  document.
- **Disposition owner.** Acceptance of the 51 unfixed HIGH instances remains with `@fpittelo` + `@cyber-security`;
  this matrix supplies the reachability evidence only.

## 7. Reproduction

```bash
gzip -dc docs/evidence/2026-12-14-google-workspace-mcp/trivy-report.json.gz > /tmp/opencode/trivy.json
python3 - <<'PY'
import json
d = json.load(open("/tmp/opencode/trivy.json"))
rows = [v for r in d["Results"] if r.get("Class") == "os-pkgs"
        for v in (r.get("Vulnerabilities") or []) if v["Severity"] == "HIGH"]
print(len(rows), "instances", len({v["VulnerabilityID"] for v in rows}), "CVE groups")
PY
# source inspection (read-only), per-pattern counts
git clone https://github.com/taylorwilsdon/google_workspace_mcp.git /tmp/opencode/gw-src
git -C /tmp/opencode/gw-src checkout 1c802f46da111eaed4106c2394ae25f41f0714ad
for pat in infocmp sqlite3 fts5 changeset nsenter "Archive::Tar" setfacl posix_acl libcurl tarfile; do
  printf "%s=%s
" "$pat" "$(grep -rn --include=*.py -i -- "$pat" /tmp/opencode/gw-src --exclude-dir=tests | wc -l)"
done
printf "process_spawn=%s
" "$(grep -rn --include=*.py -E 'subprocess|Popen|os\.system|pty\.spawn'   /tmp/opencode/gw-src/core /tmp/opencode/gw-src/auth /tmp/opencode/gw-src/gmail   /tmp/opencode/gw-src/gdrive /tmp/opencode/gw-src/gcalendar /tmp/opencode/gw-src/main.py | wc -l)"
printf "ctypes=%s
" "$(grep -rn --include=*.py -E 'ctypes|CDLL' /tmp/opencode/gw-src --exclude-dir=tests | wc -l)"
# expected: every primitive 0, process_spawn 0, ctypes 0; only `curl ` (1, doc-string) and `acl_` (15, Calendar API) differ
```
