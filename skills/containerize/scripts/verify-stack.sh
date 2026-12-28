#!/usr/bin/env bash
# verify-stack.sh: validate a containerized stack directory against the
# automaint + vulnscan hardening & build contract.
#
# Usage:
#   ./scripts/verify-stack.sh <stack-dir> [--build]

set -euo pipefail

STACK_DIR="${1:-}"
BUILD=0
shift || true
for arg in "$@"; do
    case "$arg" in
        --build) BUILD=1 ;;
        -h|--help) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
        *) echo "unknown arg: $arg" >&2; exit 2 ;;
    esac
done

[[ -n "$STACK_DIR" && -d "$STACK_DIR" ]] || { echo "usage: verify-stack.sh <stack-dir> [--build]" >&2; exit 2; }
cd "$STACK_DIR"

errors=0
ok()   { echo "  ✓ $*"; }
fail() { echo "  ✗ $*" >&2; errors=$((errors + 1)); }

echo "==> Checking stack in $STACK_DIR"

for req in Dockerfile docker-compose.yml image-builder; do
    if [[ -f "$req" ]]; then ok "$req exists"; else fail "$req is missing"; fi
done

if [[ -f image-builder ]]; then
    if [[ -x image-builder ]]; then ok "image-builder is executable"; else fail "image-builder must be executable (chmod +x)"; fi
    for pat in --push --no-push -h\|--help; do
        if grep -qE -- "$pat" image-builder; then ok "image-builder handles $pat"; else fail "image-builder missing $pat flag handling"; fi
    done
    if grep -q -- "--no-cache" image-builder; then ok "image-builder uses --no-cache"; else fail "image-builder should pass --no-cache"; fi
    if grep -qE 'IMAGE:?=' image-builder; then ok "image-builder declares IMAGE="; else fail "image-builder must declare IMAGE= for cc.sh"; fi
    if bash -n image-builder; then ok "image-builder passes bash -n"; else fail "image-builder syntax error"; fi
fi

if [[ -f Dockerfile ]]; then
    last_user="$(grep -E '^\s*USER\s+' Dockerfile | tail -n 1 | awk '{print $2}' || true)"
    if [[ -z "$last_user" ]]; then
        fail "Dockerfile must set a non-root USER"
    elif [[ "$last_user" == "0" || "$last_user" == "0:"* || "$last_user" == "root" || "$last_user" == "root:"* ]]; then
        fail "Dockerfile final USER must not be root ($last_user)"
    else
        ok "Dockerfile final USER is non-root ($last_user)"
    fi
fi

if [[ -f docker-compose.yml ]]; then
    for field in "read_only: true" "cap_drop:" "no-new-privileges:true" "mem_limit:" "pids_limit:" "healthcheck:"; do
        if grep -qF "$field" docker-compose.yml; then ok "compose sets $field"; else fail "compose missing $field"; fi
    done
    if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
        if docker compose config -q; then ok "docker compose config valid"; else fail "docker compose config failed"; fi
    fi
fi

if [[ -f restore-test && ! -x restore-test ]]; then
    fail "restore-test exists but is not executable"
fi

if [[ "$BUILD" -eq 1 && -x image-builder ]]; then
    if ./image-builder; then ok "image-builder succeeded"; else fail "image-builder failed"; fi
fi

if [[ "$errors" -gt 0 ]]; then
    echo "==> FAILED with $errors error(s)" >&2
    exit 1
fi
echo "==> All stack checks passed"
