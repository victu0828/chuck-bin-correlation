"""
Synthetic demo data. Nothing here is a real measurement.

A made-up "true" chuck surface is defined analytically. It has:
  * a small tilt and a shallow bowl (normal, mostly removed by leveling),
  * a droop at the lower-right (SE) edge,
  * a local bump halfway between the wafer center and the top (N) edge.

Three sampling plans measure that surface with a little noise:
  * 82 points on rings out to the edge,
  * 64 points on an 8 x 8 square grid that stays inside about 100 mm,
  * 30 points on two rings, with the inner ring rotated so that no point lands on the bump.

Die results are simulated so that the chance of failing rises with the true local slope,
plus a small random fail rate. Fails therefore cluster at the SE edge and around the
northern bump, and the demo asks how well each sampling plan lets the analysis recover
that link.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .io import WaferSpec

RADIUS = 150.0

# Wafer: 300 mm, 3 mm edge exclusion, 9.4 x 9.7 mm dies -> 684 full dies.
DEMO_SPEC = WaferSpec(diameter_mm=300.0, edge_exclusion_mm=3.0, die_pitch_x_mm=9.4, die_pitch_y_mm=9.7,
                      grid_offset_x=0.5, grid_offset_y=0.5, pass_bins=[1])

TILT_X, TILT_Y = 0.010, -0.006       # um per mm
BOWL = -3.0                          # um at the wafer edge relative to the center
SE_DROOP, SE_EDGE_R, SE_EDGE_W, SE_ANGLE, SE_SPREAD = -12.0, 127.0, 5.0, -45.0, 22.0
BUMP, BUMP_X, BUMP_Y, BUMP_SIGMA = 7.0, 0.0, RADIUS / 2, 13.0


def true_height(x, y):
    """The made-up 'true' chuck surface, um."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    r = np.hypot(x, y)
    theta = np.degrees(np.arctan2(y, x))
    dtheta = (theta - SE_ANGLE + 180) % 360 - 180
    droop = SE_DROOP / (1 + np.exp(-(r - SE_EDGE_R) / SE_EDGE_W)) * np.exp(-0.5 * (dtheta / SE_SPREAD) ** 2)
    bump = BUMP * np.exp(-((x - BUMP_X) ** 2 + (y - BUMP_Y) ** 2) / (2 * BUMP_SIGMA ** 2))
    return TILT_X * x + TILT_Y * y + BOWL * (r / RADIUS) ** 2 + droop + bump


def true_local_slope(x, y, h=0.25):
    gx = (true_height(x + h, y) - true_height(x - h, y)) / (2 * h) - TILT_X
    gy = (true_height(x, y + h) - true_height(x, y - h)) / (2 * h) - TILT_Y
    return np.hypot(gx, gy)


def _rings(spec):
    pts = []
    for r, n, offset_deg in spec:
        if r == 0:
            pts.append((0.0, 0.0))
            continue
        a = np.deg2rad(offset_deg + np.arange(n) * 360.0 / n)
        pts += list(zip(r * np.cos(a), r * np.sin(a)))
    return np.array(pts)


def sampling_plans():
    """Name -> (n, 2) array of x, y in mm."""
    grid = (np.arange(8) - 3.5) * 29.0
    gx, gy = np.meshgrid(grid, grid)
    return {
        "82 points (rings to edge)": _rings([(0, 1, 0), (36, 8, 0), (72, 16, 0), (108, 24, 0), (144, 33, 0)]),
        "64 points (8x8 grid)": np.column_stack([gx.ravel(), gy.ravel()]),
        "30 points (two rings)": _rings([(0, 1, 0), (70, 8, 22.5), (135, 21, 0)]),
    }


PLAN_FILES = {"82 points (rings to edge)": "chuck_points_82.csv",
              "64 points (8x8 grid)": "chuck_points_64.csv",
              "30 points (two rings)": "chuck_points_30.csv"}


def measure(points, noise_um, rng):
    z = true_height(points[:, 0], points[:, 1]) + rng.normal(0, noise_um, len(points))
    return pd.DataFrame({"point_id": [f"P{i + 1:03d}" for i in range(len(points))],
                         "x_mm": points[:, 0].round(2), "y_mm": points[:, 1].round(2), "z_um": z.round(3)})


def simulate_bins(die_map, rng, base_fail=0.015, slope_mid=0.22, slope_width=0.04):
    """Bin 1 = pass. Bin 3 = fail linked to local slope (for example an optical-loss bin).
    Bin 7 = random fail unrelated to the surface. The analysis is not told which is which."""
    s = true_local_slope(die_map.x_mm.to_numpy(), die_map.y_mm.to_numpy())
    p_slope = 0.95 / (1 + np.exp(-(s - slope_mid) / slope_width))
    slope_fail = rng.random(len(s)) < p_slope
    random_fail = rng.random(len(s)) < base_fail
    bins = np.where(slope_fail, 3, np.where(random_fail, 7, 1))
    return pd.DataFrame({"die_id": die_map.die_id, "bin": bins})


def write_demo_data(folder, seed=2026, noise_um=0.3):
    """Write the demo inputs in the documented formats. Returns the paths."""
    from .wafer import generate_die_map

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    paths = {}
    spec = DEMO_SPEC
    spec_dict = {"_note": "Synthetic demo data, not a real wafer.", **spec.__dict__}
    (folder / "wafer_spec.json").write_text(json.dumps(spec_dict, indent=2), encoding="utf-8")
    paths["wafer_spec"] = folder / "wafer_spec.json"
    die_map = generate_die_map(spec)
    die_map.to_csv(folder / "die_map.csv", index=False, float_format="%.3f")
    paths["die_map"] = folder / "die_map.csv"
    header = "# Synthetic demo data, not a real measurement.\n"
    for name, pts in sampling_plans().items():
        p = folder / PLAN_FILES[name]
        p.write_text(header + measure(pts, noise_um, rng).to_csv(index=False), encoding="utf-8")
        paths[name] = p
    bins = simulate_bins(die_map, rng)
    (folder / "bins.csv").write_text(header + bins.to_csv(index=False), encoding="utf-8")
    paths["bins"] = folder / "bins.csv"
    return paths
