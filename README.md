# skills

Reusable, vendor-neutral Agent Skills formatted to the open [Agent Skills specification](https://agentskills.io/specification) (`SKILL.md` with YAML frontmatter). Designed to work cleanly across any frontier model and Agent Skills–compatible harness (Gemini, Claude, ChatGPT / OpenAI Codex, Antigravity, Cursor, and Windsurf).

## Repository Layout

```text
skills/
├── .github/workflows/ci.yml       Automated spec, hygiene, and unit test validation
├── skills/
│   └── <skill-name>/
│       ├── SKILL.md               Required agent instructions + YAML frontmatter
│       ├── README.md              Human-facing overview, screenshots, and customization guide
│       ├── references/            Optional configuration profiles & domain references
│       ├── scripts/               Optional zero-dependency helpers for deterministic math/I/O
│       └── assets/                Optional sample outputs, previews, and static templates
├── tests/                         Automated skill spec, leak-guard, and helper unit tests
├── LICENSE
└── README.md
```

## Available Skills

| Skill | Category | Purpose |
| :--- | :--- | :--- |
| [containerize](./skills/containerize/) | DevOps / Security | Package an existing application repository into a minimal, hardened, vulnerability-scanner-clean Docker Compose stack with `image-builder`, optional `restore-test`, and `verify-stack.sh` (compatible with `automaint` and `vulnscan`). |
| [hunting-fishing-forecast](./skills/hunting-fishing-forecast/) | Outdoors / Weather | Daily 3-day field meteorology, season-gated shooting hours, NWS marine forecast, and wind-adjusted NOAA tide report (single-file location profile; defaults to Norwood, LA and Terrebonne Parish, LA). |

## Installation & Usage

### Using the Agent Skills CLI (`npx skills`)
```bash
npx skills add morellonet/skills --skill containerize
npx skills add morellonet/skills --skill hunting-fishing-forecast
```

### Compatible CLI & IDE Agents
*(Claude Code, Antigravity, Gemini CLI, OpenAI Codex, Cursor, Windsurf, GitHub Copilot)*

Copy or symlink any directory inside `skills/` into your agent's local skills path (for example `~/.claude/skills/`, `.claude/skills/`, or `.agents/skills/`). The agent reads only the YAML `name` and `description` at startup and loads the full `SKILL.md` when triggered.

### Web UIs & API System Prompts
Copy the Markdown body of `skills/<skill-name>/SKILL.md` (below the closing `---` frontmatter line) alongside any referenced file in `references/` into any frontier model with live web access.

## Adding a New Skill

1. Create a lowercase, hyphenated directory under `skills/<skill-name>/`.
2. Add `SKILL.md` with YAML frontmatter containing `name` (matching the directory name, 1–64 chars), `description` (1–1024 chars explaining what it does and when to trigger it), `license`, and optional `compatibility` / `metadata`.
3. Keep `SKILL.md` model-agnostic and under 500 lines: place location-specific data or domain tables in `references/`, deterministic calculations in stdlib-only `scripts/`, and sample outputs/previews in `assets/`.
4. Add a clear `README.md` inside the skill directory and append a row to the Available Skills table above.
5. Run the validation suite before pushing:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
