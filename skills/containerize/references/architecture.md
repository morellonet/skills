# containerize Skill Architecture

## 1. Purpose & Design Philosophy

The `containerize` skill bridges the gap between **agentic LOB application development** and **low-maintenance production security** for small and medium-sized organizations. Instead of letting each new application invent ad-hoc `Dockerfile`s with bloated base images, root processes, or missing healthchecks, the skill enforces one unified, minimal, single-node Compose contract.

- **Single-node target:** Outputs are self-contained Docker Compose stacks intended for single-node hosts—no Kubernetes manifests or centralized fleet orchestration.
- **Complementary yet independent:** Generated stacks run cleanly with plain `docker compose up -d`, and unlock automated nightly rebuilds, rollbacks, backups, and CVE tracking when placed under `automaint` + `vulnscan`.

---

## 2. Build-to-Operate Contract

```mermaid
flowchart LR
  subgraph Build["Build Contract (image-builder + Dockerfile)"]
    Base["Minimal Base (dhi.io/static, python, or alpine-base)"]
    Merge["Isolated /r apk-merge -> /lib/apk/db/installed"]
    Builder["./image-builder (--push / --no-push / --no-cache)"]
    Cov["scan-coverage (0 unattributed ELFs)"]
  end

  subgraph Runtime["Runtime Hardening (docker-compose.yml)"]
    User["Non-root USER (65532:65532)"]
    RO["read_only: true + bounded tmpfs"]
    Caps["cap_drop: ALL + no-new-privileges:true"]
    Health["HEALTHCHECK (enables automaint rollback)"]
    Pull["pull_policy: never (local builds) or registry ref"]
  end

  subgraph Ops["Day-2 Operations (Single Host)"]
    AM["automaint (Backup -> Rebuild -> Update -> Rollback)"]
    VS["vulnscan (Syft SBOM -> Grype CVE Report)"]
  end

  Base --> Merge --> Builder --> Cov
  Builder --> Runtime
  Health --> AM
  Pull --> AM
  Cov --> VS
```

---

## 3. Core Technical Contracts

1. **Minimal Base & Scanner Attribution:**
   - Compiled static binaries (Go `CGO_ENABLED=0`, static Rust/C) use `dhi.io/static` (or `scratch`/distroless `ARG` fallback) with embedded Go build metadata.
   - Alpine/interpreted applications use `dhi.io/alpine-base` or `dhi.io/python` (with public Alpine `ARG` fallbacks). Extra Alpine packages are installed into an isolated `/r` root with `--no-scripts`, copied selectively, and their records merged into `/lib/apk/db/installed` so `syft` and `grype` attribute every binary and library.
2. **`automaint` `image-builder` Contract:**
   - Declares `IMAGE=<name>` (parsed by `cc.sh` to track built images and pre/post build IDs).
   - Supports `--push`, `--no-push`, `--version <tag>`, and `-h|--help`.
   - Always builds with `docker build --pull --no-cache` so base-image security patches are picked up automatically on every nightly rebuild.
   - Runs container smoke tests and `scan-coverage` before pushing or completing.
3. **Hardened Compose & Rollback Contract:**
   - Every service sets `read_only: true`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, bounded `tmpfs`, `cpus`, `mem_limit`, `memswap_limit`, and `pids_limit`.
   - Every service defines a `healthcheck` so `automaint` (`cc.sh -healthwait`) can detect broken updates and roll back automatically.
   - Locally built stacks set `pull_policy: never` so `automaint` updates restart against the freshly built local image without attempting an external registry pull.
4. **Optional Data Assurance (`restore-test` & `backup-paths`):**
   - Stateful stacks include an executable `restore-test` script invoked against the restored scratch snapshot during `automaint`'s weekly restore verification.
