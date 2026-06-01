"""
AAS Route Optimizer — Core Routing Engine
==========================================
Algorithm: Nearest-Neighbor construction heuristic + 2-opt local search improvement.

Why this approach for AAS?
- Job counts are typically n < 20 per day, so O(n²) algorithms are instant.
- Nearest-neighbor gives a good starting route in one greedy pass.
- 2-opt then eliminates "crossing" segments by reversing sub-sequences, which
  commonly cuts 5–20 % off the naive distance without any tuning.
- Together they produce near-optimal routes in milliseconds — no solver needed.

Reference:
  Croes, G. A. (1958). "A method for solving traveling-salesman problems."
  Operations Research, 6(6), 791–812.
"""

import math
import numpy as np
import pandas as pd

from config import HOME_BASE, AVG_SPEED_MPH, REVENUE_PER_HOUR_BASELINE


# ---------------------------------------------------------------------------
# Distance primitive
# ---------------------------------------------------------------------------

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Return the great-circle distance in miles between two (lat, lon) points.

    Uses the Haversine formula which accounts for Earth's spherical shape.
    Accurate to within ~0.5 % for the distances encountered in metro Atlanta.

    Parameters
    ----------
    lat1, lon1 : float  — origin coordinates in decimal degrees
    lat2, lon2 : float  — destination coordinates in decimal degrees

    Returns
    -------
    float — distance in statute miles
    """
    R_MILES = 3958.8  # mean Earth radius in miles

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R_MILES * c


# ---------------------------------------------------------------------------
# Distance matrix
# ---------------------------------------------------------------------------

def build_distance_matrix(locations: list[dict]) -> np.ndarray:
    """
    Build a symmetric NxN matrix of pairwise haversine distances (miles).

    Parameters
    ----------
    locations : list of dicts, each with keys 'lat' and 'lng'

    Returns
    -------
    np.ndarray, shape (N, N), dtype float64
    """
    n = len(locations)
    matrix = np.zeros((n, n), dtype=float)

    for i in range(n):
        for j in range(i + 1, n):
            d = haversine(
                locations[i]["lat"], locations[i]["lng"],
                locations[j]["lat"], locations[j]["lng"],
            )
            matrix[i][j] = d
            matrix[j][i] = d

    return matrix


# ---------------------------------------------------------------------------
# Nearest-neighbor heuristic
# ---------------------------------------------------------------------------

def nearest_neighbor(distance_matrix: np.ndarray, start_idx: int = 0) -> list[int]:
    """
    Construct a route via the nearest-neighbor (greedy) heuristic.

    Starting from start_idx, repeatedly visit the closest unvisited node.
    Time complexity: O(n²).  Adequate for n < 20.

    Parameters
    ----------
    distance_matrix : np.ndarray, shape (N, N)
    start_idx       : int — index to begin from (default 0 = home base)

    Returns
    -------
    list[int] — ordered list of node indices, starting and ending at start_idx
    """
    n = distance_matrix.shape[0]
    unvisited = set(range(n)) - {start_idx}
    route = [start_idx]
    current = start_idx

    while unvisited:
        # Find the nearest unvisited node from current position
        nearest = min(unvisited, key=lambda j: distance_matrix[current][j])
        route.append(nearest)
        unvisited.remove(nearest)
        current = nearest

    route.append(start_idx)  # return to home base
    return route


# ---------------------------------------------------------------------------
# 2-opt improvement
# ---------------------------------------------------------------------------

def two_opt_improve(route: list[int], distance_matrix: np.ndarray) -> list[int]:
    """
    Improve a route using 2-opt local search.

    2-opt works by removing two edges from the route and reconnecting the two
    resulting segments in the only other valid way.  If the new connection is
    shorter, we accept it.  We repeat until no improving swap exists.

    Why 2-opt?
    - Eliminates all "crossing" path segments, which the greedy heuristic often
      leaves behind when cities are arranged in clusters.
    - For n ≤ 20 the worst-case O(n²) inner loop runs < 400 iterations per pass,
      so convergence is effectively instant.

    Parameters
    ----------
    route           : list[int] — current route (starts and ends at home base)
    distance_matrix : np.ndarray, shape (N, N)

    Returns
    -------
    list[int] — improved route (same start/end, potentially different middle)
    """
    best = route[:]
    improved = True

    while improved:
        improved = False
        # Iterate over all pairs of non-adjacent edges in the route interior
        for i in range(1, len(best) - 2):
            for j in range(i + 1, len(best) - 1):
                # Current edges: (best[i-1] → best[i]) and (best[j] → best[j+1])
                # Proposed swap:  (best[i-1] → best[j]) and (best[i] → best[j+1])
                current_cost = (
                    distance_matrix[best[i - 1]][best[i]]
                    + distance_matrix[best[j]][best[j + 1]]
                )
                new_cost = (
                    distance_matrix[best[i - 1]][best[j]]
                    + distance_matrix[best[i]][best[j + 1]]
                )
                if new_cost < current_cost - 1e-10:  # tolerance for float noise
                    # Reverse the segment between i and j (inclusive)
                    best[i : j + 1] = best[i : j + 1][::-1]
                    improved = True

    return best


# ---------------------------------------------------------------------------
# Total route distance helper
# ---------------------------------------------------------------------------

def _route_distance(route: list[int], distance_matrix: np.ndarray) -> float:
    """Sum edge distances along a route."""
    return sum(
        distance_matrix[route[k]][route[k + 1]]
        for k in range(len(route) - 1)
    )


# ---------------------------------------------------------------------------
# Top-level optimizer
# ---------------------------------------------------------------------------

def optimize_route(jobs_df: pd.DataFrame, home_base: dict = HOME_BASE) -> dict:
    """
    Compute the optimized job visitation order for a single-day crew schedule.

    Pipeline
    --------
    1. Prepend home base to the list of job locations.
    2. Build the NxN haversine distance matrix.
    3. Run nearest-neighbor from index 0 (home base) to get an initial route.
    4. Apply 2-opt to eliminate crossing segments.
    5. Compute metrics: distance, drive time, fuel cost, revenue impact.

    Parameters
    ----------
    jobs_df   : pd.DataFrame with columns [job_id, name, service, lat, lng,
                                           est_minutes, revenue]
    home_base : dict with keys 'name', 'lat', 'lng'  (defaults to Suwanee)

    Returns
    -------
    dict with keys:
        ordered_route             — list of dicts (home base + jobs in order)
        total_distance_miles      — optimized round-trip mileage
        total_drive_time_hrs      — drive time at AVG_SPEED_MPH
        naive_distance_miles      — round-trip mileage in original CSV order
        distance_saved_miles      — optimized vs naive improvement
        fuel_cost_saved           — dollars saved on fuel
        total_job_minutes         — sum of est_minutes across all jobs
        total_revenue             — sum of revenue across all jobs
        revenue_per_manhour       — revenue / (drive_time + job_time) in hours
        revenue_per_manhour_naive — same metric for naive ordering
        revenue_per_manhour_improvement — absolute improvement in $/hr
    """
    # Build location list: index 0 = home base, then jobs in CSV order
    locations = [{"name": home_base["name"], "lat": home_base["lat"], "lng": home_base["lng"]}]
    for _, row in jobs_df.iterrows():
        locations.append({"name": row["name"], "lat": row["lat"], "lng": row["lng"]})

    dist_matrix = build_distance_matrix(locations)

    # --- Naive route: home → jobs in CSV order → home ---
    naive_route = [0] + list(range(1, len(locations))) + [0]
    naive_distance = _route_distance(naive_route, dist_matrix)

    # --- Optimized route ---
    nn_route = nearest_neighbor(dist_matrix, start_idx=0)
    opt_route = two_opt_improve(nn_route, dist_matrix)
    opt_distance = _route_distance(opt_route, dist_matrix)

    # --- Time & revenue metrics ---
    drive_time_opt_hrs = opt_distance / AVG_SPEED_MPH
    drive_time_naive_hrs = naive_distance / AVG_SPEED_MPH

    total_job_minutes = float(jobs_df["est_minutes"].sum())
    total_job_hrs = total_job_minutes / 60.0
    total_revenue = float(jobs_df["revenue"].sum())

    total_time_opt_hrs = drive_time_opt_hrs + total_job_hrs
    total_time_naive_hrs = drive_time_naive_hrs + total_job_hrs

    rev_per_hr_opt = total_revenue / total_time_opt_hrs if total_time_opt_hrs > 0 else 0.0
    rev_per_hr_naive = total_revenue / total_time_naive_hrs if total_time_naive_hrs > 0 else 0.0

    # --- Build ordered route list for display ---
    # opt_route is a list of indices into `locations`; skip trailing home (index -1)
    ordered_route = [locations[idx] for idx in opt_route]

    return {
        "ordered_route": ordered_route,
        "route_indices": opt_route,
        "naive_route_indices": naive_route,
        "total_distance_miles": round(opt_distance, 2),
        "total_drive_time_hrs": round(drive_time_opt_hrs, 2),
        "naive_distance_miles": round(naive_distance, 2),
        "naive_drive_time_hrs": round(drive_time_naive_hrs, 2),
        "distance_saved_miles": round(naive_distance - opt_distance, 2),
        "fuel_cost_saved": round((naive_distance - opt_distance) * 0.24, 2),
        "total_job_minutes": total_job_minutes,
        "total_revenue": total_revenue,
        "revenue_per_manhour": round(rev_per_hr_opt, 2),
        "revenue_per_manhour_naive": round(rev_per_hr_naive, 2),
        "revenue_per_manhour_improvement": round(rev_per_hr_opt - rev_per_hr_naive, 2),
    }
