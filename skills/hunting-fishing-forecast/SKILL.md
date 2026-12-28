---
name: hunting-fishing-forecast
description: Generates a concise, mobile-optimized 3-day weather, marine, legal shooting-hour, and wind-adjusted NOAA tide forecast configured via references/location-profile.yaml (default: Norwood, LA Deer Area 4 and Terrebonne Parish, LA Inside/Cocodrie, Islands/Timbalier, and Offshore). Use when asked for a hunting, fishing, marine, tide, or field forecast for Norwood, Dulac, Cocodrie, Timbalier, or Terrebonne (or any locations configured in location-profile.yaml).
license: MIT
compatibility: Requires live web access for weather, NWS marine forecasts, NOAA CO-OPS tides, and wildlife regulations; optional Python 3.9+ for deterministic tide calculations via scripts/fetch_tides.py.
metadata:
  author: morellonet
  version: "1.1.0"
---

# Hunting & Fishing Field Forecast

Generate a concise, scannable, mobile-optimized 3-day field meteorology, legal shooting-hour, marine, and wind-adjusted tide report driven by [references/location-profile.yaml](./references/location-profile.yaml).

## Execution Posture

- Retrieve and verify every meteorological, marine, astronomical, tidal, and regulatory value from live sources (and [scripts/fetch_tides.py](./scripts/fetch_tides.py) whenever shell/Python execution is available). Never rely on training memory, cached snippets, or unverified estimates.
- Reliability and internal mathematical consistency take strict priority over response speed.
- Cover **only** the locations, sub-blocks, and hunting species configured in [references/location-profile.yaml](./references/location-profile.yaml); never substitute or add nearby cities or unconfigured species.
- Output **only** the final report—no sources section, URLs, inline citations, rounding disclaimers, methodology notes, `~` symbols, or meta-commentary. Apply all rounding and audit checks silently.
- See [assets/sample-output.md](./assets/sample-output.md) for a complete reference example of the exact expected formatting.

---

## Step 1: Date, Timezone, and Location Anchors

1. Read [references/location-profile.yaml](./references/location-profile.yaml) to load the active timezone, forecast window, inland locations, coastal sub-blocks, marine zones, NOAA stations, wildlife agencies, and wind-offset table.
2. Resolve today's local date in `profile.timezone` (verifying standard vs. Daylight Saving Time across all three days) and set:
   - **Day 1** = Today
   - **Day 2** = Day 1 + 1 calendar day
   - **Day 3** = Day 1 + 2 calendar days
3. Keep location and station anchors fixed across runs:
   - Default inland: **Norwood, LA** (`East Feliciana Parish` — LDWF Deer Area 4, East Zone Waterfowl, North Zone Dove).
   - Default coastal air weather (`Inside (Cocodrie)`): **Dulac, LA** (fall back to **Cocodrie, LA** only if Dulac cannot be queried).
   - Default NOAA CO-OPS tide stations (`datum=mllw`, `units=english`, `time_zone=lst_ldt`):
     - `Inside (Cocodrie)`: `8762928` (Cocodrie, LA; primary harmonic station, Day 1 live calibration).
     - `Islands (Timbalier)`: `8762675` (Timbalier Island, Timbalier Bay, LA; subordinate station).
     - `Offshore`: `8763506` (Raccoon Point, Isles Dernieres, LA; outer-coast lead station).

---

## Step 2: Live Data Retrieval

1. **Terrestrial weather (each inland location and coastal land anchor)**:
   - Use **Google Weather** (when available) or official **NWS point hourly and daily forecasts** (`api.weather.gov` / `forecast.weather.gov`). Avoid third-party weather aggregator snippets.
   - **Single-provider consistency**: Within any single location table, the daily High, daily Low, and every hourly checkpoint MUST come from the exact same provider and forecast issuance. Never mix daily extremes from one provider with hourly readings from another.
2. **Marine weather (when `coastal.enabled` is true)**:
   - Retrieve the latest NWS Coastal Waters Forecast specified by `coastal.nws_marine_product` (default: `FZUS54 KLIX`, NWS New Orleans/Baton Rouge) for every configured `marine_zone` (default: `GMZ541` for bay wind/seas and `GMZ551` for offshore wind, seas, swell period components, and active advisories with exact expiration times).
   - Keep marine winds in knots (`kt`), wave heights in feet (`ft`), and land winds in `mph`. Never mix `mph` and `kt` in the same row or lookup.
3. **Astronomical and lunar data**:
   - Retrieve exact local sunrise and sunset for **each individual day** (Day 1, Day 2, Day 3) for each location; never reuse Day 1 times across Days 2 and 3.
   - Retrieve Day 1 lunar phase name, illumination percentage (nearest whole percent), lunar age (nearest `0.1` day), and local moonrise/moonset trend. Match the Unicode symbol from: `🌑` (New), `🌒` (Waxing Crescent), `🌓` (First Quarter), `🌔` (Waxing Gibbous), `🌕` (Full), `🌖` (Waning Gibbous), `🌗` (Last Quarter), `🌘` (Waning Crescent).
4. **Tidal data (NOAA CO-OPS, when `coastal.enabled` is true)**:
   - **Preferred (deterministic Python helper)**: Once NWS marine winds and coastal sunrise/sunset times are retrieved, run [scripts/fetch_tides.py](./scripts/fetch_tides.py) (stdlib-only Python 3.9+, zero dependencies). It queries NOAA CO-OPS directly, checks Day 1 live `water_level` calibration on harmonic stations, applies `wind_offset_table` from `location-profile.yaml`, computes exact 24h calendar-day ranges (hourly or cosine-interpolated), builds daylight time-on-water summaries, and renders the 36-sample global-scale sparklines:
     ```bash
     python3 scripts/fetch_tides.py \
       --start-date YYYY-MM-DD \
       --wind-inside "DAY1_BAY_WIND" "DAY2_BAY_WIND" "DAY3_BAY_WIND" \
       --wind-offshore "DAY1_OFFSHORE_WIND" "DAY2_OFFSHORE_WIND" "DAY3_OFFSHORE_WIND" \
       --sunrise "6:55a,6:55a,6:56a" \
       --sunset "5:13p,5:13p,5:14p" \
       --format markdown
     ```
   - **Fallback (environments without shell/Python)**: Query NOAA CO-OPS `product=predictions&datum=mllw&units=english&time_zone=lst_ldt` covering Day 1 `00:00` through Day 3 `23:59` plus bounding turning points immediately before Day 1 `00:00` and after Day 3 `23:59` (`interval=hilo`, plus `interval=h` where supported). On stations with `live_calibration: true`, check `product=water_level&date=latest` for Day 1 observed-minus-predicted anomaly (rounded to `0.1 ft`) to calibrate Day 1's earliest turning point, blending to the wind-offset table for later events. Never fabricate tide times or heights.
5. **Hunting and fishing regulations**:
   - Verify active season and split dates against official `regulations.state_agency` (default: LDWF) for the current license year and `regulations.federal_agency` (default: NOAA Fisheries) for federal openings/closings within the 7-day window.
   - Verify exact active sub-season splits (e.g., archery, primitive firearms, firearms with dogs, still-hunt firearms).

---

## Step 3: Temperature Curve Verification and Checkpoints

Apply to **every day** (Day 1–3) and **every weather regime** (clear, cloudy, calm, or frontal):

1. **Calendar-day anchoring**: Daily High and Daily Low strictly represent the max and min hourly temperatures across `00:00`–`23:59` local time on that calendar date. Never substitute "tonight's overnight low" (Day N+1 morning) as Day N's Daily Low.
2. **Extreme timing audit**: Scan all 24 hourly temperatures per day and verify exact hours of the Daily Low and Daily High. On calm, clear mornings without frontal advection, confirm the dawn checkpoint tracks near the morning Daily Low. If a front, outflow, or advection shifts the Daily Low to late night or the Daily High to early morning/midnight, state that exact hour in Sentence 1 of the Field Note.
3. **Checkpoint interpolation**: Compute the four timestamps from each day's shooting hours (or from Sunrise/Sunset if all configured hunting seasons at that location are closed):
   - `-30m Start` = Shooting Start - 30 min (`Sunrise - 60m`)
   - `+3h Start` = Shooting Start + 180 min (`Sunrise + 150m`)
   - `-3h End` = Shooting End - 180 min (`Sunset - 180m` for sunset-closing seasons; `Sunset - 150m` for `+30m` sunset seasons)
   - `+30m End` = Shooting End + 30 min (`Sunset + 30m` or `Sunset + 60m`)
   Linearly interpolate sub-hour timestamps between adjacent hourly values from the SAME provider, round to whole `°F`, and confirm `Daily Low <= Checkpoint Temp <= Daily High`.
4. **Morning wind check**: Extract prevailing land wind direction and speed (whole `mph`) at `-30m Start` and `+3h Start` for `Wind (-30m/+3h) & Sky` (e.g., `N 5 / N 8 mph, sunny 0%`), alongside peak precipitation probability and dominant daylight sky condition.

---

## Step 4: Season-Gated Shooting Hours and Row Merging

1. Apply the legal shooting-hour offsets configured in `location-profile.yaml` (verified against current agency rules; adjust and label if a conservation order or special split is active).
2. **Season-gating**: Display shooting hours and hunting labels ONLY for species configured for that location that are open on at least one day of the 3-day window. When a configured season is closed, omit its hours and print one brief line with its next open date (e.g., `Waterfowl: opens Sep 12`). If all seasons are closed, keep Sunrise/Sunset and anchor checkpoints to `Sunrise - 60m`, `Sunrise + 150m`, `Sunset - 180m`, and `Sunset + 30m`.
3. **Merged end-time rows (inland)**:
   - Merge `-3h End` into one row listing active times in the label (e.g., `-3h End (D/Dv 2:11p; Dr 2:41p)`). Print one temperature when identical (`58°F`), or slash-separated (`58°F / 57°F`) if they differ.
   - Merge `+30m End` into one row (`+30m End (D/Dv / Dr)`) with slash-separated temperatures (`51°F / 49°F`) when both end-time rules are active, or drop slashes when only one applies.

---

## Step 5: Wind-Adjusted Tides, 24h Range, and Sparklines

*(Automated by `scripts/fetch_tides.py`; follow these exact rules when computing without shell access.)*

1. **Wind-offset mapping**: Use sustained NWS marine winds (`GMZ541` for Inside/Islands, `GMZ551` for Offshore) for the 3–6 hours preceding each tide event. Map 16-point compass directions (`N/NNE/NNW/NE/NW` → `N_GROUP`; `S/SSE/SSW/SE/SW` → `S_GROUP`; `E/ENE/ESE` → `E_GROUP`; `W/WNW/WSW` → `W_GROUP`), convert speed bands via `floor((min + max) / 2)`, and look up the offset in `coastal.wind_offset_table` (`references/location-profile.yaml`). Flag sustained winds at or above `coastal.extreme_wind_kt` (`25+ kt`) in the coastal Field Note.
2. **Real heights & calendar-day boundaries**: Compute `Real = round(Pred + Offset, 1)` ft MLLW (signed non-zero offsets like `-0.3`, `+0.1`; neutral `0.0`). List ONLY High/Low events occurring between `00:00` and `23:59` local time on that exact date (`None` if absent; `" / "` chronologically if two occur).
3. **24h Range & daylight summary**: Define `Range (24h)` as `round(Max(00:00..23:59 real) - Min(00:00..23:59 real), 1)` using hourly data or cosine interpolation between bounding turning points: `h(t) = ((h1 + h2)/2) + ((h1 - h2)/2) * cos(pi * (t - t1)/(t2 - t1))` + offset. Above each station's sparkline and table, print one plain-English line per day describing water movement strictly within `-30m` sunrise to sunset, ending with `24h range X.X ft.` matching the table cell identically.
4. **Uniform-baseline 3-day sparklines**: Sample each station's real water level at `00:00`, `06:00`, `12:00`, and `18:00` across all 3 days (36 samples total across 3 stations). Compute **one shared global `[H_min, H_max]`** across all samples combined, map each sample to `["▁","▂","▃","▄","▅","▆","▇","█"]` (`"▄"` if flat, else `clamp(round(7*(h - H_min)/(H_max - H_min)), 0, 7)`), and insert arrows between consecutive unrounded samples (`↑` if `> +0.05 ft`, `↓` if `< -0.05 ft`, `→` otherwise).

---

## Step 6: Formatting, Field Notes, and Season Changes

1. **Compact mobile formatting**:
   - Date headers: `Mon 12/28` (`<3-letter day> <M>/<D>`).
   - Timestamps: 12-hour lowercase `a`/`p` without spaces or leading zeros (`6:01a`, `12:37p`).
   - Silent rounding: whole `°F`, `0.1 ft` tides/offsets, whole `mph`, whole `kt` or NWS 5-kt band, whole `ft` waves, whole `s` periods, nearest minute. Use `→` between predicted and real tides (`-0.3→-0.6`).
2. **Field Notes** (1–2 sentences max per section; one under inland, one at the bottom of coastal):
   - Sentence 1: Thermal/frontal timing (explicit hour of any non-dawn Low, non-midday High, wind shift, or rain window).
   - Sentence 2: Practical field impact (stand/blind wind positioning, advisories/expirations, extreme wind blowout flags, or cleanest offshore window).
3. **Season Changes (Next 7 Days: Day 1 through Day 1 + 7 days inclusive)**:
   - List ONLY configured hunting or saltwater/federal fishing seasons or splits that **open or close** within that 7-day window. Never list uninterrupted ongoing seasons. If none, print exactly: `No openings or closings in the next 7 days.`

---

## Step 7: Silent Pre-Output Verification Gate

Before emitting the report, verify silently and fix any discrepancy:

1. Output contains only configured locations, sub-blocks, and species from `location-profile.yaml`—zero citations, URLs, disclaimers, `~` characters, or meta-commentary.
2. Every land table uses one weather provider throughout, with `Daily Low <= every checkpoint temp <= Daily High` and 24h Low/High hours audited.
3. Sunrise/sunset vary day by day; shooting hours match current regulations and omit closed seasons.
4. Tide events strictly belong to `00:00`–`23:59` local time (`None` when missing; zero midnight rollovers).
5. Every tide cell satisfies `Real = Predicted + Offset` to `0.1 ft`.
6. Each station's `24h range` matches identically between the plain-English summary and `Range (24h)` table column.
7. All coastal sparklines share ONE global `[H_min, H_max]` scale across all 36 samples.
8. Field Notes are max 2 sentences; headers use `Mon 12/28`, times use `6:01a`/`12:37p`; Season Changes lists only openings/closings within Day 1 through Day 1 + 7 days.

---

## Output Template

Follow this exact structure using names and station IDs from `references/location-profile.yaml`:

```markdown
<MoonEmoji> Lunar State: <Phase Name>, <Illum>% illuminated (age <Age>d; <moonrise/moonset trend>)

---

### <Inland Display Name>
* Sunrise / Sunset: <SR Day1> to <SR Day3> / <SS Day1> to <SS Day3>
* Open Shooting Hours: <open seasons with Day 1-3 range, or "Season opens <Month Day>">

| Metric | <Day1 e.g. Mon 12/28> | <Day2> | <Day3> |
| :--- | :--- | :--- | :--- |
| Hi / Lo | <Hi>°F / <Lo>°F | <Hi>°F / <Lo>°F | <Hi>°F / <Lo>°F |
| Wind (-30m/+3h) & Sky | <Dir Spd> / <Dir Spd> mph, <sky> <pop>% | <...> | <...> |
| -30m Start (<time>) | <T>°F | <T>°F | <T>°F |
| +3h Start (<time>) | <T>°F | <T>°F | <T>°F |
| -3h End (<merged open labels & times>) | <T>°F | <T>°F | <T>°F |
| +30m End (<merged open labels>) | <T1>°F / <T2>°F | <T1>°F / <T2>°F | <T1>°F / <T2>°F |

Field Note: <Sentence 1: thermal/frontal timing. Sentence 2: practical stand/field impact.>

---

### <Coastal Display Name>

#### Inside (Cocodrie)
* Sunrise / Sunset: <SR Day1> to <SR Day3> / <SS Day1> to <SS Day3>
* Waterfowl (East Zone): <open hours or "Season opens <Month Day>">

| Metric | <Day1> | <Day2> | <Day3> |
| :--- | :--- | :--- | :--- |
| Hi / Lo | <Hi>°F / <Lo>°F | <Hi>°F / <Lo>°F | <Hi>°F / <Lo>°F |
| Wind (-30m/+3h) & Sky | <Dir Spd> / <Dir Spd> mph, <sky> <pop>% | <...> | <...> |
| Bay Wind (GMZ541) | <Dir Spd> kt | <...> | <...> |
| -30m Start (<time>) | <T>°F | <T>°F | <T>°F |
| +3h Start (<time>) | <T>°F | <T>°F | <T>°F |
| -3h End (<time>) | <T>°F | <T>°F | <T>°F |
| +30m End (<time>) | <T>°F | <T>°F | <T>°F |

Tides: NOAA 8762928 (Cocodrie, LA)
* <Day1>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day2>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day3>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* 3-Day Flow (12a/6a/12p/6p): `<M/D> <7 chars> -> <M/D> <7 chars> -> <M/D> <7 chars>`

| Day | Offset (ft) | Low (Pred→Real) | High (Pred→Real) | Range (24h) |
| :--- | :--- | :--- | :--- | :--- |
| <Day1> | <±X.X> (<wind>) | <time> <P>→<R> or None | <time> <P>→<R> or None | <X.X> ft |
| <Day2> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |
| <Day3> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |

#### Islands (Timbalier)

| Metric | <Day1> | <Day2> | <Day3> |
| :--- | :--- | :--- | :--- |
| Marine Wind (GMZ541) | <Dir Spd> kt | <...> | <...> |
| Bay Seas | <ft, period/chop> | <...> | <...> |

Tides: NOAA 8762675 (Timbalier Island, Timbalier Bay, LA)
* <Day1>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day2>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day3>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* 3-Day Flow (12a/6a/12p/6p): `<M/D> <7 chars> -> <M/D> <7 chars> -> <M/D> <7 chars>`

| Day | Offset (ft) | Low (Pred→Real) | High (Pred→Real) | Range (24h) |
| :--- | :--- | :--- | :--- | :--- |
| <Day1> | <±X.X> (<wind>) | <time> <P>→<R> or None | <time> <P>→<R> or None | <X.X> ft |
| <Day2> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |
| <Day3> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |

#### Offshore

| Metric | <Day1> | <Day2> | <Day3> |
| :--- | :--- | :--- | :--- |
| Marine Wind (GMZ551) | <Dir Spd> kt | <...> | <...> |
| Seas / Period | <ft, component ft @ s> | <...> | <...> |
| Advisories | <Advisory & expiry or None> | <...> | <...> |

Tides: NOAA 8763506 (Raccoon Point, Isles Dernieres, LA)
* <Day1>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day2>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* <Day3>: <plain-English flow from -30m SR to SS>. 24h range <X.X> ft.
* 3-Day Flow (12a/6a/12p/6p): `<M/D> <7 chars> -> <M/D> <7 chars> -> <M/D> <7 chars>`

| Day | Offset (ft) | Low (Pred→Real) | High (Pred→Real) | Range (24h) |
| :--- | :--- | :--- | :--- | :--- |
| <Day1> | <±X.X> (<wind>) | <time> <P>→<R> or None | <time> <P>→<R> or None | <X.X> ft |
| <Day2> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |
| <Day3> | <±X.X> (<wind>) | <...> | <...> | <X.X> ft |

Field Note: <Sentence 1: thermal/frontal timing or wind shifts. Sentence 2: practical water, advisory, blowout, or offshore window impact.>

---

### Season Changes (Next 7 Days: <M/D> to <M/D>)
* <Only seasons/splits opening or closing within Day 1 to Day 1 + 7 days; or print "No openings or closings in the next 7 days." if none.>
```
