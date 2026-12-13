"""Die map generation from a WaferSpec."""

import numpy as np
import pandas as pd


def generate_die_map(spec):
    """Full dies whose four corners lie inside the usable radius (diameter/2 - edge exclusion).
    die_id is 'C<col>R<row>', with col increasing to +x and row increasing to +y,
    both counted from 0 at the lowest-left die."""
    usable = spec.radius_mm - spec.edge_exclusion_mm
    px, py = spec.die_pitch_x_mm, spec.die_pitch_y_mm
    nx = int(np.ceil(spec.radius_mm / px)) + 2
    ny = int(np.ceil(spec.radius_mm / py)) + 2
    xs = (np.arange(-nx, nx + 1) + spec.grid_offset_x) * px
    ys = (np.arange(-ny, ny + 1) + spec.grid_offset_y) * py
    rows = []
    for y in ys:
        for x in xs:
            corners = [(x + sx * px / 2) ** 2 + (y + sy * py / 2) ** 2 for sx in (-1, 1) for sy in (-1, 1)]
            if max(corners) <= usable ** 2:
                rows.append((x, y))
    df = pd.DataFrame(rows, columns=["x_mm", "y_mm"])
    col = np.round((df.x_mm - df.x_mm.min()) / px).astype(int)
    row = np.round((df.y_mm - df.y_mm.min()) / py).astype(int)
    df.insert(0, "die_id", [f"C{c:02d}R{r:02d}" for c, r in zip(col, row)])
    df["col"], df["row"] = col, row
    return df
