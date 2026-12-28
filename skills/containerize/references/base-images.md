# Base Image Selection & Scanner Visibility

## Why Minimal Bases + Package Metadata Matter

`vulnscan` uses `syft` to catalog packages and `grype` to match advisories. If you install packages into a shell-less or distroless image without preserving package records—or copy unattributed C/C++ shared libraries—vulnerabilities become invisible to scanners.

## Decision Tree

1. **Static Binary (Go with `CGO_ENABLED=0`, static Rust/musl, static C)**
   - **Runtime:** `dhi.io/static` (or `gcr.io/distroless/static-debian12:nonroot` / `scratch` with CA certs).
   - **Why:** Zero package manager, tiny surface (< 10 MB), Go build info embedded in the binary gives `syft` exact Go module & stdlib versions.
   - **Go build flags:** `CGO_ENABLED=0`, `go build -trimpath -ldflags "-w -s -X main.version=${VERSION}"`.

2. **Python Application**
   - **Runtime:** `dhi.io/python:3-alpine3.23` (fallback `ARG`: `python:3.13-alpine`).
   - **Build stage:** `dhi.io/python:3-alpine3.23-dev` (or `python:3.13-alpine`).
   - Install pure-Python or wheel dependencies into a clean `/out` or virtual environment so `site-packages` metadata (`*.dist-info`) is preserved for `syft`.
   - If extra Alpine packages (like `tzdata` or `docker-cli`) are needed, use the isolated `/r` apk-merge pattern.

3. **Alpine + Extra Packages (Nginx, Lighttpd, PHP, C tools, Shell scripts)**
   - **Runtime:** `dhi.io/alpine-base:3.23` (fallback `ARG`: `alpine:3.23`).
   - **Isolated apk-merge pattern:**
     ```dockerfile
     COPY --from=runtime /lib/apk/db/installed /runtime-installed
     RUN apk add --no-cache --root /r --initdb --keys-dir /etc/apk/keys \
             --repositories-file /etc/apk/repositories --no-scripts ${PACKAGES} \
      && sed -n 's/^P://p' /runtime-installed | sort > /have \
      && awk 'NR==FNR { have[$0]; next } \
              FNR==1  { RS = ""; ORS = "\n\n" } \
              { match($0, /(^|\n)P:[^\n]*/); p = substr($0, RSTART, RLENGTH); \
                sub(/^\n?P:/, "", p); if (!(p in have)) print }' \
             /have /r/lib/apk/db/installed > /extra-installed \
      && awk '/^F:/ { d = substr($0, 3) } /^R:/ { f = substr($0, 3); print (d ? d "/" f : f) }' \
             /extra-installed > /files \
      && mkdir -p /out/lib/apk/db \
      && tar -C /r -cf - -T /files | tar -C /out -xf - \
      && cat /runtime-installed /extra-installed > /out/lib/apk/db/installed
     ```
   - This transfers ONLY the newly added packages and appends their exact apk records to `/lib/apk/db/installed` in the runtime image.
