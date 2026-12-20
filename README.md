# ercot-queue-check

How often do Texas generation projects that ask ERCOT for a full interconnection study actually get built, how far did they get before the ones that quit quit, and how late are the ones that make it? This repo answers that from 96 monthly ERCOT Generation Interconnection Status (GIS) reports, December 2018 to November 2026.

It is an independent side project built around the problem [Astro](https://www.ycombinator.com/companies/astro) works on. It is not affiliated with Astro and uses public data only.

## What Astro does

Astro (YC W25, New York City) describes itself on its YC page as an AI energy developer. It finds land, secures grid connection agreements, and sells development-ready projects to larger energy companies, and its launch post says most projects fail because developers learn grid connection costs too late. Its current site, [astroenergyco.com](https://www.astroenergyco.com/), says it develops large-scale solar and battery storage projects in Texas, with a team that has ERCOT market experience.

Sources are the [YC company page](https://www.ycombinator.com/companies/astro) and [astroenergyco.com](https://www.astroenergyco.com/).

## The problem

A developer who sells "development-ready" projects is really selling a probability. The buyer wants to know how likely a project at this stage is to reach operation, and how much the schedule tends to move after the interconnection agreement is signed. ERCOT publishes every large project's milestones each month, but only as a single snapshot per month. Projects that cancel drop off the list, and projects that go commercial drop off too. So the base rates are not visible in any one report. You have to stack the reports.

## What I built

A Python pipeline in `src/`.

1. `fetch.py` downloads every GIS report listed on ERCOT's public MIS page for report type 15933 (102 files, no login). It writes `results/fetch_manifest.json` with the sha256 of every file.
2. `parse.py` reads the Large Gen project details sheet, the cancellation sheet, and the inactive sheet from each report into one panel. When ERCOT posted a corrected file for a month, the correction wins. The 1-1-1900 placeholder dates are treated as blank.
3. `analyze.py` turns the panel into one row per project and labels its outcome.
   - **synced** means a report showed an "Approved for Synchronization" date on or before that report's month.
   - **cancelled** means it appeared on any monthly cancellation list (or, rarely, vanished from the list without a sync date).
   - **inactive** means it is on the inactive list in the November 2026 report. ERCOT inactive projects can come back.
   - **pending** means it is still listed in November 2026 with no sync date.
4. It then writes the tables listed below. The cohort is every solar, storage, wind, and gas project whose full interconnection study (FIS) was requested in 2019, 2020, or 2021, which gives each one at least about five years to resolve.

## How to run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh        # download (about 51 MB, gitignored), parse, analyze, tests
.venv/bin/python -m pytest -q tests     # tests only, no network needed
```

## Results

### Headline numbers

| key | value | what it means |
|---|---|---|
| n_report_months | 96 | monthly GIS reports stacked |
| n_projects_in_panel | 3272 | distinct project IDs (INR) seen |
| cohort_n | 736 | projects with FIS requested 2019 to 2021 |
| cohort_share_synced | 0.303 | share synced by November 2026 |
| cohort_share_exited | 0.417 | share cancelled |
| cohort_share_inactive | 0.046 | share inactive now |
| cohort_share_pending | 0.234 | share still pending after 5 to 7 years |
| exited_share_ia_signed | 0.143 | share of cancelled projects that had already signed an interconnection agreement |
| exited_share_fis_approved | 0.254 | share of cancelled projects whose study was already approved |
| exited_median_years_fis_to_exit | 2.88 | median years from FIS request to cancellation |
| slip_ss_n | 333 | solar and storage projects that synced and had a report after IA signing (2019 on) |
| slip_ss_median_months_from_ia | 6.4 | median months the sync date landed after the COD projected in the first report after IA signing |
| slip_ss_median_months_from_first | 16.2 | same, against the COD in the project's first report |
| slip_ss_share_late_over_6m | 0.514 | share of those 333 more than 6 months late versus the post-IA COD |
| crowd_diff_high_minus_low | 0.038 | synced share in the most crowded county tercile minus the least crowded |
| crowd_diff_ci95 | [-0.044, 0.123] | bootstrap 95% interval for that difference |

### What the numbers say

- **About 3 in 10 made it.** Of the 736 projects that asked for a full study in 2019 to 2021, 30.3% had synced by November 2026. 41.7% cancelled and 23.4% are still in the queue. Solar was 27.6% synced and storage 30.6% (`results/cohort_2019_2021_by_group.csv`).
- **Most quitters quit early, but not all.** 25.4% of the cancelled projects had an approved study and 14.3% had already signed an interconnection agreement before they cancelled. The median cancellation came 2.88 years after the study request (`results/exit_stage.csv`). A signed IA is a strong signal but not a guarantee.
- **The post-IA COD is optimistic.** For 333 solar and storage projects that synced, the actual sync date came a median 6.4 months after the COD they reported right after signing the IA, and 51.4% were more than 6 months late. Against their first reported COD the median was 16.2 months late (`results/cod_slip_by_group.csv`). Gas and wind were much closer to their stated dates.
- **County crowding at study request did not separate winners.** Projects in the most crowded third of counties (1,294 MW or more already queued) synced at 33.9%, against 30.1% in the least crowded third. The 95% interval on the difference runs from -4.4 to +12.3 points, so this simple feature does not predict outcome (`results/crowding_terciles.csv`).
- **Zones differ.** Coastal and Houston cohort projects cancelled at 56% and 55%, against 34% in North (`results/cohort_2019_2021_by_zone.csv`). Panhandle has only 27 projects.

### Output files

| File | What |
|---|---|
| `results/summary.json` | headline numbers above, written by `analyze.py` |
| `results/cohort_outcomes.csv` | outcomes by FIS request year (2019 to 2024) and technology |
| `results/cohort_2019_2021_by_group.csv` | 2019 to 2021 cohort outcome shares by technology |
| `results/cohort_2019_2021_by_zone.csv` | same, by ERCOT CDR zone |
| `results/exit_stage.csv` | how far cancelled projects got before cancelling |
| `results/cod_slip_by_group.csv` | COD slip for projects that synced |
| `results/crowding_terciles.csv` | synced share by county queue crowding tercile |
| `results/fetch_manifest.json` | every source file with its sha256 |

## How it could plug in

A developer selling Texas projects could use these base rates to price a project by stage. The pipeline updates each month when ERCOT posts a new report, and the same panel can be cut by county, POI, or interconnecting entity. The obvious next feature to test is POI-level history (how many earlier projects at the same substation synced), which the panel already has.

## Limits

- The GIS report covers large generation only and lists a project only while it is active. A project that cancels and is not on that month's cancellation list shows up as "dropped_unlisted" (a handful of cases).
- "Synced" is ERCOT's approval for synchronization, not full commercial operation. A few synced projects may never reach full output.
- Cancellation has many causes besides interconnection cost (offtake, financing, permitting, land). The reports do not say which.
- COD slip uses the first report on or after the IA month. Projects that signed their IA before December 2018 are left out of the slip numbers.
- Crowding is total MW of other not-yet-synced projects in the same county in the month of the FIS request. It ignores which substation or line they use.
- Raw ERCOT files are not committed. `run.sh` downloads them again, and ERCOT may revise past reports.

## License

MIT for the code. The data comes from ERCOT's public Market Information System. Only aggregate tables are committed here.
