"""
analysis.py
-----------
Step 2 of the Nevis brief: segment the latest-year RIA universe by AUM and,
within each segment, rank firms on (a) AUM growth, (b) AUM per advisor and
(c) AUM growth vs advisor-headcount growth.

All thresholds are named constants so a reviewer can change them in one place.
"""
from __future__ import annotations

import pandas as pd

from adv_parser import SEGMENT_LABELS, assign_segment, growth_table

# A firm must manage at least this much at the START of a window to be ranked on growth.
# Without it, a $2M firm that grows to $40M (+1,900%) tops every list - true but useless.
MIN_START_AUM = 100e6
# Minimum advisors at the start of a window for the staffing-gap ranking (avoids 1 -> 1 noise).
MIN_START_ADVISORS = 3
# Minimum advisors today for the AUM-per-advisor ranking (avoids one-person shells).
MIN_ADVISORS_CAPACITY = 3
# "Wealth manager" = at least half of AUM comes from individuals + high-net-worth individuals.
WEALTH_SHARE = 0.5
# AUM growing faster than this per year (i.e. more than doubling every year) is almost never
# organic: it is an acquisition, a team lift-out, or a change in what the firm reports.
# Such firms are flagged and listed separately rather than silently mixed into the rankings.
INORGANIC_CAGR = 1.0
# More than this many clients per advisor is not a human advice model - it is a platform
# (robo-adviser, TAMP, SMA/model-portfolio sponsor). A typical wealth-manager median is ~64.
PLATFORM_CLIENTS_PER_ADVISOR = 500

HORIZONS = (1, 3, 5)


def latest_universe(panel: pd.DataFrame, latest: int) -> pd.DataFrame:
    g = growth_table(panel, latest, HORIZONS)
    g["segment"] = assign_segment(g["aum"])
    g["is_platform"] = g["clients_per_advisor"] > PLATFORM_CLIENTS_PER_ADVISOR
    # Nevis's market: advice-led firms serving individuals / HNW, with at least one advisor today.
    g["is_wealth_manager"] = ((g["individual_aum_share"] >= WEALTH_SHARE)
                              & ~g["is_platform"] & (g["n_advisors"] >= 1))
    for h in HORIZONS:
        g[f"inorganic_{h}y"] = g[f"aum_cagr_{h}y"] > INORGANIC_CAGR
    return g


def segment_counts(u: pd.DataFrame) -> pd.DataFrame:
    t = u.groupby("segment", observed=False).agg(
        firms=("sec_number", "count"),
        wealth_managers=("is_wealth_manager", "sum"),
        total_aum_bn=("aum", lambda s: s.sum() / 1e9),
        median_aum_mn=("aum", lambda s: s.median() / 1e6),
        median_advisors=("n_advisors", "median"),
        median_clients=("n_clients", "median"),
    )
    t["share_of_firms"] = t["firms"] / t["firms"].sum()
    t["share_of_aum"] = t["total_aum_bn"] / t["total_aum_bn"].sum()
    return t


SHOW = ["sec_number", "firm_name", "city", "state", "aum", "n_advisors"]


def fastest_growing(u: pd.DataFrame, h: int, n: int = 5, organic_only: bool = True) -> pd.DataFrame:
    """Top-n firms per segment by AUM CAGR over h years (start AUM >= MIN_START_AUM).
    organic_only=True drops firms flagged as inorganic (CAGR > INORGANIC_CAGR)."""
    elig = u[(u[f"aum_start_{h}y"] >= MIN_START_AUM) & u[f"aum_cagr_{h}y"].notna()]
    if organic_only:
        elig = elig[~elig[f"inorganic_{h}y"]]
    cols = SHOW + [f"aum_start_{h}y", f"aum_cagr_{h}y"]
    return (elig.sort_values(f"aum_cagr_{h}y", ascending=False)
                .groupby("segment", observed=True).head(n)
                .sort_values(["segment", f"aum_cagr_{h}y"], ascending=[True, False])[["segment"] + cols])


def highest_aum_per_advisor(u: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    elig = u[u["n_advisors"] >= MIN_ADVISORS_CAPACITY]
    cols = SHOW + ["aum_per_advisor", "clients_per_advisor", "individual_aum_share"]
    return (elig.sort_values("aum_per_advisor", ascending=False)
                .groupby("segment", observed=True).head(n)
                .sort_values(["segment", "aum_per_advisor"], ascending=[True, False])[["segment"] + cols])


def understaffed(u: pd.DataFrame, h: int, n: int = 5) -> pd.DataFrame:
    """Firms where AUM grew faster than advisor headcount, ranked by the gap
    (= growth in AUM per advisor). Requires real growth (AUM up) and a minimum team."""
    elig = u[(u[f"aum_start_{h}y"] >= MIN_START_AUM)
             & (u[f"advisors_start_{h}y"] >= MIN_START_ADVISORS)
             & (u["n_advisors"] >= MIN_START_ADVISORS)          # still a real team today
             & (u[f"aum_growth_{h}y"] > 0)
             & ~u[f"inorganic_{h}y"]
             & u[f"staffing_gap_{h}y"].notna()]
    cols = SHOW + [f"advisors_start_{h}y", f"aum_growth_{h}y", f"advisor_growth_{h}y", f"staffing_gap_{h}y"]
    return (elig.sort_values(f"staffing_gap_{h}y", ascending=False)
                .groupby("segment", observed=True).head(n)
                .sort_values(["segment", f"staffing_gap_{h}y"], ascending=[True, False])[["segment"] + cols])


def segment_growth_summary(u: pd.DataFrame) -> pd.DataFrame:
    """Per segment and horizon: median AUM CAGR, median advisor CAGR, and the share of
    growing firms whose AUM outpaced headcount."""
    rows = []
    for seg in SEGMENT_LABELS:
        s = u[u["segment"] == seg]
        for h in HORIZONS:
            e = s[(s[f"aum_start_{h}y"] >= MIN_START_AUM) & (s[f"advisors_start_{h}y"] > 0)
                  & (s["n_advisors"] > 0) & ~s[f"inorganic_{h}y"]]
            adv_cagr = (e[f"advisor_growth_{h}y"] + 1) ** (1 / h) - 1
            grew = e[e[f"aum_growth_{h}y"] > 0]
            rows.append({
                "segment": seg, "horizon": f"{h}y", "firms_eligible": len(e),
                "median_aum_cagr": e[f"aum_cagr_{h}y"].median(),
                "median_advisor_cagr": adv_cagr.median(),
                "pct_aum_outgrew_advisors": (grew[f"staffing_gap_{h}y"] > 0).mean(),
            })
    return pd.DataFrame(rows)
