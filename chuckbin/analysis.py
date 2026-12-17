"""
Joining die results to the chuck surface, and testing whether failing dies sit on a
particular kind of surface.

The question is not "is there a pattern in the bin map" (the eye already sees that) but
"which surface quantity, if any, the fails follow": absolute height, distortion after
leveling, local slope, or simply distance from the center. Each candidate is scored the
same way, so they can be compared on equal terms:

  AUC   probability that a randomly chosen failing die has a larger value than a randomly
        chosen passing die. 0.5 means no separation, 1.0 perfect separation.
  p     two-sided Mann-Whitney U test of the same comparison.

A high AUC is a lead, not a proof: the surface is measured at a limited number of points,
so dies far from any point inherit interpolation, not measurement.

Kinds of fail. When the wafer spec declares fail_groups (for example optical and
electrical bins), every analysis is also run per group: the dies of one group against
the passing dies, with the fails of the other groups left out. Different kinds of fail
can follow different surface quantities (an electrical contact problem follows height,
an optical coupling problem follows angle), and mixing them in one "fail" label blurs
both signals.
"""

import numpy as np
import pandas as pd
from scipy import stats

from .io import to_chuck_frame

FEATURES = {
    "local_slope_mrad": "Local slope after leveling (mrad)",
    "distortion_um": "Distortion after leveling, signed (um)",
    "abs_distortion_um": "Distortion size after leveling (um)",
    "height_um": "Height (um)",
    "radius_mm": "Distance from center (mm)",
}

SHORT = {"local_slope_mrad": "local slope", "distortion_um": "distortion (signed)",
         "abs_distortion_um": "distortion size", "height_um": "height", "radius_mm": "distance from center"}

# Quantities that point to the same kind of chuck problem. Height and signed distortion differ
# only by the leveling plane, so they often tie; the family is the robust answer.
FAMILY = {"local_slope_mrad": "angle (local slope)", "distortion_um": "height (Z)",
          "abs_distortion_um": "height (Z)", "height_um": "height (Z)", "radius_mm": "position on the wafer"}

# A separator is only called "clear" below this p value (several quantities and groups are tested).
CLEAR_P = 0.01

# What a separating quantity points to on the chuck. Wording is deliberately cautious.
MEANING = {
    "local_slope_mrad": "an angle problem: local tilt the leveling cannot remove (for optical tests, "
                        "coupling angle)",
    "distortion_um": "a height (Z) problem: the surface after leveling sits {dir} than average there "
                     "(for probe contact, {od} overdrive)",
    "abs_distortion_um": "a height (Z) problem, in both directions (high and low spots)",
    "height_um": "a height (Z) problem that includes the tilt; compare with the distortion after leveling",
    "radius_mm": "an edge or center effect that the surface quantities do not explain by themselves",
}


def die_table(die_map, bins, spec, surface):
    """One row per die: position in the chuck frame, surface quantities, bin, pass/fail."""
    d = die_map.merge(bins, on="die_id", how="inner")
    x, y = to_chuck_frame(d.x_mm.to_numpy(), d.y_mm.to_numpy(), spec)
    d["x_chuck_mm"], d["y_chuck_mm"] = x, y
    d["radius_mm"] = np.hypot(x, y)
    d["angle_deg"] = np.degrees(np.arctan2(y, x)) % 360
    d["height_um"] = surface.height(x, y)
    d["distortion_um"] = surface.distortion(x, y)
    d["abs_distortion_um"] = d.distortion_um.abs()
    d["local_slope_mrad"] = surface.local_slope(x, y)
    d["covered"] = surface.inside_coverage(x, y)
    d["nearest_point_mm"] = surface.nearest_point_mm(x, y)
    d["fail"] = ~d["bin"].isin(spec.pass_bins)
    d["fail_group"] = spec.group_of(d["bin"])
    return d


def group_view(d, group=None):
    """Dies for one comparison. group=None: all fails against passing dies (the v0.1 view).
    group=name: dies of that fail group against passing dies only; fails of every other group
    are left out, so they neither count as fails nor dilute the passing dies."""
    if group is None:
        return d
    v = d[(d.fail_group == group) | (d.fail_group == "pass")].copy()
    v["fail"] = v.fail_group == group
    return v


def best_separator(sep):
    """Row of the separation table furthest from AUC 0.5, plus the runner-up. The row's p_value
    tells whether the separation is clear (below CLEAR_P) or could be chance."""
    t = sep.dropna(subset=["auc"]).assign(strength=lambda x: (x.auc - 0.5).abs())
    t = t.sort_values("strength", ascending=False).reset_index(drop=True)
    if t.empty:
        return None, None
    return t.iloc[0], (t.iloc[1] if len(t) > 1 else None)


def meaning(feature, auc, family=False):
    """What a separating quantity points to. family=True words height like signed distortion,
    since the two differ only by the leveling plane."""
    if family and feature == "height_um":
        feature = "distortion_um"
    lower = auc < 0.5
    return MEANING[feature].format(dir="lower" if lower else "higher", od="less" if lower else "more")


def separation(d, features=FEATURES):
    """AUC and Mann-Whitney p for each feature, failing vs passing dies."""
    fail, ok = d[d.fail], d[~d.fail]
    rows = []
    for col, label in features.items():
        if len(fail) == 0 or len(ok) == 0:
            auc, p = np.nan, np.nan
        else:
            u, p = stats.mannwhitneyu(fail[col], ok[col], alternative="two-sided")
            auc = u / (len(fail) * len(ok))
        rows.append({"feature": col, "label": label, "auc": auc, "p_value": p,
                     "median_fail": fail[col].median(), "median_pass": ok[col].median()})
    return pd.DataFrame(rows)


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def fail_rate_by_quantile(d, feature, q=5):
    """Fail rate in q equal-count groups of a feature, with 95 % Wilson intervals."""
    g = pd.qcut(d[feature].rank(method="first"), q, labels=False)
    rows = []
    for k in range(q):
        part = d[g == k]
        lo, hi = wilson(int(part.fail.sum()), len(part))
        rows.append({"group": k + 1, "feature_median": part[feature].median(), "n": len(part),
                     "fails": int(part.fail.sum()), "fail_rate": part.fail.mean(), "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)


SECTORS = ["E", "NE", "N", "NW", "W", "SW", "S", "SE"]
BANDS = [(0.0, 0.5, "center"), (0.5, 0.8, "middle"), (0.8, 1.01, "edge")]


def zone_table(d, radius_mm):
    """Fail rate by sector (8 compass sectors, +y = N) and radial band."""
    sector = ((d.angle_deg + 22.5) // 45).astype(int) % 8
    rr = d.radius_mm / radius_mm
    band = pd.Series("", index=d.index)
    for lo, hi, name in BANDS:
        band[(rr >= lo) & (rr < hi)] = name
    t = (d.assign(sector=[SECTORS[s] for s in sector], band=band)
           .groupby(["band", "sector"]).agg(n=("fail", "size"), fails=("fail", "sum")).reset_index())
    t["fail_rate"] = t.fails / t.n
    overall = d.fail.mean()
    t["vs_overall"] = t.fail_rate / overall if overall > 0 else np.nan
    return t.sort_values("fail_rate", ascending=False).reset_index(drop=True)


def coverage_summary(d):
    """How much of the die population the measurement actually reaches."""
    return {
        "dies": len(d),
        "dies_outside_coverage": int((~d.covered).sum()),
        "fails_outside_coverage": int((~d.covered & d.fail).sum()),
        "median_nearest_point_mm": float(d.nearest_point_mm.median()),
        "max_nearest_point_mm": float(d.nearest_point_mm.max()),
    }
