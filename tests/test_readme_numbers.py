"""Fails if any headline number in README.md differs from results/summary.json."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def readme_table():
    rows = {}
    for line in (ROOT / "README.md").read_text().splitlines():
        m = re.match(r"^\|\s*([a-z0-9_]+)\s*\|\s*([^|]+?)\s*\|", line)
        if m and m.group(1) not in ("key",):
            rows[m.group(1)] = m.group(2)
    return rows


def test_headline_numbers_match_results():
    summary = json.loads((ROOT / "results" / "summary.json").read_text())
    rows = readme_table()
    assert len(rows) >= 15
    for key, shown in rows.items():
        assert key in summary, f"{key} not in summary.json"
        assert json.loads(shown) == summary[key], f"{key}: README {shown} vs results {summary[key]}"


def test_prose_numbers_match_results():
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    text = (ROOT / "README.md").read_text()
    pct = lambda v: f"{v * 100:.1f}%"  # noqa: E731
    for v in [s["cohort_share_synced"], s["cohort_share_exited"], s["cohort_share_pending"],
              s["exited_share_fis_approved"], s["exited_share_ia_signed"], s["slip_ss_share_late_over_6m"]]:
        assert pct(v) in text, pct(v)
    assert f"{s['slip_ss_median_months_from_ia']} months" in text
    assert f"{s['slip_ss_median_months_from_first']} months" in text
    assert f"Of the {s['cohort_n']} projects" in text
    assert f"For {s['slip_ss_n']} solar and storage" in text
    assert pct(s["crowd_high_share_synced"]) in text and pct(s["crowd_low_share_synced"]) in text
