# containerize Skill Operations Runbook

Guide for installing the `containerize` skill, directing an agent to containerize an LOB application, auditing the output, and operating it on a single Docker Compose host.

---

## 1. Installing the Skill

Install via the Agent Skills CLI:

```bash
npx skills add morellonet/skills --skill containerize
```

Or clone the `skills` repository and symlink `skills/containerize` into your AI coding agent's skills directory:

```bash
git clone https://github.com/morellonet/skills.git

# Antigravity CLI
mkdir -p ~/.gemini/antigravity-cli/skills
ln -s "$PWD/skills/skills/containerize" ~/.gemini/antigravity-cli/skills/containerize

# Claude Code
mkdir -p ~/.claude/skills
ln -s "$PWD/skills/skills/containerize" ~/.claude/skills/containerize
```

---

## 2. Containerizing an Existing LOB Repository

1. Open your agent inside (or pointed at) the target application repository.
2. Prompt the agent:
   > *"Use the `containerize` skill to add a minimal, hardened Docker and Compose deployment option for this repository, including an `automaint`-compatible `image-builder` and `healthcheck`."*
3. Review the generated files (`Dockerfile`, `image-builder`, `docker-compose.yml`, `.dockerignore`, `env.example`, and optional `restore-test` / `backup-paths`).

---

## 3. Auditing & Verifying Generated Stacks

Run the automated static and build verifier before deploying:

```bash
/path/to/skills/skills/containerize/scripts/verify-stack.sh /path/to/app-stack --build
```

What `verify-stack.sh` checks:
- Presence and permissions of `Dockerfile`, `docker-compose.yml`, and executable `image-builder` (`chmod +x`).
- `image-builder` handles `--push`, `--no-push`, `-h|--help`, declares `IMAGE=`, uses `--no-cache`, and passes `bash -n`.
- `Dockerfile` ends with a non-root `USER`.
- `docker-compose.yml` enforces `read_only: true`, `cap_drop: ALL`, `no-new-privileges:true`, `mem_limit`, `pids_limit`, and `healthcheck`, and passes `docker compose config -q`.
- With `--build`, runs `./image-builder` (which executes the smoke test and `scan-coverage` if available).

---

## 4. Deploying on a Single Node with `automaint` & `vulnscan`

1. Place the stack directory under your host's `STACKS_DIR` (for example, `~/stacks/my-lob-app/`).
2. Create `.env` from `env.example` (`chmod 600 .env`) and start the stack:
   ```bash
   docker compose up -d
   ```
3. On the next nightly run (or immediately via `docker exec automaint automaint run`), `automaint` will:
   - Back up the stack (and test SQLite / `restore-test` weekly).
   - Rebuild the image on fresh bases via `./image-builder`.
   - Restart changed containers and verify `healthcheck` (rolling back automatically if unhealthy).
   - Trigger `vulnscan` so the HTML/email report reflects the new build with full package attribution.
