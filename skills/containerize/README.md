# containerize

**Agent Skill for turning any existing line-of-business (LOB) application repository into a minimal, hardened, scanner-clean Docker Compose stack ready for `automaint` and `vulnscan`.**

---

## Design Philosophy & Purpose

Small and medium-sized organizations increasingly build internal LOB applications rapidly using agentic coding tools. Containerizing those applications consistently—with minimal attack surface, full vulnerability scanner attribution, and safe automated updates—is tedious to get right by hand on every project.

`containerize` encodes that entire production pattern into a portable `SKILL.md`, vetted templates under [`assets/templates/`](./assets/templates/), and an automated stack verifier ([`scripts/verify-stack.sh`](./scripts/verify-stack.sh)):

- **Single-node Compose simplicity:** Targets self-contained Docker Compose stacks on a single host—no Kubernetes, Helm, or distributed control plane required.
- **Complementary with `automaint` & `vulnscan`:** Produces stacks that automatically participate in nightly rebuilds, healthcheck-gated rollbacks, backup restore verification, and daily CVE reporting.
- **Scanner-clean by construction:** Ensures `syft` and `grype` (`vulnscan`) can attribute 100% of executables and packages (0 unattributed ELF binaries).

---

## End-to-End Lifecycle with `automaint` & `vulnscan`

```mermaid
flowchart LR
  Repo["Existing LOB App Repo"]
  Agent["Coding Agent + containerize skill"]
  Stack["Hardened Stack (Dockerfile + image-builder + docker-compose.yml + restore-test)"]
  Auto["automaint (Nightly Backup, Rebuild, Healthcheck Rollback)"]
  VS["vulnscan (Daily Syft/Grype Scan + HTML/Email Report)"]

  Repo --> Agent
  Agent -->|"Generates & verifies via verify-stack.sh"| Stack
  Stack -->|"Deploys on single Docker host"| Auto
  Auto -->|"Rebuilds fresh base images & validates health"| Stack
  Auto -.->|"baseline + daily --maintenance -"| VS
  Stack -->|"0 unattributed ELFs in scan-coverage"| VS
```

---

## Complementary Ecosystem (Independent by Design)

| Project | Role | Relationship |
|---|---|---|
| **[containerize](https://github.com/morellonet/skills/tree/main/skills/containerize)** | Agent skill + templates + `verify-stack.sh` | Guides an agent to containerize an app repo with minimal bases, `image-builder`, hardened Compose, and optional `restore-test` |
| **[automaint](https://github.com/morellonet/automaint)** | Single-node nightly backup, restore-test, rebuild, update, rollback | Automatically discovers and runs `image-builder`, waits on `healthcheck` for rollback, and invokes `restore-test` |
| **[vulnscan](https://github.com/morellonet/vulnscan)** | Single-node daily CVE report & update tracker | Scans the resulting images with full package visibility and flags pending updates or rebuilds |

For technical contracts and base-image attribution details, see [`references/architecture.md`](./references/architecture.md). For installation and operator workflows, see [`references/runbook.md`](./references/runbook.md).

---

## Installing & Using the Skill

### Option 1: Install via Agent Skills CLI
```bash
npx skills add morellonet/skills --skill containerize
```

### Option 2: Manual Install (Claude Code, Antigravity, Gemini CLI, Codex, Cursor)
```bash
git clone https://github.com/morellonet/skills.git
# Symlink into your agent's skills directory (examples):
ln -s "$PWD/skills/skills/containerize" ~/.claude/skills/containerize
ln -s "$PWD/skills/skills/containerize" ~/.gemini/antigravity-cli/skills/containerize
```

Point your agent at an application repository and ask it to containerize the project using `containerize`, then verify the output:

```bash
./scripts/verify-stack.sh /path/to/app-stack --build
```

Run the repository validation suite from the `skills` repo root:

```bash
python3 -m unittest discover -s tests -v
```
