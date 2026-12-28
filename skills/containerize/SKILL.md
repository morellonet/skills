---
name: containerize
description: Package an existing application repository into a minimal, hardened, vulnerability-scanner-clean Docker stack with an automaint-compatible image-builder, hardened docker-compose.yml, and optional restore-test. Use when asked to containerize an app repo or add a hardened Docker/Compose option to an existing project.
license: MIT
compatibility: Requires Docker Engine / BuildKit and Docker Compose for building and validating stacks; bash for running scripts/verify-stack.sh; optional vulnscan/scan-coverage for ELF package attribution checks.
metadata:
  author: morellonet
  version: "1.0.0"
---

# Containerize an Application for `automaint` + `vulnscan`

Follow this workflow whenever you are pointed at an application repository and asked to add a containerized deployment option aligned with the minimal-base, scanner-visible, hardened Compose pattern.

## 1. Inspect the Target Repository

Before writing any files, determine:
1. **Language & build system:** Static compiled binary (Go, Rust, C/C++) vs. interpreted/dynamic runtime (Python, Node.js, PHP, shell/tools).
2. **Runtime dependencies:** System libraries, CA certificates, `tzdata`, or external CLI tools.
3. **Ports & healthcheck endpoint:** Which unprivileged port (>= 1024) the app listens on and what HTTP/CLI check proves readiness (needed for `automaint` automatic rollback).
4. **Writable paths & state:** Any paths written at runtime (temp dirs, SQLite databases, uploaded data, config files). Under `read_only: true`, ephemeral writes must target bounded `tmpfs` mounts and persistent data must target bind mounts or volumes.
5. **Secrets:** Build-time secrets must use BuildKit `--mount=type=secret`, never `ARG` or `ENV` in the Dockerfile. Runtime secrets must come from `.env` (`chmod 600`) or mounted secret files (`chmod 600`), never baked into the image.

## 2. Choose the Minimal Base Image

Read [references/base-images.md](./references/base-images.md) and pick the right template from `assets/templates/`:

| App Type | Preferred Base | Template |
|---|---|---|
| Static binary (`CGO_ENABLED=0` Go, static Rust/C) | `dhi.io/static` (or `scratch` fallback via `ARG`) | [assets/templates/Dockerfile.go-static](./assets/templates/Dockerfile.go-static) |
| Python app | `dhi.io/python:3-alpine3.23` (or `python:3.13-alpine` fallback via `ARG`) | [assets/templates/Dockerfile.python-minimal](./assets/templates/Dockerfile.python-minimal) |
| Dynamic/interpreted or Alpine-packaged tools (Nginx/Lighttpd/PHP/Node/C) | `dhi.io/alpine-base:3.23` (or `alpine:3.23` fallback via `ARG`) | [assets/templates/Dockerfile.alpine-apk-merge](./assets/templates/Dockerfile.alpine-apk-merge) |

**Scanner coverage rule (`vulnscan` / `syft` / `grype`):**
- Never copy bare binaries without package metadata.
- For Alpine packages added in a multi-stage build, install into an isolated `/r` root with `apk add --no-scripts`, copy only added files into `/out`, and **merge** `/extra-installed` into `/lib/apk/db/installed` so `syft` and `grype` attribute every binary and library.
- Always run `scan-coverage` (if available) to verify **0 unattributed ELF binaries** and properly versioned Go main modules.

## 3. Generate the Stack Files

Create the container stack (either in the repo root or a `deploy/docker/` / `docker/` subdirectory — keep `Dockerfile`, `image-builder`, `docker-compose.yml`, `.dockerignore`, and `env.example` together):

1. **`Dockerfile`** (`# syntax=docker/dockerfile:1.7`):
   - Parameterize base images with top-level `ARG`s so both DHI and public community bases work.
   - Run as non-root (`USER 65532:65532` or `1000:1000`), pre-creating any writable mount points owned by the runtime UID:GID in the build stage.
   - Include standard `org.opencontainers.image.*` labels and a `HEALTHCHECK`.
2. **`image-builder`** (executable `chmod 755`):
   - Start from [assets/templates/image-builder](./assets/templates/image-builder).
   - Must support `--push`, `--no-push`, `--version <tag>`, and `-h|--help`.
   - Always builds with `docker build --pull --no-cache` and tags `<image>:latest` and `<image>:YYYYMMDD`.
   - Runs automated smoke tests against the freshly built container (e.g. CLI `--help`, compiled code check, or HTTP health endpoint).
   - Runs `scan-coverage` if `SCAN_COVERAGE` or a sibling `vulnscan/scan-coverage` exists.
   - With `--push`, tags and pushes `HUB_REPO` (`<namespace>/<image>`) with retries.
3. **`docker-compose.yml`** (`chmod 644`):
   - Start from [assets/templates/docker-compose.yml](./assets/templates/docker-compose.yml) and review [references/compose-hardening.md](./references/compose-hardening.md).
   - Set `pull_policy: never` for locally built images (so `automaint` / `cc.sh -buildupdate` never tries to pull a local tag from Docker Hub), OR use `${IMAGE_REF:-<namespace>/<app>:latest}` for published images.
   - Set `read_only: true`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, bounded `tmpfs` (matching runtime `PUID:PGID`), `cpus`, `mem_limit`, `memswap_limit`, `pids_limit`, and `healthcheck`.
4. **`.dockerignore` & `env.example`**:
   - Exclude `.git`, `.env`, `data/`, `*.log`, tests, and docs from build context.
   - Provide `env.example` with non-secret defaults and clear comments; never commit `.env`.
5. **Optional `restore-test` & `backup-paths`**:
   - If the app stores SQLite/persistent data, add an executable `restore-test` script ([assets/templates/restore-test](./assets/templates/restore-test)) that verifies the restored copy starts or passes integrity checks when `automaint` runs its weekly restore test.
   - If critical state lives outside the stack directory, document or add `backup-paths`.

## 4. Verify Before Finishing

Run [scripts/verify-stack.sh](./scripts/verify-stack.sh) on the generated stack directory and execute a local build:

```bash
bash /path/to/skills/containerize/scripts/verify-stack.sh /path/to/stack
cd /path/to/stack && ./image-builder
docker compose config -q
```

Confirm all checks pass (0 errors, Compose validates, image builds, smoke test passes, and `scan-coverage` reports 0 unattributed ELFs when available). For architectural contracts and operator workflows, see [references/architecture.md](./references/architecture.md) and [references/runbook.md](./references/runbook.md).
