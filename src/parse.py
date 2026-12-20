"""Parse the monthly GIS reports into one long panel (one row per project per report month).

Output: data/panel.csv and data/cancels.csv (both gitignored, rebuilt from data/raw).
"""
import re
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# header text in the report -> our column name
COLS = {
    "INR": "inr", "Project Name": "name", "County": "county", "CDR Reporting Zone": "zone",
    "Projected COD": "proj_cod", "Fuel": "fuel", "Technology": "tech", "Capacity (MW)": "mw",
    "FIS Requested": "fis_req", "FIS Approved": "fis_appr", "IA Signed": "ia_signed",
    "Approved for Synchronization": "sync",
}
DATE_COLS = ["proj_cod", "fis_req", "fis_appr", "ia_signed", "sync"]


def report_month(fname):
    """GIS_Report_April_2020_revised.xlsx -> (2020-04-01, rank) where rank prefers corrected files."""
    m = re.search(r"GIS_Report_([A-Za-z]+)_?(\d{4})(.*)\.xlsx", fname)
    mon, yr, tail = m.group(1).lower()[:3], int(m.group(2)), m.group(3).lower()
    rank = 0 if not tail else (2 if "2" in tail else 1)
    return pd.Timestamp(yr, MONTHS[mon], 1), rank


def to_date(v):
    if isinstance(v, datetime):
        d = pd.Timestamp(v)
        return pd.NaT if d.year <= 1900 else d  # ERCOT uses 1-1-1900 as a placeholder
    if isinstance(v, str):
        d = pd.to_datetime(v.strip(), errors="coerce")
        return pd.NaT if pd.isna(d) or d.year <= 1900 else d
    return pd.NaT


def read_sheet(ws, key="INR"):
    rows = ws.iter_rows(values_only=True)
    header = None
    for row in rows:
        if row and str(row[0]).strip() == key:
            header = [str(c).strip() if c is not None else "" for c in row]
            break
    out = []
    for row in rows:
        if not row or row[0] is None:
            continue
        inr = str(row[0]).strip()
        if not re.match(r"^\d{2}INR\d{4}", inr):
            continue
        out.append(dict(zip(header, row)))
    return out


def parse_file(path):
    wb = openpyxl.load_workbook(path, read_only=True)
    det = [n for n in wb.sheetnames if n.startswith("Project Details") and "Small" not in n][0]
    recs = []
    for r in read_sheet(wb[det]):
        rec = {v: r.get(k) for k, v in COLS.items()}
        rec["inr"] = str(rec["inr"]).strip()
        for c in DATE_COLS:
            rec[c] = to_date(rec[c])
        try:
            rec["mw"] = float(rec["mw"])
        except (TypeError, ValueError):
            rec["mw"] = None
        for c in ["county", "zone", "fuel", "tech", "name"]:
            rec[c] = str(rec[c]).strip() if rec[c] is not None else ""
        recs.append(rec)
    cancels = []
    for n in wb.sheetnames:
        if "Cancel" in n or "Inactive" in n:
            kind = "cancel" if "Cancel" in n else "inactive"
            for r in read_sheet(wb[n]):
                dkey = "Cancel Date" if kind == "cancel" else "Inactive Date"
                cancels.append({"inr": str(r["INR"]).strip(), "kind": kind,
                                "date": to_date(r.get(dkey)), "fuel": r.get("Fuel"),
                                "county": r.get("County")})
    return recs, cancels


def build():
    by_month = {}
    for p in sorted(RAW.glob("*.xlsx")):
        month, rank = report_month(p.name)
        if month not in by_month or rank > by_month[month][1]:
            by_month[month] = (p, rank)
    panel, cancels = [], []
    for month, (p, _) in sorted(by_month.items()):
        recs, cc = parse_file(p)
        for r in recs:
            r["report_month"] = month
        for c in cc:
            c["report_month"] = month
        panel += recs
        cancels += cc
    panel = pd.DataFrame(panel)
    cancels = pd.DataFrame(cancels)
    panel.to_csv(ROOT / "data" / "panel.csv", index=False)
    cancels.to_csv(ROOT / "data" / "cancels.csv", index=False)
    return panel, cancels


if __name__ == "__main__":
    panel, cancels = build()
    print(len(panel), "panel rows,", panel.report_month.nunique(), "months,", panel.inr.nunique(), "projects")
    print(len(cancels), "cancel/inactive rows,", cancels.inr.nunique(), "projects")
