# hunting-fishing-forecast

A vendor-neutral Agent Skill that generates a concise, mobile-optimized **3-day weather, legal shooting-hours, marine, and wind-adjusted tide forecast** across any frontier model (Gemini, Claude, ChatGPT / Codex, Antigravity, Cursor, etc.).

Out of the box, it is configured for **Norwood, Louisiana** (inland hunting) and **Terrebonne Parish, Louisiana** (coastal waterfowl & inshore-to-offshore fishing). All location-specific settings live in a **single file**—[`references/location-profile.yaml`](./references/location-profile.yaml)—so you can adapt it to your own hunting woods and fishing waters without rewriting the core workflow.

---

## Preview: Output in Gemini

Below is what a complete run looks like in Gemini (split across two screens for readability). You can also inspect or copy the full plain-text Markdown reference output in [`assets/sample-output.md`](./assets/sample-output.md).

### Part 1 — Lunar State, Inland Hunting & Inside Bay Tides
![Gemini preview: Lunar State, Norwood hunting forecast, and Inside Cocodrie tides](./assets/gemini-preview-inland.png)

### Part 2 — Barrier Islands, Offshore Marine & 7-Day Season Changes
![Gemini preview: Timbalier Islands, Offshore marine forecast, Field Note, and 7-day Season Changes](./assets/gemini-preview-coastal.png)

<details>
<summary>Expected formatted text output (view full file at <code>assets/sample-output.md</code>)</summary>

```markdown
🌖 Lunar State: Waning Gibbous, 72% illuminated (age 20.1d; rising late evening, setting mid-morning)

---

### Norwood, LA (Deer Area 4)
* Sunrise / Sunset: 7:01a to 7:02a / 5:11p to 5:12p
* Open Shooting Hours: Deer and Small Game 6:31a to 5:41p (6:32a to 5:42p Wed); Waterfowl and North Zone Dove 6:31a to 5:11p (6:32a to 5:12p Wed)

| Metric | Mon 12/28 | Tue 12/29 | Wed 12/30 |
| :--- | :--- | :--- | :--- |
| Hi / Lo | 58°F / 33°F | 58°F / 33°F | 59°F / 34°F |
| Wind (-30m/+3h) & Sky | N 5 / N 5 mph, sunny 0% | NW 6 / NW 6 mph, cloudy 10% | E 6 / E 6 mph, mostly cloudy 10% |
| -30m Start (6:01a) | 33°F | 33°F | 34°F |
| +3h Start (9:31a) | 45°F | 45°F | 46°F |
| -3h End (D/Dv 2:11p; Dr 2:41p) | 58°F | 57°F | 58°F |
| +30m End (D/Dv / Dr) | 49°F / 47°F | 50°F / 48°F | 51°F / 49°F |

Field Note: Calm winds allow each day's low to bottom out near daybreak (6:00a to 7:00a) before highs peak in the upper 50s between 2:00p and 3:00p, with rising cloud cover Tuesday and Wednesday. Light north and northwest winds Monday and Tuesday favor south-facing stands before shifting east Wednesday.
```

See [`assets/sample-output.md`](./assets/sample-output.md) for the complete end-to-end text output including all three Terrebonne tidal blocks and 7-day Season Changes.

</details>

---

## Quick Start

### Option 1: Install via Agent Skills CLI
```bash
npx skills add morellonet/skills --skill hunting-fishing-forecast
```

### Option 2: Manual Install (Claude Code, Antigravity, Gemini CLI, Codex, Cursor)
Copy or symlink `skills/hunting-fishing-forecast/` into your agent's skills directory (for example, `~/.claude/skills/hunting-fishing-forecast` or `.agents/skills/hunting-fishing-forecast`). Ask your agent for a 3-day hunting and fishing forecast for your configured locations.

### Option 3: Web Chat UIs, Scheduled Tasks, or API System Prompts
Copy the body of [`SKILL.md`](./SKILL.md) (below the closing `---` frontmatter line) plus [`references/location-profile.yaml`](./references/location-profile.yaml) into any frontier model (Gemini, Claude, ChatGPT, etc.) with **live web access** enabled.

### Running the Deterministic Tide Helper Directly
[`scripts/fetch_tides.py`](./scripts/fetch_tides.py) uses **Python 3 standard library only** (zero `pip install` required). Agents with shell access run it automatically to query the live NOAA CO-OPS API, check Day 1 live observed water levels, apply `wind_offset_table` from `location-profile.yaml`, compute exact 24h calendar-day ranges (hourly or cosine-interpolated for subordinate stations), and render uniform-baseline sparklines:

```bash
python3 scripts/fetch_tides.py \
  --start-date 2026-12-28 \
  --wind-inside "NE 10-15 kt" "NW around 5 kt" "E 5-10 kt" \
  --wind-offshore "N 5-10 kt" "N 5-10 kt" "E 10-15 kt" \
  --sunrise "6:55a,6:55a,6:56a" \
  --sunset "5:13p,5:13p,5:14p" \
  --format markdown
```

Pass `--format json` for structured output, or omit `--sunrise`/`--sunset` to auto-estimate local solar times from the primary station's coordinates.

---

## Adapting This Skill for Your Own Hunting & Fishing Areas

All geographic anchors, wildlife zones, marine zones, NOAA station IDs, and wind-offset values are centralized in **[`references/location-profile.yaml`](./references/location-profile.yaml)**. Updating that single file automatically updates **both** agent runs and `scripts/fetch_tides.py`.

### Quick-Reference Swap Map

| What to Change | Current Default (Louisiana) | Where to Edit |
| :--- | :--- | :--- |
| **Timezone & forecast window** | `America/Chicago`, 3 days | `references/location-profile.yaml` → `profile` |
| **Inland hunting location & zones** | Norwood, LA (East Feliciana Parish, LDWF Deer Area 4) | `references/location-profile.yaml` → `inland_locations` |
| **State & federal agencies** | LDWF + NOAA Fisheries Gulf | `references/location-profile.yaml` → `regulations` |
| **NWS Marine Forecast & Zones** | `FZUS54 KLIX` (`GMZ541`, `GMZ551`) | `references/location-profile.yaml` → `coastal` |
| **NOAA CO-OPS Tide Stations** | `8762928` (primary), `8762675`, `8763506` | `references/location-profile.yaml` → `coastal.sub_blocks` |
| **Wind-offset lookup table** | Northern Gulf micro-tidal bay physics | `references/location-profile.yaml` → `coastal.wind_offset_table` |
| **Agent trigger keywords** | Norwood, Dulac, Cocodrie, Timbalier, Terrebonne | `SKILL.md` → YAML frontmatter `description` |

---

### Step-by-Step Customization Guide

#### 1. Set Your Locations, Timezone, and Trigger Keywords
- Open [`references/location-profile.yaml`](./references/location-profile.yaml) and set `profile.timezone` to your IANA timezone (e.g., `America/New_York`, `America/Denver`, `America/Los_Angeles`).
- Replace `inland_locations` with your hunting town/property, county, and game management zones.
- Update the `description` in [`SKILL.md`](./SKILL.md) YAML frontmatter with your own town/bay/lake names so your agent activates the skill automatically when you ask for a forecast.

#### 2. Swap Your State Wildlife Agency & Legal Shooting Hours
- Update `regulations.state_agency` (e.g., **TPWD** in Texas, **FWC** in Florida, **MDWFP** in Mississippi, **SCDNR** in South Carolina) and `regulations.federal_agency` if you fish federal waters.
- Check `shooting_hours` offsets under `inland_locations` (`start_offset_min`, `end_offset_min`) and `coastal.hunting_species` so only the game species you hunt in each area appear.

#### 3. Find Your Local NWS Marine Zones & NOAA Tide Stations *(Coastal / Tidal Fishing)*
- **NWS Coastal Waters Forecast**: Visit [marine.weather.gov](https://marine.weather.gov/) and click your bay and offshore waters to find your NWS forecast office ID (e.g., `KLIX`, `KHGX`, `KTBW`, `KCHS`) and marine zone codes (`GMZ...` Gulf, `AMZ...` Southeast/Atlantic, `ANZ...` Northeast, `PZZ...` Pacific). Update `coastal.nws_marine_product` and each `sub_blocks[].marine_zone`.
- **NOAA CO-OPS Tide Stations**: Visit [tidesandcurrents.noaa.gov](https://tidesandcurrents.noaa.gov/) and pick 1 to 3 stations along your inside → pass/islands → offshore gradient:
  - Choose at least one **harmonic reference station** with live `water_level` sensors (`live_calibration: true`) for Day 1 real-time anomaly calibration.
  - Subordinate stations work seamlessly—`scripts/fetch_tides.py` fetches official NOAA `hilo` predictions and uses exact cosine interpolation for hourly anchors and 24h ranges.
- **Recalibrate `wind_offset_table` for Your Coastline**: The default table models shallow, south-facing Louisiana bays where **northerly winds push water out (`-`)** and **southerly/easterly winds pile water in (`+`)**. Before using it elsewhere, tune the directions and magnitudes for your geography:
  - **East / Atlantic Coast**: Onshore (`E`/`NE`/`SE`) winds generally push water *in* (`+`); offshore (`W`/`NW`) winds push water *out* (`-`).
  - **West / Pacific Coast**: Onshore (`W`/`SW`) winds push water *in* (`+`); offshore (`E`/`NE`) winds push water *out* (`-`).
  - **High-amplitude tidal bays (6–10+ ft tides)** or deep inlets: Wind offsets are smaller relative to astronomical tides—scale down the inside-bay offsets or rely primarily on live NOAA water-level anomalies.

#### 4. Adapting for Inland / Freshwater-Only Areas *(No Tides)*
If you hunt inland and fish freshwater lakes or rivers:
1. Set `coastal.enabled: false` in [`references/location-profile.yaml`](./references/location-profile.yaml).
2. Remove the coastal block from the Output Template in [`SKILL.md`](./SKILL.md) (or replace it with a **USGS Water Data gauge** from [waterdata.usgs.gov](https://waterdata.usgs.gov/) for river stage/cfs or reservoir elevation, paired with your local NWS lake wind forecast).

---

### Fast Track: Let Any AI Agent Adapt It for You

Open this skill directory in any AI agent with web access and paste:

```text
Adapt skills/hunting-fishing-forecast/references/location-profile.yaml and the SKILL.md frontmatter/template for my hunting and fishing areas, keeping all weather-consistency rules, mobile formatting, and verification gates intact:

- Timezone: <e.g., America/New_York>
- Hunting area(s) & target game: <e.g., Georgetown County, SC — Game Zone 4 deer, waterfowl>
- Fishing area(s): <e.g., Winyah Bay inshore and nearshore 0-20 nm> (or "Freshwater only: Lake Murray")
- Look up the exact NWS marine forecast product & zone codes, NOAA CO-OPS tide station IDs (with lat/lon and one harmonic station supporting live water_level data), and current state wildlife agency shooting-hour rules.
- Recalibrate wind_offset_table for my coastline orientation and test scripts/fetch_tides.py against live NOAA data.
```

---

## Files

- [`SKILL.md`](./SKILL.md) — Model-agnostic Agent Skill specification with YAML frontmatter, verification rules, and output template.
- [`references/location-profile.yaml`](./references/location-profile.yaml) — Single-file location, agency, marine zone, NOAA station, and wind-offset configuration.
- [`scripts/fetch_tides.py`](./scripts/fetch_tides.py) — Zero-dependency Python 3 helper for NOAA CO-OPS queries, live Day 1 calibration, cosine interpolation, 24h ranges, daylight summaries, and shared-scale sparklines.
- [`assets/sample-output.md`](./assets/sample-output.md) — Consistently formatted complete plain-text forecast output example.
- [`assets/gemini-preview-inland.png`](./assets/gemini-preview-inland.png) & [`assets/gemini-preview-coastal.png`](./assets/gemini-preview-coastal.png) — Rendered Gemini preview screenshots.
- [`README.md`](./README.md) — This overview and customization guide.
