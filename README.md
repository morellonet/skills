# skills

Reusable, vendor-neutral Agent Skills formatted to the open [Agent Skills specification](https://agentskills.io/specification) (`SKILL.md` with YAML frontmatter). Each skill packages a standalone procedure with deterministic rules, data-source hierarchies, reference profiles, optional helper scripts, and verification gates.

## Repository Layout

```text
skills/
├── .github/workflows/ci.yml       Automated spec & unit test validation
├── skills/
│   └── <skill-name>/
│       ├── SKILL.md               Required agent instructions + YAML frontmatter
│       ├── README.md              Human-facing overview, usage, and customization guide
│       ├── references/            Optional configuration profiles & domain references
│       └── scripts/               Optional zero-dependency helpers for deterministic math/I/O
├── tests/                         Automated skill & helper unit tests
├── LICENSE
└── README.md
```

## Available Skills

| Skill | Purpose |
| :--- | :--- |
| [hunting-fishing-forecast](./skills/hunting-fishing-forecast/) | Daily 3-day field meteorology, season-gated shooting hours, NWS marine forecast, and wind-adjusted NOAA tide report (configurable via a single location profile; defaults to Norwood, LA and Terrebonne Parish, LA). |

## Installation & Usage

### Using the Agent Skills CLI (`npx skills`)
```bash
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
3. Move location-specific data or bulky reference tables into `references/`, and offload deterministic math or API queries to stdlib-only scripts in `scripts/`.
4. Add a clear `README.md` inside the skill directory and append a row to the Available Skills table above.
5. Run the validation suite before pushing:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
