"""Outcome, exit-stage, COD-slip and crowding tables from the GIS panel.

Writes aggregate tables to results/ and the headline numbers to results/summary.json.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
DATES = ["proj_cod", "fis_req", "fis_appr", "ia_signed", "sync", "report_month"]
COHORT = (2019, 2021)  # FIS requested in these years: at least about 5 years of follow-up


def tech_group(tech, fuel):
    if tech in ("BA", "BL", "BO") or fuel == "BAT":
        return "storage"
    if tech == "PV" or fuel == "SOL":
        return "solar"
    if tech == "WT" or fuel == "WIN":
        return "wind"
    if fuel == "GAS":
        return "gas"
    return "other"


def load():
    p = pd.read_csv(ROOT / "data" / "panel.csv", low_memory=False)
    for c in DATES:
        p[c] = pd.to_datetime(p[c], format="mixed", errors="coerce")
    c = pd.read_csv(ROOT / "data" / "cancels.csv", low_memory=False)
    c["date"] = pd.to_datetime(c["date"], format="mixed", errors="coerce")
    c["report_month"] = pd.to_datetime(c["report_month"])
    return p.sort_values(["inr", "report_month"]), c


def project_table(p, c):
    """One row per project: attributes, outcome, and stage reached at its last listing."""
    last_month = p.report_month.max()
    g = p.groupby("inr")
    proj = g.last()[["name", "county", "zone", "mw", "fuel", "tech"]].copy()
    proj["group"] = [tech_group(t, f) for t, f in zip(proj.tech, proj.fuel)]
    proj["first_seen"] = g.report_month.min()
    proj["last_seen"] = g.report_month.max()
    proj["fis_req"] = g.fis_req.min()
    proj["fis_appr_last"] = g.fis_appr.last()
    proj["ia_last"] = g.ia_signed.last()
    # sync only counts once the report itself is past that date
    synced = p[p.sync.notna() & (p.sync <= p.report_month + pd.offsets.MonthEnd(0))]
    proj["sync"] = synced.groupby("inr").sync.min()
    cancel = c[c.kind == "cancel"].groupby("inr").date.min()
    # inactive = suspended, can come back. Use the status in the latest report only.
    inactive = c[(c.kind == "inactive") & (c.report_month == last_month)].groupby("inr").date.min()
    proj["cancel_date"] = cancel
    proj["inactive_date"] = inactive
    listed_now = proj.last_seen == last_month

    def outcome(r):
        if pd.notna(r.sync):
            return "synced"
        if pd.notna(r.cancel_date):
            return "cancelled"
        if pd.notna(r.inactive_date):
            return "inactive"
        if r.listed_now:
            return "pending"
        return "dropped_unlisted"

    proj["listed_now"] = listed_now
    proj["outcome"] = proj.apply(outcome, axis=1)
    proj["exited"] = proj.outcome.isin(["cancelled", "dropped_unlisted"])
    return proj, last_month


def cohort_outcomes(proj):
    d = proj[proj.fis_req.notna()].copy()
    d["fis_year"] = d.fis_req.dt.year
    d = d[(d.fis_year >= 2019) & (d.fis_year <= 2024) & d.group.isin(["solar", "storage", "wind", "gas"])]
    t = (d.groupby(["fis_year", "group"]).outcome.value_counts().unstack(fill_value=0))
    for col in ["synced", "cancelled", "inactive", "pending", "dropped_unlisted"]:
        if col not in t:
            t[col] = 0
    t["n"] = t.sum(axis=1)
    t["share_synced"] = (t.synced / t.n).round(3)
    t["share_exited"] = ((t.cancelled + t.dropped_unlisted) / t.n).round(3)
    t["share_inactive"] = (t.inactive / t.n).round(3)
    t["share_pending"] = (t.pending / t.n).round(3)
    return t.reset_index()


def exit_stage(proj, cohort):
    """For exited projects in the cohort: how far had they got at their last listing."""
    d = cohort[cohort.exited]
    rows = []
    for grp, x in [("all", d)] + list(d.groupby("group")):
        rows.append({"group": grp, "n_exited": len(x),
                     "share_fis_approved": round(x.fis_appr_last.notna().mean(), 3),
                     "share_ia_signed": round(x.ia_last.notna().mean(), 3),
                     "median_years_fis_to_exit": round(
                         ((x.cancel_date.fillna(x.last_seen) - x.fis_req).dt.days / 365.25).median(), 2)})
    return pd.DataFrame(rows)


def cod_slip(p, proj):
    """Projected COD in the first report after IA signing vs the actual sync date."""
    s = proj[proj.sync.notna()]
    at_ia = (p[p.ia_signed.notna() & (p.report_month >= p.ia_signed.dt.to_period("M").dt.to_timestamp())]
             .groupby("inr").first()[["proj_cod", "report_month"]])
    first = p.groupby("inr").first()[["proj_cod", "report_month"]]
    d = s.join(at_ia).join(first.add_suffix("_first"))
    d = d[d.proj_cod.notna() & (d.report_month >= pd.Timestamp("2019-01-01"))]
    d["slip_months_from_ia"] = (d.sync - d.proj_cod).dt.days / 30.44
    d["slip_months_from_first"] = (d.sync - d.proj_cod_first).dt.days / 30.44
    d["sync_year"] = d.sync.dt.year
    return d


def county_crowding(p, cohort):
    """MW of other listed, not-yet-synced projects in the same county in the month of FIS request.

    Uses only the report for that month, so it is known at the time of the FIS request.
    """
    live = p[p.sync.isna() | (p.sync > p.report_month)]
    live = live.assign(mw=live.mw.clip(lower=0))
    first_month = p.report_month.min()
    out = []
    for inr, r in cohort.iterrows():
        m = max(r.fis_req.to_period("M").to_timestamp(), first_month)
        x = live[(live.report_month == m) & (live.county == r.county) & (live.inr != inr)]
        out.append(float(x.mw.sum()))
    c = cohort.copy()
    c["county_queue_mw"] = out
    return c


def boot_diff(a, b, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    diffs = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(n)]
    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def main():
    p, c = load()
    proj, last_month = project_table(p, c)
    RES.mkdir(exist_ok=True)

    co = cohort_outcomes(proj)
    co.to_csv(RES / "cohort_outcomes.csv", index=False)

    cohort = proj[proj.fis_req.notna() & proj.fis_req.dt.year.between(*COHORT)
                  & proj.group.isin(["solar", "storage", "wind", "gas"])].copy()
    # projects already listed as synced or with FIS requested before the panel began are fine:
    # the cohort is defined by FIS request date, which is after the panel start (Dec 2018).
    es = exit_stage(proj, cohort)
    es.to_csv(RES / "exit_stage.csv", index=False)

    by_group = (cohort.groupby("group").outcome.value_counts(normalize=True).unstack(fill_value=0).round(3))
    by_group["n"] = cohort.groupby("group").size()
    by_group.reset_index().to_csv(RES / "cohort_2019_2021_by_group.csv", index=False)
    by_zone = (cohort.groupby("zone").outcome.value_counts(normalize=True).unstack(fill_value=0).round(3))
    by_zone["n"] = cohort.groupby("zone").size()
    by_zone.reset_index().to_csv(RES / "cohort_2019_2021_by_zone.csv", index=False)

    slip = cod_slip(p, proj)
    sl = slip.groupby("group").agg(n=("slip_months_from_ia", "size"),
                                   median_slip_from_ia=("slip_months_from_ia", "median"),
                                   median_slip_from_first=("slip_months_from_first", "median"),
                                   share_within_3m=("slip_months_from_ia", lambda s: (s.abs() <= 3).mean())).round(2)
    sl.reset_index().to_csv(RES / "cod_slip_by_group.csv", index=False)

    cc = county_crowding(p, cohort)
    cc["crowd_tercile"] = pd.qcut(cc.county_queue_mw.rank(method="first"), 3, labels=["low", "mid", "high"])
    cc["synced"] = (cc.outcome == "synced").astype(float)
    ct = cc.groupby("crowd_tercile", observed=True).agg(
        n=("synced", "size"), share_synced=("synced", "mean"),
        min_mw=("county_queue_mw", "min"), max_mw=("county_queue_mw", "max")).round(3)
    ct.reset_index().to_csv(RES / "crowding_terciles.csv", index=False)
    lo = cc[cc.crowd_tercile == "low"].synced.values
    hi = cc[cc.crowd_tercile == "high"].synced.values
    ci = boot_diff(hi, lo)

    exited = cohort.exited
    ss = slip[slip.group.isin(["solar", "storage"])].slip_months_from_ia
    ss_first = slip[slip.group.isin(["solar", "storage"])].slip_months_from_first
    ex_all = es[es.group == "all"].iloc[0]
    summary = {
        "latest_report_month": str(last_month.date()),
        "n_report_months": int(p.report_month.nunique()),
        "n_projects_in_panel": int(p.inr.nunique()),
        "cohort_years": list(COHORT),
        "cohort_n": int(len(cohort)),
        "cohort_share_synced": round(float((cohort.outcome == "synced").mean()), 3),
        "cohort_share_exited": round(float(exited.mean()), 3),
        "cohort_share_inactive": round(float((cohort.outcome == "inactive").mean()), 3),
        "cohort_share_pending": round(float((cohort.outcome == "pending").mean()), 3),
        "cohort_n_exited": int(exited.sum()),
        "exited_share_fis_approved": float(ex_all.share_fis_approved),
        "exited_share_ia_signed": float(ex_all.share_ia_signed),
        "exited_median_years_fis_to_exit": float(ex_all.median_years_fis_to_exit),
        "slip_n_synced": int(len(slip)),
        "slip_median_months_from_ia": round(float(slip.slip_months_from_ia.median()), 1),
        "slip_share_within_3m": round(float((slip.slip_months_from_ia.abs() <= 3).mean()), 3),
        "slip_share_late_over_6m": round(float((slip.slip_months_from_ia > 6).mean()), 3),
        "slip_ss_n": int(ss.size),
        "slip_ss_median_months_from_ia": round(float(ss.median()), 1),
        "slip_ss_median_months_from_first": round(float(ss_first.median()), 1),
        "slip_ss_share_late_over_6m": round(float((ss > 6).mean()), 3),
        "crowd_low_share_synced": round(float(lo.mean()), 3),
        "crowd_high_share_synced": round(float(hi.mean()), 3),
        "crowd_diff_high_minus_low": round(float(hi.mean() - lo.mean()), 3),
        "crowd_diff_ci95": [round(ci[0], 3), round(ci[1], 3)],
    }
    (RES / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print(co.to_string())
    print(es.to_string())
    print(sl.to_string())
    print(ct.to_string())
    print(by_zone.to_string())


if __name__ == "__main__":
    main()
