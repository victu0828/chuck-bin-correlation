# Input data formats

**English** | [繁體中文](DATA_FORMAT.zh-TW.md)

This project can only answer "do failing dies follow the chuck surface?" if the chuck measurement and the die results are in the same coordinate frame and the same units. The formats below are therefore fixed and checked on load. Real data from any tool or tester has to be converted to them first; that conversion is product- and tool-specific and is not part of this project.

Templates for every file are in [`templates/`](../templates). Check your files without running the analysis:

```
python -m chuckbin check --points my_points.csv --bins my_bins.csv --wafer-spec my_spec.json
```

## Coordinate frame

- Units: positions in **mm**, heights in **µm**, slopes in **mrad** (= µm/mm).
- **Chuck frame**: origin at the chuck center, +x to the right, +y away from the notch when the wafer sits with the notch at 6 o'clock. Compass names in the report follow this frame (N = +y).
- **Wafer frame**: origin at the wafer center, same axis directions. Die positions are given in this frame and moved into the chuck frame with `wafer_offset_x_mm`, `wafer_offset_y_mm` and `wafer_rotation_deg` from the wafer spec. Leave them at 0 if the wafer is centered and aligned.

## 1. Chuck points (`--points`, CSV, required)

One row per measured point. Several files can be given to compare sampling plans or thermal states.

| Column | Type | Meaning |
|---|---|---|
| `point_id` | text | Unique name of the point |
| `x_mm`, `y_mm` | number | Position in the chuck frame |
| `z_um` | number | Height |

Rules: at least 6 points; no two points at the same position; one surface and one thermal state per file. Lines starting with `#` are ignored.

## 2. Wafer spec (`--wafer-spec`, JSON, required)

| Key | Default | Meaning |
|---|---|---|
| `diameter_mm` | 300 | Wafer diameter |
| `edge_exclusion_mm` | 3 | Only full dies inside diameter/2 − exclusion are generated |
| `die_pitch_x_mm`, `die_pitch_y_mm` | 10 | Die step |
| `grid_offset_x`, `grid_offset_y` | 0.5 | Die-center offset from the wafer center, in pitches (0.5 = no die centered on the wafer center) |
| `pass_bins` | [1] | Bins that count as pass; every other bin is a fail |
| `wafer_offset_x_mm`, `wafer_offset_y_mm` | 0 | Wafer center in the chuck frame |
| `wafer_rotation_deg` | 0 | Wafer rotation in the chuck frame, counter-clockwise |

Keys starting with `_` are comments. Unknown keys are rejected, so a typo cannot be silently ignored.

## 3. Die map (`--die-map`, CSV, optional)

Die centers in the wafer frame. Without this file the die map is generated from the spec (full dies on a regular grid, `die_id` = `C<col>R<row>`). Use it when the product layout is not a simple grid.

| Column | Type | Meaning |
|---|---|---|
| `die_id` | text | Unique die name, matching the bins file |
| `x_mm`, `y_mm` | number | Die center in the wafer frame |

## 4. Bins (`--bins`, CSV, required)

| Column | Type | Meaning |
|---|---|---|
| `die_id` | text | Must exist in the die map |
| `bin` | integer | Bin of that die |

One row per die. For retested dies, keep only the result you want to analyze.

## What still has to be defined for real data

Before this can run on a real product, these have to be agreed and written down:

1. The tester's bin export and how its die naming maps to `die_id`.
2. The wafer layout (pitch, offsets, partial or skipped dies), or a die map from the product layout.
3. The chuck measurement: which surface, which thermal state, how many points and where, and how its coordinates relate to the chuck frame above.
4. How the wafer sits on the chuck during test (offset and rotation), if not centered.
5. Which bins count as pass, and whether some fail bins should be analyzed separately.
