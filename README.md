# Nevis take-home: SEC Form ADV analysis of US RIAs (2021–2026)

**Notebook:** [`nevis_ria_analysis.ipynb`](nevis_ria_analysis.ipynb), executed with all outputs. A static copy is in [`nevis_ria_analysis.html`](nevis_ria_analysis.html).
[Open in Colab](https://colab.research.google.com/github/mernarayes-spec/nevis-ria-analysis/blob/main/nevis_ria_analysis.ipynb)

## What's here
| Path | What it is |
|---|---|
| `nevis_ria_analysis.ipynb` | Main deliverable: data build, Step 2 analysis, commentary, limitations, AI usage |
| `src/adv_parser.py` | Parses the six SEC snapshots (3 file formats, 2 column layouts) into a clean firm × year table |
| `src/analysis.py` | Segmenting, growth / capacity / staffing-gap rankings; all thresholds are named constants |
| `data/raw/` | Unmodified SEC files, one December snapshot per year ([source](https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers)) |
| `outputs/ria_firm_year_panel.csv.gz` | **Step 1 table:** every RIA × year with all requested fields |
| `outputs/ria_latest_with_growth.csv` | 2026 firms with segment, flags and 1/3/5-year growth metrics |

## Run it
**Colab:** click the badge above, then *Runtime → Run all*. The first cell clones this repo, including the data.

**Locally:**
```bash
pip install -r requirements.txt
jupyter notebook nevis_ria_analysis.ipynb
```
A full run takes about 1–2 minutes, mostly reading the Excel files.
