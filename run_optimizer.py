"""
run_optimizer.py — AAS Route Optimizer CLI Entry Point
=======================================================
Loads sample_jobs.csv, runs the nearest-neighbor + 2-opt optimizer,
and prints a formatted report with an ASCII route visualization.

Usage:
    python run_optimizer.py
"""

import os
import pandas as pd

from config import HOME_BASE, AVG_SPEED_MPH, FUEL_COST_PER_MILE, REVENUE_PER_HOUR_BASELINE
from optimizer import optimize_route, build_distance_matrix, haversine

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "data", "sample_jobs.csv")


# ---------------------------------------------------------------------------
# ASCII helpers
# ---------------------------------------------------------------------------

def _divider(char: str = "-", width: int = 62) -> str:
    return char * width


def _ascii_route(ordered_route: list[dict]) -> str:
    """
    Render a simple numbered-stop ASCII visualization.

    Example:
        [0] HOME BASE: Suwanee, GA 30517
         |
        [1] Duluth Client G  (Duluth)
         |
        [2] ...
    """
    lines = []
    for i, stop in enumerate(ordered_route):
        prefix = f"[{i}]"
        label = stop["name"]
        if i == 0 or i == len(ordered_route) - 1:
            tag = "  <<< HOME BASE"
        else:
            tag = ""
        lines.append(f"  {prefix:>4}  {label}{tag}")
        if i < len(ordered_route) - 1:
            lines.append("         |")
    return "\n".join(lines)


def _ascii_naive_route(jobs_df: pd.DataFrame, home_base: dict) -> str:
    """Render naive (CSV order) route for comparison."""
    stops = [home_base["name"]] + list(jobs_df["name"]) + [home_base["name"]]
    lines = []
    for i, name in enumerate(stops):
        tag = "  <<< HOME BASE" if (i == 0 or i == len(stops) - 1) else ""
        lines.append(f"  [{i:>2}]  {name}{tag}")
        if i < len(stops) - 1:
            lines.append("         |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print(_divider("="))
    print("  AAS ROUTE OPTIMIZER — All Around Services ATL")
    print("  Nearest-Neighbor + 2-Opt Vehicle Routing")
    print(_divider("="))
    print()

    # Load jobs
    jobs_df = pd.read_csv(DATA_PATH)
    print(f"  Loaded {len(jobs_df)} jobs from: data/sample_jobs.csv")
    print(f"  Home base: {HOME_BASE['name']}  ({HOME_BASE['lat']}, {HOME_BASE['lng']})")
    print()

    # Show job list
    print(_divider())
    print("  JOB LIST")
    print(_divider())
    print(f"  {'#':<4} {'Name':<26} {'Service':<20} {'Est. Min':>8}  {'Revenue':>8}")
    print(f"  {'-'*4} {'-'*26} {'-'*20} {'-'*8}  {'-'*8}")
    for _, row in jobs_df.iterrows():
        print(
            f"  {int(row['job_id']):<4} {row['name']:<26} {row['service']:<20}"
            f" {int(row['est_minutes']):>8}  ${float(row['revenue']):>7.2f}"
        )
    total_rev = jobs_df["revenue"].sum()
    total_min = jobs_df["est_minutes"].sum()
    print(f"  {'':4} {'TOTAL':<26} {'':20} {int(total_min):>8}  ${total_rev:>7.2f}")
    print()

    # Run optimizer
    result = optimize_route(jobs_df, HOME_BASE)

    # ---------------------------------------------------------------------------
    # NAIVE ROUTE
    # ---------------------------------------------------------------------------
    print(_divider("="))
    print("  NAIVE ROUTE  (CSV order — no optimization)")
    print(_divider("="))
    print(_ascii_naive_route(jobs_df, HOME_BASE))
    print()
    print(f"  Total distance  : {result['naive_distance_miles']:>7.2f} miles")
    print(f"  Drive time      : {result['naive_drive_time_hrs']:>7.2f} hrs  "
          f"(@ {AVG_SPEED_MPH} mph suburban avg)")
    print(f"  Rev / man-hour  : ${result['revenue_per_manhour_naive']:>6.2f}")
    print()

    # ---------------------------------------------------------------------------
    # OPTIMIZED ROUTE
    # ---------------------------------------------------------------------------
    print(_divider("="))
    print("  OPTIMIZED ROUTE  (Nearest-Neighbor + 2-Opt)")
    print(_divider("="))
    print(_ascii_route(result["ordered_route"]))
    print()
    print(f"  Total distance  : {result['total_distance_miles']:>7.2f} miles")
    print(f"  Drive time      : {result['total_drive_time_hrs']:>7.2f} hrs  "
          f"(@ {AVG_SPEED_MPH} mph suburban avg)")
    print(f"  Rev / man-hour  : ${result['revenue_per_manhour']:>6.2f}")
    print()

    # ---------------------------------------------------------------------------
    # SAVINGS SUMMARY
    # ---------------------------------------------------------------------------
    print(_divider("="))
    print("  SAVINGS SUMMARY")
    print(_divider("="))

    saved_miles = result["distance_saved_miles"]
    saved_hrs = result["naive_drive_time_hrs"] - result["total_drive_time_hrs"]
    saved_hrs_min = int(saved_hrs * 60)
    fuel_saved = result["fuel_cost_saved"]
    rev_hr_improvement = result["revenue_per_manhour_improvement"]
    pct_improvement = (
        (rev_hr_improvement / result["revenue_per_manhour_naive"]) * 100
        if result["revenue_per_manhour_naive"] > 0 else 0.0
    )
    baseline_gap = result["revenue_per_manhour"] - REVENUE_PER_HOUR_BASELINE

    print(f"  Miles saved          : {saved_miles:>7.2f} miles")
    print(f"  Drive time saved     : {saved_hrs:>7.2f} hrs  ({saved_hrs_min} minutes)")
    print(f"  Fuel cost saved      : ${fuel_saved:>6.2f}  (@ ${FUEL_COST_PER_MILE}/mile loaded truck)")
    print()
    print(f"  Rev/man-hr — naive   : ${result['revenue_per_manhour_naive']:>6.2f}")
    print(f"  Rev/man-hr — optimized: ${result['revenue_per_manhour']:>6.2f}")
    print(f"  Improvement          : +${rev_hr_improvement:>5.2f}/hr  ({pct_improvement:+.1f}%)")
    print()
    print(f"  AAS baseline target  : ${REVENUE_PER_HOUR_BASELINE:.2f}/hr")
    if baseline_gap >= 0:
        print(f"  Vs. baseline target  : +${baseline_gap:.2f}/hr ABOVE target")
    else:
        print(f"  Vs. baseline target  : ${baseline_gap:.2f}/hr below target")
    print()
    print(_divider("="))
    print("  Routing complete. Cluster geographically close jobs")
    print("  together on the same day to compound these savings.")
    print(_divider("="))


if __name__ == "__main__":
    main()
