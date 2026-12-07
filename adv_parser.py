"""
adv_parser.py
-------------
Parse SEC Form ADV bulk data ("Information About Registered Investment Advisers")
into a clean, analysis-ready table at the RIA-firm x year level.

Source: https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers
Column headings in the SEC files refer to Form ADV Part 1A items (e.g. "5F(2)(c)").

The SEC has published these snapshots in three different layouts over 2021-2026
(CSV in a zip, XLSX in a zip, bare XLSX, and a newer "FIRM_ROSTER" CSV with 448 columns),
with numbers stored either as numbers or as text like "1,366,197,795.00" and dates in
several formats. Everything below exists to normalise those differences.
"""

from __future__ import annotations

import io
import os
import re
import zipfile

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# 1. Which snapshots we use
# ---------------------------------------------------------------------------
# One early-December snapshot per year keeps every comparison apples-to-apples:
#   1-year growth = 2025 -> 2026,  3-year = 2023 -> 2026,  5-year = 2021 -> 2026
# Files downloaded unchanged from the SEC page above and stored in data/raw/.
RAW_FILES = {
    2021: "ia120121.zip",   # CSV inside a zip, 262 columns
    2022: "ia120122.zip",   # XLSX inside a zip, 262 columns
    2023: "ia120623.xlsx",  # bare XLSX, 448 columns (Form ADV columns expanded in 2023)
    2024: "ia120224.xlsx",  # bare XLSX
    2025: "ia122025.zip",   # new "FIRM_ROSTER" CSV inside a zip
    2026: "ia120126.zip",   # new "FIRM_ROSTER" CSV inside a zip
}

# Client-type rows in Form ADV Item 5.D. (letter -> description).
# For each type, "(1)" = number of clients, "(2)" = "Fewer than 5 clients" tick box,
# "(3)" = regulatory AUM attributable to that client type.
CLIENT_TYPES = {
    "a": "individuals (non-HNW)",
    "b": "high net worth individuals",
    "c": "banking or thrift institutions",
    "d": "investment companies",
    "e": "business development companies",
    "f": "pooled investment vehicles",
    "g": "pension and profit sharing plans",
    "h": "charitable organizations",
    "i": "state or municipal government entities",
    "j": "other investment advisers",
    "k": "insurance companies",
    "l": "sovereign wealth funds",
    "m": "corporations or other businesses",
    "n": "other",
}
# A tick in "Fewer than 5 clients" means 1-4 clients; we impute the midpoint.
FEWER_THAN_5_IMPUTE = 2

SOCIAL_DOMAINS = (
    "facebook.com", "linkedin.com", "twitter.com", "x.com", "youtube.com",
    "instagram.com", "tiktok.com", "vimeo.com", "medium.com", "threads.net",
    "pinterest.com",
)


# ---------------------------------------------------------------------------
# 2. Loading (handles CSV vs XLSX, zipped or not, UTF-8 vs Latin-1)
# ---------------------------------------------------------------------------
def load_raw(raw_dir: str, year: int) -> pd.DataFrame:
    """Load one snapshot with every column as text (we clean types ourselves)."""
    path = os.path.join(raw_dir, RAW_FILES[year])
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith((".csv", ".xlsx")))
            return _read_table(member, zf.read(member))
    with open(path, "rb") as fh:
        return _read_table(path, fh.read())


def _read_table(name: str, payload: bytes) -> pd.DataFrame:
    if name.lower().endswith(".xlsx"):
        return pd.read_excel(io.BytesIO(payload), dtype=str)
    for enc in ("utf-8", "latin-1"):  # older SEC CSVs are not UTF-8
        try:
            return pd.read_csv(io.BytesIO(payload), dtype=str, encoding=enc, low_memory=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode {name}")


# ---------------------------------------------------------------------------
# 3. Low-level cleaning helpers
# ---------------------------------------------------------------------------
def to_number(s: pd.Series) -> pd.Series:
    """'1,366,197,795.00' / '$5' / ' 12 ' / NaN  ->  float."""
    cleaned = (
        s.astype("string")
        .str.replace(r"[,\$\s]", "", regex=True)
        .replace({"": pd.NA})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def clean_website(url: object) -> str | None:
    """Normalise to 'www.example.com' (the format Nevis's brief uses)."""
    if not isinstance(url, str) or not url.strip():
        return None
    u = url.strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = u.split("/")[0].split("?")[0].strip(".")
    if not u or "." not in u:
        return None
    if not u.startswith("www."):
        u = "www." + u
    return u


def is_social(url: object) -> bool:
    if not isinstance(url, str):  # missing websites come through as NaN
        return False
    return any(url.endswith(d) or f".{d}" in url for d in SOCIAL_DOMAINS)


# ---------------------------------------------------------------------------
# 4. One snapshot -> clean firm-level table
# ---------------------------------------------------------------------------
def build_snapshot(raw: pd.DataFrame, snapshot_year: int) -> pd.DataFrame:
    col = lambda name: raw[name] if name in raw.columns else pd.Series(pd.NA, index=raw.index)

    out = pd.DataFrame(index=raw.index)
    out["sec_number"] = col("SEC#").astype("string").str.strip()
    out["crd_number"] = col("Organization CRD#").astype("string").str.strip()
    out["firm_name"] = col("Primary Business Name").astype("string").str.strip()
    out["legal_name"] = col("Legal Name").astype("string").str.strip()

    web = col("Website Address").map(clean_website)
    out["website"] = web
    out["website_is_social"] = web.map(is_social)

    out["city"] = col("Main Office City").astype("string").str.strip().str.title()
    out["state"] = col("Main Office State").astype("string").str.strip().str.upper()
    out["country"] = col("Main Office Country").astype("string").str.strip()

    # Item 5.F(2): regulatory AUM (c = total) and number of accounts (f = total)
    out["aum"] = to_number(col("5F(2)(c)"))
    out["n_accounts"] = to_number(col("5F(2)(f)"))

    # Item 5.A / 5.B(1): headcount
    out["n_employees"] = to_number(col("5A"))
    out["n_advisors"] = to_number(col("5B(1)"))  # employees performing investment advisory functions

    # Item 5.D: clients by type
    n_clients = pd.Series(0.0, index=raw.index)
    any_client_data = pd.Series(False, index=raw.index)
    for letter in CLIENT_TYPES:
        count = to_number(col(f"5D({letter})(1)"))
        fewer5 = col(f"5D({letter})(2)").astype("string").str.contains("Fewer", case=False, na=False)
        filled = count.fillna(0) + np.where(count.isna() & fewer5, FEWER_THAN_5_IMPUTE, 0)
        n_clients += filled
        any_client_data |= count.notna() | fewer5
    out["n_clients"] = n_clients.where(any_client_data)

    # Wealth-management mix: share of AUM from individuals + high-net-worth individuals
    indiv_aum = to_number(col("5D(a)(3)")).fillna(0) + to_number(col("5D(b)(3)")).fillna(0)
    out["aum_individuals"] = indiv_aum
    out["individual_aum_share"] = np.where(out["aum"] > 0, indiv_aum / out["aum"], np.nan)

    # Succession / acquisition flag (Item 4A only exists in the 448-column files, 2023+)
    out["succession_flag"] = col("4A").astype("string").str.strip().str.upper().eq("Y")

    out["filing_date"] = pd.to_datetime(col("Latest ADV Filing Date"), format="mixed", errors="coerce")
    out["filing_year"] = out["filing_date"].dt.year
    out["snapshot_year"] = snapshot_year

    # Derived ratios (left blank, not infinite, when the denominator is 0/missing)
    out["avg_aum_per_client"] = _safe_div(out["aum"], out["n_clients"])
    out["aum_per_advisor"] = _safe_div(out["aum"], out["n_advisors"])
    out["clients_per_advisor"] = _safe_div(out["n_clients"], out["n_advisors"])

    out = out[out["sec_number"].notna() & out["sec_number"].str.startswith("801-")]
    return out.reset_index(drop=True)


def _safe_div(num: pd.Series, den: pd.Series) -> pd.Series:
    den = den.where(den > 0)
    return num / den


# ---------------------------------------------------------------------------
# 5. All snapshots -> one long panel
# ---------------------------------------------------------------------------
def build_panel(raw_dir: str, years=RAW_FILES.keys()) -> pd.DataFrame:
    frames = []
    for y in years:
        snap = build_snapshot(load_raw(raw_dir, y), y)
        # A handful of SEC numbers can appear twice in a snapshot; keep the most recent filing.
        snap = snap.sort_values("filing_date").drop_duplicates("sec_number", keep="last")
        frames.append(snap)
    panel = pd.concat(frames, ignore_index=True)
    return _best_website(panel)


GENERIC_NAME_WORDS = {
    "wealth", "advisors", "advisers", "advisory", "management", "capital", "partners", "group",
    "financial", "investment", "investments", "services", "planning", "asset", "assets", "global",
    "private", "company", "corporation", "holdings", "the", "and", "trust", "fund", "funds",
}


def root_domain(url: str) -> str:
    """'www.retirementservices.creativeplanning.com' -> 'www.creativeplanning.com'."""
    parts = url.removeprefix("www.").split(".")
    keep = 3 if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net") and len(parts[-1]) == 2 else 2
    return "www." + ".".join(parts[-keep:])


def _name_tokens(name: object) -> set[str]:
    if not isinstance(name, str):
        return set()
    words = re.findall(r"[a-z]+", name.lower())
    return {w for w in words if len(w) >= 4 and w not in GENERIC_NAME_WORDS}


def _best_website(panel: pd.DataFrame) -> pd.DataFrame:
    """Choose one website per firm.

    The SEC bulk file keeps only ONE of the websites a firm lists, and it is often a social
    profile (Beacon Pointe -> pinterest.com) or an acquired firm's old site (Mariner ->
    mistercarwash.marinerwealthadvisors.com). Across all six snapshots, for each firm:
      1. ignore social-media links,
      2. trim to the main domain (www.example.com, the format used in the brief),
      3. prefer a domain that contains a distinctive word from the firm's name,
      4. then prefer the most recent one.
    If a firm only ever listed social links, keep the social link and flag it."""
    panel["website_raw"] = panel["website"]
    cand = panel.loc[panel["website"].notna() & ~panel["website_is_social"],
                     ["sec_number", "snapshot_year", "website", "firm_name"]].copy()
    cand["domain"] = cand["website"].map(root_domain)
    latest_name = panel.sort_values("snapshot_year").groupby("sec_number")["firm_name"].last()
    tokens = cand["sec_number"].map(latest_name).map(_name_tokens)
    cand["name_match"] = [any(t in d for t in tk) for d, tk in zip(cand["domain"], tokens)]
    best = (cand.sort_values(["name_match", "snapshot_year"])
                .groupby("sec_number")["domain"].last())
    panel["website"] = panel["sec_number"].map(best).fillna(panel["website"])
    panel["website_is_social"] = panel["website"].map(is_social)
    return panel


# ---------------------------------------------------------------------------
# 6. Segments and growth metrics
# ---------------------------------------------------------------------------
SEGMENT_BINS = [0, 1e9, 10e9, 50e9, np.inf]
SEGMENT_LABELS = ["Under $1B", "$1B–10B", "$10B–50B", "Over $50B"]  # one "$" each: two would render as math


def assign_segment(aum: pd.Series) -> pd.Series:
    return pd.cut(aum, bins=SEGMENT_BINS, labels=SEGMENT_LABELS, right=False)


def growth_table(panel: pd.DataFrame, latest: int, horizons=(1, 3, 5)) -> pd.DataFrame:
    """One row per firm in the latest snapshot, with AUM and advisor growth over each horizon.

    total growth  = end / start - 1
    CAGR          = (end / start) ** (1 / years) - 1
    staffing gap  = AUM growth multiple / advisor growth multiple - 1
                    (= growth in AUM per advisor; > 0 means AUM outgrew headcount)
    """
    aum = panel.pivot_table(index="sec_number", columns="snapshot_year", values="aum", aggfunc="first")
    adv = panel.pivot_table(index="sec_number", columns="snapshot_year", values="n_advisors", aggfunc="first")

    base = panel[panel["snapshot_year"] == latest].set_index("sec_number")
    out = base.copy()
    for h in horizons:
        start = latest - h
        if start not in aum.columns:
            continue
        a0, a1 = aum[start].reindex(out.index), aum[latest].reindex(out.index)
        d0, d1 = adv[start].reindex(out.index), adv[latest].reindex(out.index)
        a_mult = (a1 / a0.where(a0 > 0))
        d_mult = (d1 / d0.where(d0 > 0))
        out[f"aum_start_{h}y"] = a0
        out[f"aum_growth_{h}y"] = a_mult - 1
        out[f"aum_cagr_{h}y"] = a_mult ** (1 / h) - 1
        out[f"advisors_start_{h}y"] = d0
        out[f"advisor_growth_{h}y"] = d_mult - 1
        out[f"staffing_gap_{h}y"] = a_mult / d_mult - 1
    return out.reset_index()
