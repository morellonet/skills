#!/usr/bin/env python3
"""Deterministic NOAA CO-OPS tide, wind-offset, range, and sparkline engine.

Reads station anchors, timezone, and the wind-offset lookup table from
`references/location-profile.yaml` (stdlib-only Python 3.9+, zero pip installs).

Examples:
    python3 scripts/fetch_tides.py \\
      --start-date 2026-12-28 \\
      --wind-inside "NE 10-15 kt" "NW around 5 kt" "E 5-10 kt" \\
      --wind-offshore "N 5-10 kt" "N 5-10 kt" "E 10-15 kt" \\
      --sunrise "6:55a,6:55a,6:56a" \\
      --sunset "5:13p,5:13p,5:14p" \\
      --format markdown
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

NOAA_API_URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
SPARK_BLOCKS = ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█"]
ARROW_THRESHOLD_FT = 0.05

COMPASS_BUCKETS = {
    "N": "N_GROUP",
    "NNE": "N_GROUP",
    "NNW": "N_GROUP",
    "NE": "N_GROUP",
    "NW": "N_GROUP",
    "S": "S_GROUP",
    "SSE": "S_GROUP",
    "SSW": "S_GROUP",
    "SE": "S_GROUP",
    "SW": "S_GROUP",
    "E": "E_GROUP",
    "ENE": "E_GROUP",
    "ESE": "E_GROUP",
    "W": "W_GROUP",
    "WNW": "W_GROUP",
    "WSW": "W_GROUP",
}

DEFAULT_PROFILE_PATH = (
    Path(__file__).resolve().parent.parent / "references" / "location-profile.yaml"
)


# ---------------------------------------------------------------------------
# Lightweight stdlib YAML loader (falls back cleanly when PyYAML is absent)
# ---------------------------------------------------------------------------


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if not s:
        return ""
    if (s.startswith('"') and s.endswith('"')) or (
        s.startswith("'") and s.endswith("'")
    ):
        return s[1:-1]
    if s.startswith("{") and s.endswith("}"):
        inner = s[1:-1].strip()
        out: dict[str, Any] = {}
        if inner:
            for part in inner.split(","):
                k, v = part.split(":", 1)
                out[k.strip()] = _parse_scalar(v)
        return out
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(p) for p in inner.split(",")]
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _strip_inline_comment(line: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _parse_yaml_stdlib(text: str) -> Any:
    """Parse standard block YAML + inline flow maps/lists without PyYAML."""
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        cleaned = _strip_inline_comment(raw)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        lines.append((indent, cleaned.strip()))

    def parse_block(index: int, min_indent: int) -> tuple[Any, int]:
        if index >= len(lines):
            return {}, index
        first_indent, first_text = lines[index]
        is_list = first_text.startswith("- ") or first_text == "-"
        if is_list:
            items: list[Any] = []
            while index < len(lines):
                indent, content = lines[index]
                if indent < min_indent or indent != first_indent:
                    break
                if not (content.startswith("- ") or content == "-"):
                    break
                rest = content[2:].strip() if content.startswith("- ") else ""
                index += 1
                if not rest:
                    val, index = parse_block(index, indent + 1)
                    items.append(val)
                elif ":" in rest and not rest.startswith(("{", "[", '"', "'")):
                    k, v = rest.split(":", 1)
                    k = k.strip()
                    v = v.strip()
                    entry: dict[str, Any] = {}
                    if v:
                        entry[k] = _parse_scalar(v)
                    else:
                        entry[k], index = parse_block(index, indent + 2)
                    # Attach subsequent sibling keys indented under this list item
                    if index < len(lines) and lines[index][0] > indent:
                        extra, index = parse_block(index, lines[index][0])
                        if isinstance(extra, dict):
                            entry.update(extra)
                    items.append(entry)
                else:
                    items.append(_parse_scalar(rest))
            return items, index

        mapping: dict[str, Any] = {}
        while index < len(lines):
            indent, content = lines[index]
            if indent < min_indent or indent != first_indent:
                break
            if content.startswith("- "):
                break
            if ":" not in content:
                index += 1
                continue
            k, v = content.split(":", 1)
            k = k.strip()
            v = v.strip()
            index += 1
            if v:
                mapping[k] = _parse_scalar(v)
            else:
                if index < len(lines) and lines[index][0] > indent:
                    mapping[k], index = parse_block(index, lines[index][0])
                else:
                    mapping[k] = None
        return mapping, index

    parsed, _ = parse_block(0, 0)
    return parsed


def load_profile(path: Path = DEFAULT_PROFILE_PATH) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        return yaml.safe_load(raw)
    except ImportError:
        return _parse_yaml_stdlib(raw)


# ---------------------------------------------------------------------------
# Wind parsing and deterministic wind-offset lookup
# ---------------------------------------------------------------------------


def parse_wind_spec(spec: str) -> dict[str, Any]:
    """Parse an NWS wind string into compass direction, bucket, and int knots.

    Follows the deterministic midpoint rule: floor((min + max) / 2).
    """
    text = (spec or "").strip()
    if not text:
        return {"dir": "VRB", "group": None, "speed_kt": 0, "label": "calm"}

    low = text.lower()
    if "calm" in low or ("light" in low and not re.search(r"\d", low)):
        return {"dir": "VRB", "group": None, "speed_kt": 3, "label": "light"}

    # Focus on the primary/first clause if wind shifts later in the text
    primary = re.split(r",|\bthen\b|\bbecoming\b|/", text, maxsplit=1, flags=re.I)[0]

    # Compass direction token
    dir_match = re.search(
        r"\b(NNE|NNW|SSE|SSW|ENE|ESE|WNW|WSW|NE|NW|SE|SW|N|S|E|W)\b",
        primary.upper(),
    )
    direction = dir_match.group(1) if dir_match else "VRB"
    group = COMPASS_BUCKETS.get(direction)

    # Speed band or single number
    range_match = re.search(r"(\d+)\s*(?:-|to)\s*(\d+)", primary, flags=re.I)
    if range_match:
        lo_spd = int(range_match.group(1))
        hi_spd = int(range_match.group(2))
        speed_kt = (lo_spd + hi_spd) // 2
    else:
        single_match = re.search(r"(\d+)", primary)
        speed_kt = int(single_match.group(1)) if single_match else 0

    label = f"{direction} {speed_kt} kt" if direction != "VRB" else f"{speed_kt} kt"
    return {
        "dir": direction,
        "group": group,
        "speed_kt": speed_kt,
        "label": label,
    }


def lookup_wind_offset(
    wind_spec: str,
    wind_tier: str,
    offset_table: list[dict[str, Any]],
    extreme_wind_kt: int = 25,
) -> dict[str, Any]:
    """Return deterministic wind offset in feet for a given NWS wind & tier."""
    parsed = parse_wind_spec(wind_spec)
    speed = parsed["speed_kt"]
    group = parsed["group"]

    offset_ft = 0.0
    if group is not None:
        for band in offset_table:
            if int(band["min_kt"]) <= speed <= int(band["max_kt"]):
                tier_map = band.get(group, {})
                offset_ft = float(tier_map.get(wind_tier, 0.0))
                break

    return {
        "offset_ft": round(offset_ft, 1),
        "speed_kt": speed,
        "dir": parsed["dir"],
        "group": group,
        "wind_label": parsed["label"],
        "extreme_wind": speed >= extreme_wind_kt,
    }


# ---------------------------------------------------------------------------
# Formatting & solar helpers
# ---------------------------------------------------------------------------


def fmt_time_compact(t: dt.datetime) -> str:
    """Format time as compact 12-hour lowercase without leading zeros (e.g. 6:01a)."""
    hour12 = t.hour % 12 or 12
    suffix = "a" if t.hour < 12 else "p"
    return f"{hour12}:{t.minute:02d}{suffix}"


def fmt_day_header(d: dt.date) -> str:
    """Format date as 'Mon 12/28' (no leading zeros on month/day)."""
    return f"{d.strftime('%a')} {d.month}/{d.day}"


def fmt_md(d: dt.date) -> str:
    return f"{d.month}/{d.day}"


def fmt_signed_ft(val: float) -> str:
    r = round(val, 1)
    if abs(r) < 0.05:
        return "0.0"
    return f"{r:+.1f}"


def fmt_ft(val: float) -> str:
    r = round(val, 1)
    if abs(r) < 0.05:
        r = 0.0
    return f"{r:.1f}"


def parse_compact_time(date_obj: dt.date, text: str) -> dt.datetime:
    """Parse '6:55a', '5:13p', '06:55', '6:55 AM' onto date_obj."""
    s = text.strip().lower()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*(a|am|p|pm)?", s)
    if not m:
        raise ValueError(f"Unrecognized time format: {text!r}")
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = m.group(3)
    if ampm:
        if ampm.startswith("p") and hour != 12:
            hour += 12
        elif ampm.startswith("a") and hour == 12:
            hour = 0
    return dt.datetime(date_obj.year, date_obj.month, date_obj.day, hour, minute)


def estimate_sunrise_sunset(
    date_obj: dt.date, lat: float, lon: float, tz_name: str
) -> tuple[dt.datetime, dt.datetime]:
    """NOAA simplified solar sunrise/sunset in local naive datetime (accuracy ~1-2 min)."""
    tz = ZoneInfo(tz_name)
    noon_local = dt.datetime(date_obj.year, date_obj.month, date_obj.day, 12, 0, tzinfo=tz)
    tz_offset_hours = (noon_local.utcoffset() or dt.timedelta(0)).total_seconds() / 3600.0

    day_of_year = date_obj.timetuple().tm_yday
    gamma = 2.0 * math.pi / 365.0 * (day_of_year - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_rad = math.radians(lat)
    zenith_rad = math.radians(90.833)
    cos_ha = (math.cos(zenith_rad) / (math.cos(lat_rad) * math.cos(decl))) - (
        math.tan(lat_rad) * math.tan(decl)
    )
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha_deg = math.degrees(math.acos(cos_ha))

    sunrise_min = 720.0 - 4.0 * (lon + ha_deg) - eqtime + tz_offset_hours * 60.0
    sunset_min = 720.0 - 4.0 * (lon - ha_deg) - eqtime + tz_offset_hours * 60.0

    base = dt.datetime(date_obj.year, date_obj.month, date_obj.day, 0, 0)
    sr = base + dt.timedelta(minutes=round(sunrise_min))
    ss = base + dt.timedelta(minutes=round(sunset_min))
    return sr, ss


# ---------------------------------------------------------------------------
# Tide interpolation, NOAA CO-OPS HTTP calls, range, summary, and sparklines
# ---------------------------------------------------------------------------


def cosine_interpolate(
    target_t: dt.datetime,
    hilo_points: list[dict[str, Any]],
) -> float:
    """Cosine-interpolate predicted water level between bounding Hi/Lo events."""
    if not hilo_points:
        raise ValueError("Cannot interpolate with empty hilo_points")
    if target_t <= hilo_points[0]["t"]:
        return float(hilo_points[0]["v"])
    if target_t >= hilo_points[-1]["t"]:
        return float(hilo_points[-1]["v"])

    for i in range(len(hilo_points) - 1):
        p1 = hilo_points[i]
        p2 = hilo_points[i + 1]
        if p1["t"] <= target_t <= p2["t"]:
            span = (p2["t"] - p1["t"]).total_seconds()
            if span <= 0:
                return float(p1["v"])
            frac = (target_t - p1["t"]).total_seconds() / span
            h1 = float(p1["v"])
            h2 = float(p2["v"])
            return ((h1 + h2) / 2.0) + ((h1 - h2) / 2.0) * math.cos(math.pi * frac)
    return float(hilo_points[-1]["v"])


def linear_interpolate_series(
    target_t: dt.datetime,
    series: list[dict[str, Any]],
) -> float | None:
    """Linearly interpolate a regular hourly/6-min NOAA series."""
    if not series:
        return None
    if target_t < series[0]["t"] or target_t > series[-1]["t"]:
        return None
    for i in range(len(series) - 1):
        p1 = series[i]
        p2 = series[i + 1]
        if p1["t"] <= target_t <= p2["t"]:
            span = (p2["t"] - p1["t"]).total_seconds()
            if span <= 0:
                return float(p1["v"])
            frac = (target_t - p1["t"]).total_seconds() / span
            return float(p1["v"]) + frac * (float(p2["v"]) - float(p1["v"]))
    return None


def predicted_level_at(
    target_t: dt.datetime,
    hilo_points: list[dict[str, Any]],
    hourly_points: list[dict[str, Any]] | None = None,
) -> float:
    """Return predicted height using hourly series if available, else cosine interp."""
    if hourly_points:
        val = linear_interpolate_series(target_t, hourly_points)
        if val is not None:
            return val
    return cosine_interpolate(target_t, hilo_points)


def _noaa_get(params: dict[str, str], timeout: int = 15) -> dict[str, Any]:
    query = urllib.parse.urlencode(params)
    url = f"{NOAA_API_URL}?{query}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hunting-fishing-forecast-skill/1.0 (NOAA CO-OPS)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_station_predictions(
    station_id: str,
    start_date: dt.date,
    days: int = 3,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch Hi/Lo (padded ±1 day) and optional hourly predictions from NOAA CO-OPS."""
    begin_str = (start_date - dt.timedelta(days=1)).strftime("%Y%m%d")
    end_str = (start_date + dt.timedelta(days=days)).strftime("%Y%m%d")

    common = {
        "begin_date": begin_str,
        "end_date": end_str,
        "station": station_id,
        "product": "predictions",
        "datum": "mllw",
        "time_zone": "lst_ldt",
        "units": "english",
        "format": "json",
        "application": "hunting_fishing_forecast_skill",
    }

    hilo_raw = _noaa_get({**common, "interval": "hilo"})
    if "error" in hilo_raw or not hilo_raw.get("predictions"):
        msg = hilo_raw.get("error", {}).get("message", "No Hi/Lo predictions returned")
        raise RuntimeError(f"NOAA station {station_id} Hi/Lo error: {msg}")

    hilo: list[dict[str, Any]] = [
        {
            "t": dt.datetime.strptime(p["t"], "%Y-%m-%d %H:%M"),
            "v": float(p["v"]),
            "type": p["type"],
        }
        for p in hilo_raw["predictions"]
    ]

    hourly: list[dict[str, Any]] = []
    try:
        hourly_raw = _noaa_get({**common, "interval": "h"})
        if "predictions" in hourly_raw and hourly_raw["predictions"]:
            hourly = [
                {
                    "t": dt.datetime.strptime(p["t"], "%Y-%m-%d %H:%M"),
                    "v": float(p["v"]),
                }
                for p in hourly_raw["predictions"]
            ]
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        hourly = []

    return hilo, hourly


def fetch_live_anomaly(
    station_id: str,
    day1: dt.date,
    hilo_points: list[dict[str, Any]],
    hourly_points: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Compute live Day 1 observed-minus-predicted anomaly (ft) if available."""
    try:
        raw = _noaa_get(
            {
                "date": "latest",
                "station": station_id,
                "product": "water_level",
                "datum": "mllw",
                "time_zone": "lst_ldt",
                "units": "english",
                "format": "json",
                "application": "hunting_fishing_forecast_skill",
            }
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    data = raw.get("data")
    if not data:
        return None
    latest = data[-1]
    if not latest.get("v"):
        return None
    obs_t = dt.datetime.strptime(latest["t"], "%Y-%m-%d %H:%M")
    if obs_t.date() != day1:
        return None
    obs_v = float(latest["v"])
    pred_v = predicted_level_at(obs_t, hilo_points, hourly_points)
    return {
        "time": obs_t,
        "observed_ft": round(obs_v, 2),
        "predicted_ft": round(pred_v, 2),
        "anomaly_ft": round(obs_v - pred_v, 1),
    }


def compute_calendar_day_range(
    day: dt.date,
    offset_ft: float,
    hilo_points: list[dict[str, Any]],
    hourly_points: list[dict[str, Any]],
    day1_override: tuple[dt.datetime, float] | None = None,
) -> float:
    """Compute Max(00:00..23:59 real) - Min(00:00..23:59 real), rounded to 0.1 ft."""
    start_dt = dt.datetime(day.year, day.month, day.day, 0, 0)
    end_dt = dt.datetime(day.year, day.month, day.day, 23, 59)

    sample_times: list[dt.datetime] = [
        start_dt + dt.timedelta(minutes=m) for m in range(0, 24 * 60, 15)
    ]
    sample_times.append(end_dt)
    for ev in hilo_points:
        if ev["t"].date() == day:
            sample_times.append(ev["t"])

    real_vals: list[float] = []
    for t in sample_times:
        eff_offset = offset_ft
        if day1_override is not None and t == day1_override[0]:
            eff_offset = day1_override[1]
        real_vals.append(predicted_level_at(t, hilo_points, hourly_points) + eff_offset)

    return round(max(real_vals) - min(real_vals), 1)


def summarize_daylight_flow(
    day: dt.date,
    sunrise: dt.datetime,
    sunset: dt.datetime,
    hilo_points: list[dict[str, Any]],
    hourly_points: list[dict[str, Any]],
    range_24h: float,
) -> str:
    """Build concise plain-English daylight time-on-water summary (-30m SR to SS)."""
    win_start = sunrise - dt.timedelta(minutes=30)
    win_end = sunset

    turns = [
        ev for ev in hilo_points if win_start < ev["t"] < win_end
    ]
    turns.sort(key=lambda e: e["t"])

    def trend_word(t_a: dt.datetime, t_b: dt.datetime) -> str:
        ha = predicted_level_at(t_a, hilo_points, hourly_points)
        hb = predicted_level_at(t_b, hilo_points, hourly_points)
        return "rising" if hb >= ha else "falling"

    if not turns:
        direction = trend_word(win_start, win_end)
        body = f"{direction.capitalize()} steadily all daylight"
    elif len(turns) == 1:
        t1 = turns[0]
        first = "Falling" if t1["type"] == "L" else "Rising"
        second = "rising" if t1["type"] == "L" else "falling"
        body = f"{first} until {fmt_time_compact(t1['t'])}, then {second} through sunset"
    else:
        clauses: list[str] = []
        for idx, ev in enumerate(turns):
            action = "falling" if ev["type"] == "L" else "rising"
            if idx == 0:
                action = action.capitalize()
            clauses.append(f"{action} until {fmt_time_compact(ev['t'])}")
        final_dir = "rising" if turns[-1]["type"] == "L" else "falling"
        clauses.append(f"then {final_dir} into sunset")
        body = ", ".join(clauses)

    return f"{fmt_day_header(day)}: {body}. 24h range {fmt_ft(range_24h)} ft."


def build_global_sparklines(
    station_samples: dict[str, list[tuple[dt.date, list[float]]]],
) -> dict[str, str]:
    """Render uniform-baseline 3-day sparklines using ONE global [H_min, H_max]."""
    all_vals: list[float] = []
    for day_list in station_samples.values():
        for _, vals in day_list:
            all_vals.extend(vals)

    if not all_vals:
        return {sid: "" for sid in station_samples}

    h_min = min(all_vals)
    h_max = max(all_vals)

    def to_block(val: float) -> str:
        if abs(h_max - h_min) < 1e-9:
            return "▄"
        idx = round(7.0 * (val - h_min) / (h_max - h_min))
        idx = max(0, min(7, idx))
        return SPARK_BLOCKS[idx]

    def to_arrow(a: float, b: float) -> str:
        diff = b - a
        if diff > ARROW_THRESHOLD_FT:
            return "↑"
        if diff < -ARROW_THRESHOLD_FT:
            return "↓"
        return "→"

    rendered: dict[str, str] = {}
    for sid, day_list in station_samples.items():
        day_chunks: list[str] = []
        for day, vals in day_list:
            glyphs = [to_block(v) for v in vals]
            arrows = [to_arrow(vals[i], vals[i + 1]) for i in range(len(vals) - 1)]
            seg = "".join(
                glyphs[i] + (arrows[i] if i < len(arrows) else "")
                for i in range(len(glyphs))
            )
            day_chunks.append(f"{fmt_md(day)} {seg}")
        rendered[sid] = " -> ".join(day_chunks)
    return rendered


# ---------------------------------------------------------------------------
# End-to-end station orchestration
# ---------------------------------------------------------------------------


def build_tide_report(
    profile: dict[str, Any],
    start_date: dt.date,
    winds_by_tier: dict[str, list[str]],
    sunrises: list[dt.datetime] | None = None,
    sunsets: list[dt.datetime] | None = None,
    use_live_calibration: bool = True,
    station_data_override: dict[str, tuple[list[dict[str, Any]], list[dict[str, Any]]]]
    | None = None,
    live_anomaly_override: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Compute complete tidal summaries, tables, and shared-scale sparklines."""
    tz_name = profile["profile"]["timezone"]
    days_count = int(profile["profile"].get("forecast_days", 3))
    dates = [start_date + dt.timedelta(days=i) for i in range(days_count)]

    coastal = profile["coastal"]
    sub_blocks = coastal["sub_blocks"]
    offset_table = coastal["wind_offset_table"]
    extreme_wind_kt = int(coastal.get("extreme_wind_kt", 25))

    # Default sunrise/sunset from primary station coordinates if not supplied
    if sunrises is None or sunsets is None:
        primary_st = sub_blocks[0]["station"]
        sunrises = []
        sunsets = []
        for d in dates:
            sr, ss = estimate_sunrise_sunset(
                d, float(primary_st["lat"]), float(primary_st["lon"]), tz_name
            )
            sunrises.append(sr)
            sunsets.append(ss)

    station_samples: dict[str, list[tuple[dt.date, list[float]]]] = {}
    stations_out: list[dict[str, Any]] = []
    extreme_flags: list[str] = []

    for block in sub_blocks:
        st = block["station"]
        sid = str(st["id"])
        tier = str(block["wind_tier"])
        tier_winds = winds_by_tier.get(tier) or [""] * days_count

        if station_data_override and sid in station_data_override:
            hilo, hourly = station_data_override[sid]
        else:
            hilo, hourly = fetch_station_predictions(sid, start_date, days_count)

        live_cal: dict[str, Any] | None = None
        if st.get("live_calibration") and use_live_calibration:
            if live_anomaly_override is not None and sid in live_anomaly_override:
                live_cal = live_anomaly_override[sid]
            else:
                live_cal = fetch_live_anomaly(sid, dates[0], hilo, hourly)

        day_rows: list[dict[str, Any]] = []
        day_summaries: list[str] = []
        spark_days: list[tuple[dt.date, list[float]]] = []

        for day_idx, day in enumerate(dates):
            w_spec = tier_winds[day_idx] if day_idx < len(tier_winds) else ""
            w_info = lookup_wind_offset(w_spec, tier, offset_table, extreme_wind_kt)
            base_offset = w_info["offset_ft"]
            if w_info["extreme_wind"]:
                extreme_flags.append(
                    f"{block['name']} {fmt_day_header(day)}: {w_info['wind_label']}"
                )

            day_events = [ev for ev in hilo if ev["t"].date() == day]
            day_events.sort(key=lambda e: e["t"])

            # Optional Day 1 live anomaly applied to earliest Day 1 turning point
            day1_override: tuple[dt.datetime, float] | None = None
            if day_idx == 0 and live_cal is not None and day_events:
                day1_override = (day_events[0]["t"], float(live_cal["anomaly_ft"]))

            lows: list[str] = []
            highs: list[str] = []
            used_offsets: list[float] = []
            for ev in day_events:
                eff_off = (
                    day1_override[1]
                    if (day1_override is not None and ev["t"] == day1_override[0])
                    else base_offset
                )
                used_offsets.append(eff_off)
                pred_r = round(ev["v"], 1)
                real_r = round(pred_r + eff_off, 1)
                cell = f"{fmt_time_compact(ev['t'])} {fmt_ft(pred_r)}→{fmt_ft(real_r)}"
                if ev["type"] == "L":
                    lows.append(cell)
                else:
                    highs.append(cell)

            range_24h = compute_calendar_day_range(
                day, base_offset, hilo, hourly, day1_override=day1_override
            )
            summary_line = summarize_daylight_flow(
                day, sunrises[day_idx], sunsets[day_idx], hilo, hourly, range_24h
            )
            day_summaries.append(summary_line)

            # Format offset cell
            if day1_override is not None and abs(day1_override[1] - base_offset) >= 0.05:
                offset_display = (
                    f"{fmt_signed_ft(day1_override[1])} / {fmt_signed_ft(base_offset)} "
                    f"(live / {w_info['wind_label']})"
                )
            else:
                offset_display = f"{fmt_signed_ft(base_offset)} ({w_info['wind_label']})"

            day_rows.append(
                {
                    "day": fmt_day_header(day),
                    "date": day.isoformat(),
                    "offset_ft": base_offset,
                    "offset_display": offset_display,
                    "low": " / ".join(lows) if lows else "None",
                    "high": " / ".join(highs) if highs else "None",
                    "range_24h_ft": range_24h,
                }
            )

            # 4 sparkline anchors: 00:00, 06:00, 12:00, 18:00
            anchor_vals: list[float] = []
            for hr in (0, 6, 12, 18):
                anchor_t = dt.datetime(day.year, day.month, day.day, hr, 0)
                eff_off = (
                    day1_override[1]
                    if (day1_override is not None and hr == 0)
                    else base_offset
                )
                anchor_vals.append(
                    predicted_level_at(anchor_t, hilo, hourly) + eff_off
                )
            spark_days.append((day, anchor_vals))

        station_samples[sid] = spark_days
        stations_out.append(
            {
                "block_id": block["id"],
                "block_name": block["name"],
                "marine_zone": block["marine_zone"],
                "station_id": sid,
                "station_name": st["name"],
                "live_calibration": (
                    {
                        "time": live_cal["time"].isoformat(timespec="minutes"),
                        "observed_ft": live_cal["observed_ft"],
                        "predicted_ft": live_cal["predicted_ft"],
                        "anomaly_ft": live_cal["anomaly_ft"],
                    }
                    if live_cal
                    else None
                ),
                "summaries": day_summaries,
                "rows": day_rows,
            }
        )

    sparklines = build_global_sparklines(station_samples)
    for st_obj in stations_out:
        st_obj["sparkline"] = sparklines[st_obj["station_id"]]

    return {
        "start_date": start_date.isoformat(),
        "timezone": tz_name,
        "extreme_wind_flags": extreme_flags,
        "stations": stations_out,
    }


def render_markdown(report: dict[str, Any]) -> str:
    """Render deterministic tidal blocks matching SKILL.md EXACT OUTPUT TEMPLATE."""
    sections: list[str] = []
    for st in report["stations"]:
        lines = [
            f"#### {st['block_name']}",
            f"Tides: NOAA {st['station_id']} ({st['station_name']})",
        ]
        for s_line in st["summaries"]:
            lines.append(f"* {s_line}")
        lines.append(f"* 3-Day Flow (12a/6a/12p/6p): `{st['sparkline']}`")
        lines.append("")
        lines.append("| Day | Offset (ft) | Low (Pred→Real) | High (Pred→Real) | Range (24h) |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for row in st["rows"]:
            lines.append(
                f"| {row['day']} | {row['offset_display']} | {row['low']} | {row['high']} | {fmt_ft(row['range_24h_ft'])} ft |"
            )
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch NOAA CO-OPS tides and compute wind-adjusted tables & global-scale sparklines."
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=DEFAULT_PROFILE_PATH,
        help="Path to location-profile.yaml",
    )
    parser.add_argument(
        "--start-date",
        default=None,
        help="Day 1 date in YYYY-MM-DD (defaults to today in profile timezone)",
    )
    parser.add_argument(
        "--wind-inside",
        nargs="+",
        default=[],
        help="NWS bay/inside winds per day (applied to 'inside' and 'islands' tiers unless --wind-islands is set)",
    )
    parser.add_argument(
        "--wind-islands",
        nargs="+",
        default=[],
        help="Optional separate NWS winds per day for 'islands' tier",
    )
    parser.add_argument(
        "--wind-offshore",
        nargs="+",
        default=[],
        help="NWS offshore winds per day for 'offshore' tier",
    )
    parser.add_argument(
        "--sunrise",
        default=None,
        help="Comma-separated local sunrise times per day (e.g. '6:55a,6:55a,6:56a')",
    )
    parser.add_argument(
        "--sunset",
        default=None,
        help="Comma-separated local sunset times per day (e.g. '5:13p,5:13p,5:14p')",
    )
    parser.add_argument(
        "--no-live-calibration",
        action="store_true",
        help="Skip Day 1 NOAA live water_level anomaly calibration",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )

    args = parser.parse_args(argv)
    profile = load_profile(args.profile)
    tz_name = profile["profile"]["timezone"]
    days_count = int(profile["profile"].get("forecast_days", 3))

    if args.start_date:
        start_date = dt.date.fromisoformat(args.start_date)
    else:
        start_date = dt.datetime.now(ZoneInfo(tz_name)).date()

    dates = [start_date + dt.timedelta(days=i) for i in range(days_count)]

    sunrises: list[dt.datetime] | None = None
    sunsets: list[dt.datetime] | None = None
    if args.sunrise and args.sunset:
        sr_parts = [p.strip() for p in args.sunrise.split(",")]
        ss_parts = [p.strip() for p in args.sunset.split(",")]
        sunrises = [
            parse_compact_time(dates[i], sr_parts[min(i, len(sr_parts) - 1)])
            for i in range(days_count)
        ]
        sunsets = [
            parse_compact_time(dates[i], ss_parts[min(i, len(ss_parts) - 1)])
            for i in range(days_count)
        ]

    winds_by_tier = {
        "inside": args.wind_inside,
        "islands": args.wind_islands or args.wind_inside,
        "offshore": args.wind_offshore or args.wind_inside,
    }

    report = build_tide_report(
        profile=profile,
        start_date=start_date,
        winds_by_tier=winds_by_tier,
        sunrises=sunrises,
        sunsets=sunsets,
        use_live_calibration=not args.no_live_calibration,
    )

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
