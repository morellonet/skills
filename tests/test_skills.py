"""Automated Agent Skills spec validator, leak guard, and unit tests."""

from __future__ import annotations

import datetime as dt
import importlib.util
import py_compile
import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
HFF_DIR = SKILLS_DIR / "hunting-fishing-forecast"
FETCH_TIDES_PATH = HFF_DIR / "scripts" / "fetch_tides.py"
PROFILE_PATH = HFF_DIR / "references" / "location-profile.yaml"
SAMPLE_OUTPUT_PATH = HFF_DIR / "assets" / "sample-output.md"


def _load_fetch_tides():
    spec = importlib.util.spec_from_file_location("fetch_tides", FETCH_TIDES_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_frontmatter(skill_md: str) -> tuple[dict[str, str], str]:
    lines = skill_md.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError("SKILL.md must begin with '---' YAML frontmatter delimiter")
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise AssertionError("SKILL.md missing closing '---' YAML frontmatter delimiter")

    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


class TestAgentSkillsSpec(unittest.TestCase):
    """Validate every skill under skills/ against the agentskills.io open spec."""

    def test_skills_directory_exists_and_non_empty(self):
        self.assertTrue(SKILLS_DIR.is_dir(), "Missing skills/ container directory")
        skill_dirs = [p for p in SKILLS_DIR.iterdir() if p.is_dir()]
        self.assertGreater(len(skill_dirs), 0, "Expected at least one skill under skills/")

    def test_each_skill_conforms_to_spec(self):
        root_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        name_re = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")

        for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
            skill_md_path = skill_dir / "SKILL.md"
            readme_path = skill_dir / "README.md"
            self.assertTrue(skill_md_path.is_file(), f"Missing SKILL.md in {skill_dir.name}")
            self.assertTrue(readme_path.is_file(), f"Missing README.md in {skill_dir.name}")

            text = skill_md_path.read_text(encoding="utf-8")
            meta, body = _parse_frontmatter(text)

            # Frontmatter validation
            self.assertEqual(
                meta.get("name"),
                skill_dir.name,
                f"SKILL.md name must match directory name ({skill_dir.name})",
            )
            self.assertRegex(meta["name"], name_re)
            desc = meta.get("description", "")
            self.assertTrue(1 <= len(desc) <= 1024, f"Invalid description length in {skill_dir.name}")

            # Non-empty body and progressive-disclosure length guard (< 500 lines)
            body_lines = [ln for ln in body.splitlines() if ln.strip()]
            self.assertGreater(
                len(body_lines),
                20,
                f"SKILL.md body in {skill_dir.name} looks empty or stubbed",
            )
            self.assertLessEqual(
                len(text.splitlines()),
                500,
                f"SKILL.md in {skill_dir.name} exceeds 500-line progressive disclosure guideline",
            )

            # Relative links in SKILL.md and README.md must resolve to existing files
            for doc_path in (skill_md_path, readme_path):
                doc_text = doc_path.read_text(encoding="utf-8")
                for rel in re.findall(r"\]\(\./((?:references|scripts|assets)/[^)#]+)\)", doc_text):
                    target = skill_dir / rel
                    self.assertTrue(
                        target.exists(),
                        f"Broken relative link ./{rel} in {doc_path.relative_to(REPO_ROOT)}",
                    )

            # Root README lists the skill
            self.assertIn(
                f"./skills/{skill_dir.name}/",
                root_readme,
                f"Root README.md does not link to ./skills/{skill_dir.name}/",
            )

            # Every Python script compiles cleanly and every shell script passes bash -n
            scripts_dir = skill_dir / "scripts"
            if scripts_dir.is_dir():
                for py_file in scripts_dir.glob("*.py"):
                    py_compile.compile(str(py_file), doraise=True)
                for sh_file in scripts_dir.glob("*.sh"):
                    res = subprocess.run(["bash", "-n", str(sh_file)], capture_output=True, text=True)
                    self.assertEqual(res.returncode, 0, f"Syntax error in {sh_file}: {res.stderr}")

    def test_repo_hygiene_and_no_personal_leaks(self):
        self.assertTrue((REPO_ROOT / "LICENSE").is_file())
        self.assertTrue((REPO_ROOT / ".gitignore").is_file())
        self.assertFalse(
            (REPO_ROOT / "hunting-fishing-forecast").exists(),
            "Legacy top-level hunting-fishing-forecast/ should be moved under skills/",
        )
        for p in REPO_ROOT.rglob(".DS_Store"):
            self.fail(f"Found macOS .DS_Store file: {p}")

        forbidden = [
            "/Users/",
            "/home/",
            "@gutsy.com",
            "morello.net",
            "dogfood",
            "johnlmorello",
            "torrents",
            "/mnt/var/",
            "reg.mini.dev",
            "huntlog",
            "motools",
            "/var/plex",
            "Exalted Master",
            "Part A",
            "Part B",
            "Part C",
            "WeatherWorld",
            "WeatherBug",
        ]
        tracked = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=REPO_ROOT,
            text=True,
        ).splitlines()
        for rel in tracked:
            if not rel or rel == "tests/test_skills.py":
                continue
            p = REPO_ROOT / rel
            if not p.is_file() or p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            for pat in forbidden:
                self.assertNotIn(pat, text, f"Forbidden pattern {pat!r} found in {rel}")


class TestHuntingFishingForecast(unittest.TestCase):
    """Offline unit tests for location-profile.yaml, sample output, and fetch_tides.py."""

    @classmethod
    def setUpClass(cls):
        cls.ft = _load_fetch_tides()

    def test_profile_parses_with_stdlib_yaml_parser(self):
        raw = PROFILE_PATH.read_text(encoding="utf-8")
        prof = self.ft._parse_yaml_stdlib(raw)
        self.assertEqual(prof["profile"]["timezone"], "America/Chicago")
        self.assertEqual(prof["profile"]["forecast_days"], 3)
        self.assertTrue(prof["weather"]["single_provider_per_table"])
        self.assertTrue(prof["coastal"]["enabled"])
        self.assertEqual(prof["coastal"]["hunting_species"], ["East Zone Waterfowl"])

        blocks = prof["coastal"]["sub_blocks"]
        self.assertEqual(len(blocks), 3)
        self.assertEqual(
            [str(b["station"]["id"]) for b in blocks],
            ["8762928", "8762675", "8763506"],
        )
        self.assertEqual(
            [b["name"] for b in blocks],
            ["Inside (Cocodrie)", "Islands (Timbalier)", "Offshore"],
        )
        self.assertEqual(len(prof["coastal"]["wind_offset_table"]), 6)

    def test_sample_output_and_preview_assets_conform(self):
        self.assertTrue(SAMPLE_OUTPUT_PATH.is_file())
        self.assertTrue((HFF_DIR / "assets" / "gemini-preview-inland.png").is_file())
        self.assertTrue((HFF_DIR / "assets" / "gemini-preview-coastal.png").is_file())

        sample = SAMPLE_OUTPUT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("~", sample)
        self.assertNotIn("http://", sample)
        self.assertNotIn("https://", sample)
        self.assertIn("Lunar State:", sample)
        self.assertIn("### Norwood, LA (Deer Area 4)", sample)
        self.assertIn("#### Inside (Cocodrie)", sample)
        self.assertIn("#### Islands (Timbalier)", sample)
        self.assertIn("#### Offshore", sample)
        self.assertIn("### Season Changes (Next 7 Days:", sample)

    def test_wind_parsing_and_offset_lookup(self):
        prof = self.ft.load_profile(PROFILE_PATH)
        table = prof["coastal"]["wind_offset_table"]

        p1 = self.ft.parse_wind_spec("NE 10-15 kt, then N 5-10")
        self.assertEqual((p1["dir"], p1["group"], p1["speed_kt"]), ("NE", "N_GROUP", 12))
        self.assertEqual(self.ft.lookup_wind_offset("NE 10-15 kt", "inside", table)["offset_ft"], -0.3)
        self.assertEqual(self.ft.lookup_wind_offset("NE 10-15 kt", "islands", table)["offset_ft"], -0.2)
        self.assertEqual(self.ft.lookup_wind_offset("NE 10-15 kt", "offshore", table)["offset_ft"], -0.2)

        self.assertEqual(self.ft.lookup_wind_offset("NW around 5 kt", "inside", table)["offset_ft"], 0.0)
        self.assertEqual(self.ft.lookup_wind_offset("E 5 to 10 kt", "inside", table)["offset_ft"], 0.1)
        self.assertEqual(self.ft.lookup_wind_offset("Light and variable", "inside", table)["offset_ft"], 0.0)

        extreme = self.ft.lookup_wind_offset("N 25-30 kt", "inside", table, extreme_wind_kt=25)
        self.assertEqual(extreme["offset_ft"], -1.2)
        self.assertTrue(extreme["extreme_wind"])

    def test_cosine_interpolation(self):
        pts = [
            {"t": dt.datetime(2026, 12, 28, 0, 0), "v": 1.0, "type": "H"},
            {"t": dt.datetime(2026, 12, 28, 12, 0), "v": 0.0, "type": "L"},
        ]
        self.assertAlmostEqual(self.ft.cosine_interpolate(dt.datetime(2026, 12, 28, 0, 0), pts), 1.0)
        self.assertAlmostEqual(self.ft.cosine_interpolate(dt.datetime(2026, 12, 28, 6, 0), pts), 0.5)
        self.assertAlmostEqual(self.ft.cosine_interpolate(dt.datetime(2026, 12, 28, 12, 0), pts), 0.0)

    def test_end_to_end_offline_report_rollovers_live_cal_and_sparklines(self):
        prof = self.ft.load_profile(PROFILE_PATH)
        d1 = dt.date(2026, 12, 28)

        # Synthetic Hi/Lo data including a rollover where Day 1 has NO High
        # (High occurs at 00:05 on Day 2) and Day 2 has TWO Highs.
        def mk_hilo(amp: float):
            return [
                {"t": dt.datetime(2026, 12, 27, 12, 0), "v": -0.3 * amp, "type": "L"},
                {"t": dt.datetime(2026, 12, 27, 23, 50), "v": 0.9 * amp, "type": "H"},
                {"t": dt.datetime(2026, 12, 28, 12, 30), "v": -0.3 * amp, "type": "L"},
                # Day 2 starts with a 12:05a High (must stay on Day 2, NOT Day 1!)
                {"t": dt.datetime(2026, 12, 29, 0, 5), "v": 0.8 * amp, "type": "H"},
                {"t": dt.datetime(2026, 12, 29, 12, 40), "v": 0.0, "type": "L"},
                {"t": dt.datetime(2026, 12, 29, 21, 0), "v": 0.5 * amp, "type": "H"},
                {"t": dt.datetime(2026, 12, 30, 10, 50), "v": 0.2 * amp, "type": "L"},
                {"t": dt.datetime(2026, 12, 30, 19, 10), "v": 0.5 * amp, "type": "H"},
                {"t": dt.datetime(2026, 12, 31, 10, 0), "v": 0.1 * amp, "type": "L"},
            ]

        override = {
            "8762928": (mk_hilo(1.0), []),
            "8762675": (mk_hilo(1.2), []),
            "8763506": (mk_hilo(1.5), []),
        }
        live_cal = {
            "8762928": {
                "time": dt.datetime(2026, 12, 28, 9, 0),
                "observed_ft": 0.0,
                "predicted_ft": 0.4,
                "anomaly_ft": -0.4,
            }
        }

        report = self.ft.build_tide_report(
            profile=prof,
            start_date=d1,
            winds_by_tier={
                "inside": ["NE 10-15 kt", "NW around 5 kt", "E 5-10 kt"],
                "islands": ["NE 10-15 kt", "NW around 5 kt", "E 5-10 kt"],
                "offshore": ["N 5-10 kt", "N 5-10 kt", "E 10-15 kt"],
            },
            sunrises=[
                dt.datetime(2026, 12, 28, 6, 55),
                dt.datetime(2026, 12, 29, 6, 55),
                dt.datetime(2026, 12, 30, 6, 56),
            ],
            sunsets=[
                dt.datetime(2026, 12, 28, 17, 13),
                dt.datetime(2026, 12, 29, 17, 13),
                dt.datetime(2026, 12, 30, 17, 14),
            ],
            use_live_calibration=True,
            station_data_override=override,
            live_anomaly_override=live_cal,
        )

        inside = report["stations"][0]
        # Midnight rollover check: Day 1 has no High -> "None"; Day 2 has both Highs separated by " / "
        self.assertEqual(inside["rows"][0]["high"], "None")
        self.assertIn("12:05a", inside["rows"][1]["high"])
        self.assertIn(" / ", inside["rows"][1]["high"])
        # Live Day 1 anomaly (-0.4) applied to Day 1's earliest turning point (-0.3 -> -0.7)
        self.assertIn("-0.3→-0.7", inside["rows"][0]["low"])

        # Summary 24h range must match table Range (24h) cell identically for every station/day
        for st in report["stations"]:
            for summary, row in zip(st["summaries"], st["rows"]):
                self.assertIn(f"24h range {row['range_24h_ft']:.1f} ft.", summary)
            # 3-day sparkline has 3 segments separated by " -> "
            self.assertEqual(len(st["sparkline"].split(" -> ")), 3)

        md = self.ft.render_markdown(report)
        self.assertNotIn("~", md)
        self.assertIn("Inside (Cocodrie)", md)
        self.assertIn("Islands (Timbalier)", md)
        self.assertIn("Offshore", md)


if __name__ == "__main__":
    unittest.main()
