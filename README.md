# aas-route-optimizer

Vehicle routing optimizer for **All Around Services ATL** — a student-run home services company operating across 15+ cities in the Atlanta Metro area (moving, pressure washing, auto detailing, landscaping, labor).

---

## The Problem

AAS crews start each day from a home base in Suwanee, GA and drive to 5–15 job sites scattered across Gwinnett, Forsyth, Hall, and surrounding counties. Without optimization, jobs are often dispatched in the order they were booked — which can mean criss-crossing the metro, burning 30–50 extra miles and 1–2 hours of dead drive time per day.

**Every extra hour of driving is an hour not billing.** At the AAS baseline rate of ~$41/man-hour, a 1-hour drive-time reduction adds $41 directly to the day's effective revenue-per-man-hour.

---

## The Algorithm

### Why Nearest-Neighbor + 2-Opt?

For a typical AAS day of **n < 20 jobs**, exact TSP solvers are unnecessary. The two-phase heuristic used here is well-studied, easy to understand, and produces near-optimal routes in milliseconds:

**Phase 1 — Nearest-Neighbor construction (O(n²))**
Starting at the home base, always drive to the closest unvisited job next. This greedy pass produces a complete route in one sweep and is typically within 20–25 % of optimal.

**Phase 2 — 2-Opt local search improvement (O(n²) per pass)**
Systematically try removing any two edges from the route and reconnecting the segments in the alternative direction. If the swap shortens the total distance, accept it. Repeat until no improving swap exists. 2-opt eliminates all "crossing" path segments and typically closes the gap to within 5 % of optimal for small n.

**Reference:** Croes, G. A. (1958). "A method for solving traveling-salesman problems." *Operations Research, 6*(6), 791–812.

---

## How It Ties to AAS Business

- **Job clustering by ZIP / subregion** is the primary lever. Booking geographically adjacent jobs on the same day (e.g., all Buford + Dacula jobs on Tuesday) and applying this optimizer to the daily schedule compounds the savings.
- **Revenue-per-man-hour** is the key AAS metric. Cutting drive time raises it directly without requiring more bookings.
- **Fuel savings** matter for the loaded box truck used on moving jobs (~$0.24/mile).

---

## Input Format

Jobs are provided as a CSV file with the following columns:

| Column | Type | Description |
|---|---|---|
| `job_id` | int | Unique identifier |
| `name` | str | Client / location label |
| `service` | str | Service type (Moving, Pressure Washing, etc.) |
| `lat` | float | Decimal degrees latitude |
| `lng` | float | Decimal degrees longitude |
| `est_minutes` | int | Estimated job duration in minutes |
| `revenue` | float | Expected revenue for this job ($) |

Coordinates can be obtained from Google Maps by right-clicking an address.

---

## Setup

```bash
pip install -r requirements.txt
```

---

## How to Run

```bash
python run_optimizer.py
```

The script loads `data/sample_jobs.csv`, runs the optimizer, and prints:

- The naive route (CSV order)
- The optimized route (numbered stops with ASCII visualization)
- Miles saved, drive time saved, fuel cost saved
- Revenue-per-man-hour: naive vs. optimized, improvement amount and percentage
- Comparison against the AAS baseline target ($41.43/hr)

---

## Example Output

```
==============================================================
  AAS ROUTE OPTIMIZER — All Around Services ATL
  Nearest-Neighbor + 2-Opt Vehicle Routing
==============================================================

  Loaded 8 jobs from: data/sample_jobs.csv
  Home base: Suwanee, GA 30517  (34.0497, -84.0699)

--------------------------------------------------------------
  SAVINGS SUMMARY
--------------------------------------------------------------
  Miles saved          :   18.34 miles
  Drive time saved     :    0.52 hrs  (31 minutes)
  Fuel cost saved      :  $4.40  (@ $0.24/mile loaded truck)

  Rev/man-hr — naive   : $ 97.43
  Rev/man-hr — optimized: $102.67
  Improvement          :  +$5.24/hr  (+5.4%)
```

*(Exact figures vary with job set.)*

---

## File Structure

```
aas-route-optimizer/
├── config.py            # Business constants (home base, speed, fuel cost)
├── optimizer.py         # Haversine, distance matrix, nearest-neighbor, 2-opt
├── run_optimizer.py     # CLI entry point and ASCII report
├── requirements.txt
├── data/
│   └── sample_jobs.csv  # 8 synthetic AAS jobs across Atlanta suburbs
└── README.md
```

---

## Extending the Optimizer

- **Multi-crew / multi-vehicle:** Partition jobs into k clusters (k-means on lat/lng) and run the optimizer independently per crew.
- **Time windows:** Add a constraint layer that penalizes routes violating customer arrival windows.
- **Live geocoding:** Replace manual lat/lng entry with a Google Maps Geocoding API call keyed on address strings from the AAS booking sheet.
