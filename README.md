# Nevis take-home: SEC Form ADV analysis of US RIAs (2021–2026)

**Notebook:** [`nevis_ria_analysis.ipynb`](nevis_ria_analysis.ipynb), already executed, so all charts, tables and commentary display on GitHub. A static copy is in [`nevis_ria_analysis.html`](nevis_ria_analysis.html).
[Open in Colab](https://colab.research.google.com/github/mernarayes-spec/nevis-ria-analysis/blob/main/nevis_ria_analysis.ipynb)

## What's here
| Path | What it is |
|---|---|
| `nevis_ria_analysis.ipynb` | Main deliverable: data build, Step 2 analysis, commentary, limitations, AI usage |
| `src/adv_parser.py` | Parses the six SEC snapshots (3 file formats, 2 column layouts) into a clean firm × year table |
| `src/analysis.py` | Segmenting, growth / capacity / staffing-gap rankings; all thresholds are named constants |
| `outputs/ria_firm_year_panel.csv.gz` | **Step 1 table:** every RIA × year (2021–2026) with all requested fields (95,618 rows) |
| `outputs/ria_latest_with_growth.csv` | 2026 firms with AUM segment, flags and 1/3/5-year growth metrics |

## Run it
**Colab:** click the badge above, then *Runtime → Run all*.
**Locally:** `pip install -r requirements.txt`, then open the notebook.

The notebook works in two modes:
- **Quick (default from GitHub):** loads the parsed table from `outputs/` and runs the full analysis in seconds.
- **Full rebuild:** if the six raw SEC files are in `data/raw/`, it re-parses them from scratch (~1–2 min). Both modes give identical results.

## Raw data (for a full rebuild)
The raw SEC files total ~65 MB, which is over GitHub's web-upload limit, so they aren't in the repo.

**Source:** SEC, [Information About Registered Investment Advisers and Exempt Reporting Advisers](https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers), under the *Registered Investment Advisers* section. I used one December snapshot per year so that 1-, 3- and 5-year comparisons are like-for-like.

| Year | SEC file name | Snapshot | What's inside |
|---|---|---|---|
| 2021 | `ia120121.zip` | Dec 1, 2021 | CSV |
| 2022 | `ia120122.zip` | Dec 1, 2022 | Excel |
| 2023 | `ia120623.xlsx` | Dec 6, 2023 | Excel |
| 2024 | `ia120224.xlsx` | Dec 2, 2024 | Excel |
| 2025 | `ia122025.zip` | Dec 2025 | CSV |
| 2026 | `ia120126.zip` | Dec 1, 2026 | CSV |

Download each file and save it **unchanged, with the SEC's file name**, into a folder `data/raw/`. Don't unzip or rename anything; the parser reads the zips directly. The mix of CSV/Excel and zipped/unzipped is how the SEC publishes them, and handling it is part of `src/adv_parser.py`.
