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

Die results (v0.2) are simulated as two kinds of fail plus a random one, the way a
wafer-level electro-optical test reports them:
  * bin 5, electrical read fail: the chance rises where the true surface sits low after
    leveling (probe overdrive drops there). Concentrated in the SE droop.
  * bin 3, optical "light not found": the chance rises with the true local slope, because
    a tilted surface changes the light's angle into an angle-sensitive grating coupler.
    Concentrated on the flanks of the northern bump and on the steep rim of the SE droop.
  * bin 7, random fail unrelated to the surface ("other").
The electrical read is simulated first, so a die that fails it gets bin 5 even if its
optical test would also have failed. The wafer spec declares bin 3 as "optical" and bin 5
as "electrical"; the analysis is not told which surface quantity drives which.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .io import WaferSpec

RADIUS = 150.0

# Wafer: 300 mm, 3 mm edge exclusion, 9.4 x 9.7 mm dies -> 684 full dies.
DEMO_SPEC = WaferSpec(diameter_mm=300.0, edge_exclusion_mm=3.0, die_pitch_x_mm=9.4, die_pitch_y_mm=9.7,
                      grid_offset_x=0.5, grid_offset_y=0.5, pass_bins=[1],
                      fail_groups={"optical": [3], "electrical": [5]})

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


def _true_plane():
    """Least-squares plane of the true surface over the whole wafer: what ideal leveling removes."""
    g = np.arange(-149.0, 150.0, 2.0)
    gx, gy = np.meshgrid(g, g)
    inside = gx ** 2 + gy ** 2 <= RADIUS ** 2
    x, y = gx[inside], gy[inside]
    coef, *_ = np.linalg.lstsq(np.column_stack([np.ones_like(x), x, y]), true_height(x, y), rcond=None)
    return coef


_PLANE = _true_plane()


def true_distortion(x, y):
    """True height minus the true best-fit plane, um. Negative = below the leveled plane."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    return true_height(x, y) - (_PLANE[0] + _PLANE[1] * x + _PLANE[2] * y)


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


OPTICAL_BIN, ELECTRICAL_BIN, RANDOM_BIN = 3, 5, 7


def simulate_bins(die_map, rng, base_fail=0.015, slope_mid=0.22, slope_width=0.04, optical_max=0.9,
                  low_mid=-3.0, low_width=0.6, electrical_max=0.9):
    """Bin 1 = pass.
    Bin 5 = electrical read fail, more likely where the true distortion after leveling is low
            (sigmoid centered at low_mid um, falling toward 0 for dies at or above the plane).
    Bin 3 = optical "light not found", more likely where the true local slope is high
            (sigmoid centered at slope_mid mrad).
    Bin 7 = random fail unrelated to the surface.
    Order of test: electrical first, then optical, then the random fail."""
    x, y = die_map.x_mm.to_numpy(), die_map.y_mm.to_numpy()
    p_elec = electrical_max / (1 + np.exp((true_distortion(x, y) - low_mid) / low_width))
    p_opt = optical_max / (1 + np.exp(-(true_local_slope(x, y) - slope_mid) / slope_width))
    elec_fail = rng.random(len(x)) < p_elec
    opt_fail = rng.random(len(x)) < p_opt
    random_fail = rng.random(len(x)) < base_fail
    bins = np.where(elec_fail, ELECTRICAL_BIN, np.where(opt_fail, OPTICAL_BIN, np.where(random_fail, RANDOM_BIN, 1)))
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
