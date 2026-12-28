# Docker Compose Hardening Checklist

Every `docker-compose.yml` generated for `automaint` + `vulnscan` should satisfy these controls:

1. **Unprivileged User**
   - Set `user: '${PUID:-65532}:${PGID:-65532}'` (or match the image's non-root UID, e.g. `65532:65532` or `1000:1000`).
   - Never run application workloads as `root` unless strictly unavoidable.

2. **Read-Only Root Filesystem**
   - Set `read_only: true`.
   - Add bounded `tmpfs` mounts for ephemeral runtime directories (`/tmp`, `/run`), specifying `uid`, `gid`, `mode`, and `size` (e.g. `size=64m`).

3. **Drop Capabilities & Block Privilege Escalation**
   - Always set:
     ```yaml
     cap_drop:
       - ALL
     security_opt:
       - no-new-privileges:true
     ```
   - Only add back the minimum required capability (`cap_add`) if binding a privileged port or raw ICMP cannot be avoided (prefer unprivileged ports >= 1024 mapped in `ports:`).

4. **Resource Limits**
   - Always define `cpus`, `mem_limit`, `memswap_limit` (equal to `mem_limit` to disable swap), and `pids_limit`.

5. **Healthcheck (Required for `automaint` Rollback)**
   - Define `healthcheck:` in `docker-compose.yml` or `Dockerfile` so `cc.sh` / `automaint` can verify the new container becomes `healthy` after an update and automatically roll back to the previous image if it fails.

6. **Local vs. Published Image Policy**
   - If the stack is built only locally (`./image-builder` without pushing to a registry), set `image: <app>:latest` and `pull_policy: never` so `automaint`'s `docker compose pull` skips it.
   - If published to a registry, set `image: ${IMAGE_REF:-<namespace>/<app>:latest}` without `pull_policy: never`.

7. **Secrets & File Modes**
   - Keep `docker-compose.yml` mode `644` and `.env` mode `600`.
   - Never hardcode passwords, API keys, or private hostnames in `docker-compose.yml` or `Dockerfile`.
