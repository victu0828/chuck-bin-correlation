"""
Reading and checking the input files.

All inputs are plain CSV or JSON in a fixed, documented format (docs/DATA_FORMAT.md).
Each loader checks the file and raises InputError with a message that names the file,
the row and the problem, so a wrong file fails loudly instead of producing a plausible
but wrong analysis.

Coordinate frame for everything: chuck coordinates in mm, origin at the chuck center,
+x to the right and +y away from the notch when the wafer is loaded with the notch at
6 o'clock. Heights are in micrometers.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd


class InputError(ValueError):
    """A problem with an input file, worded for the person who prepared it."""


def _read_csv(path, required, numeric):
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{path}: file not found.")
    try:
        df = pd.read_csv(path, comment="#", skipinitialspace=True)
    except Exception as err:  # pandas raises several types for malformed CSV
        raise InputError(f"{path}: could not be read as CSV ({err}).") from err
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(missing)}. "
                         f"Found: {', '.join(df.columns)}.")
    if df.empty:
        raise InputError(f"{path}: no data rows.")
    for col in numeric:
        if col not in df.columns:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        bad = df.index[values.isna()].tolist()
        if bad:
            rows = ", ".join(str(i + 2) for i in bad[:10])  # +2: header row and 1-based lines
            raise InputError(f"{path}: column '{col}' has empty or non-numeric values on line(s) {rows}.")
        df[col] = values
    return df


def load_chuck_points(path):
    """Chuck surface measurement: point_id, x_mm, y_mm, z_um."""
    df = _read_csv(path, ["point_id", "x_mm", "y_mm", "z_um"], ["x_mm", "y_mm", "z_um"])
    if df.point_id.duplicated().any():
        dup = df.point_id[df.point_id.duplicated()].astype(str).tolist()
        raise InputError(f"{path}: duplicate point_id {', '.join(dup[:10])}.")
    if len(df) < 6:
        raise InputError(f"{path}: {len(df)} points; at least 6 are needed to fit a surface.")
    xy = df[["x_mm", "y_mm"]].round(6)
    if xy.duplicated().any():
        raise InputError(f"{path}: two or more points share the same x_mm, y_mm.")
    return df.reset_index(drop=True)


@dataclass
class WaferSpec:
    """Wafer and die layout. Either generates a die map or adds settings to a given one."""
    diameter_mm: float = 300.0
    edge_exclusion_mm: float = 3.0
    die_pitch_x_mm: float = 10.0
    die_pitch_y_mm: float = 10.0
    grid_offset_x: float = 0.5        # die-center offset from the wafer center, in pitches
    grid_offset_y: float = 0.5
    pass_bins: list = field(default_factory=lambda: [1])
    # Placement of the wafer on the chuck (wafer frame -> chuck frame).
    wafer_offset_x_mm: float = 0.0
    wafer_offset_y_mm: float = 0.0
    wafer_rotation_deg: float = 0.0

    @property
    def radius_mm(self):
        return self.diameter_mm / 2


def load_wafer_spec(path):
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{path}: file not found.")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise InputError(f"{path}: not valid JSON ({err}).") from err
    known = set(WaferSpec.__dataclass_fields__)
    unknown = sorted(k for k in raw if k not in known and not k.startswith("_"))
    if unknown:
        raise InputError(f"{path}: unknown key(s) {', '.join(unknown)}. Allowed: {', '.join(sorted(known))}.")
    spec = WaferSpec(**{k: v for k, v in raw.items() if k in known})
    for name in ("diameter_mm", "die_pitch_x_mm", "die_pitch_y_mm"):
        if not getattr(spec, name) > 0:
            raise InputError(f"{path}: {name} must be greater than 0.")
    if not spec.pass_bins:
        raise InputError(f"{path}: pass_bins must list at least one bin.")
    return spec


def load_die_map(path):
    """Die centers in the wafer frame: die_id, x_mm, y_mm (optional col, row)."""
    df = _read_csv(path, ["die_id", "x_mm", "y_mm"], ["x_mm", "y_mm"])
    if df.die_id.duplicated().any():
        dup = df.die_id[df.die_id.duplicated()].astype(str).tolist()
        raise InputError(f"{path}: duplicate die_id {', '.join(dup[:10])}.")
    df["die_id"] = df.die_id.astype(str)
    return df.reset_index(drop=True)


def load_bins(path, die_map):
    """Test result per die: die_id, bin. Every die_id must exist in the die map."""
    df = _read_csv(path, ["die_id", "bin"], ["bin"])
    df["die_id"] = df.die_id.astype(str)
    df["bin"] = df["bin"].astype(int)
    if df.die_id.duplicated().any():
        dup = df.die_id[df.die_id.duplicated()].tolist()
        raise InputError(f"{path}: die_id appears more than once: {', '.join(dup[:10])}. "
                         "Keep one result per die (for retests, keep the result to be analyzed).")
    unknown = sorted(set(df.die_id) - set(die_map.die_id))
    if unknown:
        raise InputError(f"{path}: die_id not in the die map: {', '.join(unknown[:10])}.")
    return df.reset_index(drop=True)


def to_chuck_frame(x, y, spec):
    """Wafer-frame coordinates -> chuck frame, using the wafer placement in the spec."""
    a = np.deg2rad(spec.wafer_rotation_deg)
    xc = np.cos(a) * x - np.sin(a) * y + spec.wafer_offset_x_mm
    yc = np.sin(a) * x + np.cos(a) * y + spec.wafer_offset_y_mm
    return xc, yc
