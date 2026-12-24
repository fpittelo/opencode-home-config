---
name: docker-expert
description: "HOME containerization guide: multi-stage Rust distroless/scratch and Python 3.12 uv slim non-root images, rootless Podman local commands (MADR-0024), Docker CI builds, GHCR tagging, and container hardening."
---

# Docker Expert (HOME Stack)

Guide for the stack HOME actually runs — Rust control plane (Kratos) and
Python 3.12 MCP servers — with **rootless Podman locally (MADR-0024) and Docker
in CI**; shared conventions live in [agents/devops.md](../../agents/devops.md).

## 1. Runtime Split (MADR-0024)

- **Local:** rootless, daemonless **Podman**; the harness resolves the runtime
  from `CONTAINER_RUNTIME` (default `podman`). `podman system service*` and
  `podman machine*` are denied in the root bash deny tail — never script them.
- **CI:** GitHub-hosted runners are Docker-native (`docker/login-action`,
  `docker/build-push-action`); workflows stay unchanged (MADR-0024 D1).

```bash
podman build -t ghcr.io/fpittelo/<repo>:local .
# --userns=keep-id keeps bind mounts host-owned (--user 1000:1000 maps to a host subuid, #418).
podman run --rm --userns=keep-id --read-only --tmpfs /tmp:noexec,nosuid,size=1g \
  --memory=4g --memory-swap=4g --cpus=2.0 -v "$PWD:/workspace:rw" -w /workspace \
  ghcr.io/fpittelo/harness-runner-python:latest \
  bash -c "uv sync --frozen && uv run pytest -W error"
```

## 2. Rust Multi-Stage (distroless / scratch)

```dockerfile
FROM rust:1.100-slim-bookworm AS builder
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' > src/main.rs && cargo build --release && rm -rf src
COPY . .
RUN cargo build --release
FROM gcr.io/distroless/cc-debian12:nonroot AS runtime
COPY --from=builder /src/target/release/kratos /usr/local/bin/kratos
USER nonroot:nonroot
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/kratos"]
```

`FROM scratch` only for a fully static musl binary; a glibc-linked binary needs `distroless/cc`.

## 3. Python 3.12 `uv` Multi-Stage (slim, non-root)

```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
RUN groupadd -g 1001 appgroup && useradd -u 1001 -g appgroup -s /usr/sbin/nologin -m appuser
COPY --from=builder --chown=appuser:appgroup /app/.venv /app/.venv
COPY --from=builder --chown=appuser:appgroup /app/src /app/src
USER appuser
ENTRYPOINT ["python", "-m", "service_mcp.server"]
```

`uv sync --frozen --no-dev` installs runtime deps only — declare the dev
toolchain (`pytest`, `ruff`, `black`, `isort`, `mypy`) with `uv add --dev`.

## 4. `.dockerignore` & GHCR Tagging

Exclude `.git`, `.venv`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `target/`, `tests/`, `*.env`, `.secrets*`.

- `main` (trunk) → `ghcr.io/fpittelo/<repo>:latest`; release tag `vX.Y.Z`
  (MADR-0017) → `:vX.Y.Z`; feature branches → optional `:feature-<slug>`;
  PR builds verify only and never push.
- Prefer **public** packages (anonymous pull — no `podman login` credential file
  on the host, MADR-0024 C5); CI logs in with `GITHUB_TOKEN`.

## 5. Compose & CI Notes

Compose v2 has no top-level `version:` key — drop it, keep the hardening:

```yaml
services:
  app:
    build: { context: ., target: runtime }
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    user: "1001:1001"
    healthcheck:
      test: ["CMD", "python", "-c", "import service_mcp.server"]
      interval: 30s
      retries: 3
```

CI parity with [agents/devops.md](../../agents/devops.md): Lint → Test →
Security scan (dependency audit + gitleaks) → Docker build; any warning or
failure fails the pipeline, verified by [agents/code-reviewer.md](../../agents/code-reviewer.md) gate 5.

## 6. Security Hardening Checklist

- [ ] Multi-stage build: no toolchain, cache or source bloat in the final stage
- [ ] Non-root `USER` with a fixed UID/GID (1001) — never root or the default
- [ ] Minimal, version-pinned base image (distroless, scratch, or `-slim`)
- [ ] No secrets in `ENV`/`ARG`/`COPY`/layers; BuildKit `--mount=type=secret` if unavoidable
- [ ] `.dockerignore` excludes `.git`, `.venv`, tests, caches and env files
- [ ] Read-only root filesystem, `cap_drop: [ALL]`, `no-new-privileges:true`, bounded memory/CPUs/pids
- [ ] `HEALTHCHECK` transport-safe (no network probe for stdio MCP); `gitleaks` and dependency audit (`pip-audit --strict`, `cargo audit`, `cargo deny`) green in CI
