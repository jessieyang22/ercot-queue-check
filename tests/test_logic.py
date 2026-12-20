import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import analyze  # noqa: E402
import parse  # noqa: E402


def test_report_month_prefers_corrections():
    a = parse.report_month("RPT.x.GIS_Report_July_2020.xlsx")
    b = parse.report_month("RPT.x.GIS_Report_July_2020_CORRECTION2.xlsx")
    c = parse.report_month("RPT.x.GIS_Report_November2026.xlsx")
    assert a[0] == b[0] == pd.Timestamp(2020, 7, 1)
    assert b[1] > a[1]
    assert c[0] == pd.Timestamp(2026, 11, 1)


def test_placeholder_dates_are_blank():
    from datetime import datetime
    assert pd.isna(parse.to_date(datetime(1900, 1, 1)))
    assert parse.to_date("2021-03-04") == pd.Timestamp("2021-03-04")
    assert pd.isna(parse.to_date(None))


def test_tech_group():
    assert analyze.tech_group("BA", "OTH") == "storage"
    assert analyze.tech_group("PV", "SOL") == "solar"
    assert analyze.tech_group("WT", "WIN") == "wind"
    assert analyze.tech_group("CC", "GAS") == "gas"


def _panel():
    m = [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-02-01"), pd.Timestamp("2020-03-01")]
    rows = []
    base = dict(name="x", county="Pecos", zone="WEST", mw=100.0, fuel="SOL", tech="PV",
                fis_req=pd.Timestamp("2019-05-01"), fis_appr=pd.NaT, ia_signed=pd.NaT,
                proj_cod=pd.Timestamp("2021-01-01"), sync=pd.NaT)
    # A syncs in Feb 2020, B is cancelled, C stays pending, D is inactive now, E vanishes
    for i, mo in enumerate(m):
        rows.append({**base, "inr": "20INR0001", "report_month": mo,
                     "sync": pd.Timestamp("2020-02-10") if i >= 1 else pd.NaT})
        rows.append({**base, "inr": "20INR0003", "report_month": mo})
        rows.append({**base, "inr": "20INR0004", "report_month": mo})
        if i < 1:
            rows.append({**base, "inr": "20INR0002", "report_month": mo})
            rows.append({**base, "inr": "20INR0005", "report_month": mo})
    p = pd.DataFrame(rows)
    c = pd.DataFrame([
        {"inr": "20INR0002", "kind": "cancel", "date": pd.Timestamp("2020-01-20"), "report_month": m[1]},
        {"inr": "20INR0004", "kind": "inactive", "date": pd.Timestamp("2020-02-20"), "report_month": m[2]},
        # inactive earlier but not in the latest report: should not count as inactive
        {"inr": "20INR0003", "kind": "inactive", "date": pd.Timestamp("2020-01-05"), "report_month": m[0]},
    ])
    return p, c


def test_outcomes():
    p, c = _panel()
    proj, last = analyze.project_table(p, c)
    o = proj.outcome.to_dict()
    assert o == {"20INR0001": "synced", "20INR0002": "cancelled", "20INR0003": "pending",
                 "20INR0004": "inactive", "20INR0005": "dropped_unlisted"}
    assert proj.exited.sum() == 2


def test_crowding_excludes_own_and_synced():
    p, c = _panel()
    proj, _ = analyze.project_table(p, c)
    cc = analyze.county_crowding(p, proj.loc[["20INR0003"]])
    # Jan 2020 report (clamped from the 2019 FIS month to the panel start): 4 other live projects x 100 MW
    assert cc.county_queue_mw.iloc[0] == 400.0
