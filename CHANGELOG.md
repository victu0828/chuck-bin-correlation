# Changelog

## 0.2.0

Kinds of fail: electrical and optical bins analyzed separately.

### Added

- `fail_groups` in the wafer spec (optional), for example `{"optical": [3, 4], "electrical": [5, 6]}`. Failing bins in no group are analyzed as `other`. Checked on load: no bin in two groups, no group bin in `pass_bins`, no empty or reserved group names, whole bin numbers only.
- Per-group analysis: separation (AUC, Mann-Whitney), fail rate curves and hot zones for each fail group against the passing dies, with the other groups' fails left out.
- A per-group summary that names the quantity separating each group best, groups it as angle (local slope), height (Z) or position, and only calls it clear when p < 0.01.
- New surface quantity: signed distortion after leveling (`distortion_um`), so that "fails sit low" and "fails sit high" are told apart.
- New figures: `fig_group_separation.png` (AUC per group), `fig_group_fail_rates.png` (fail rate per group against local slope and signed distortion), `fig_distortion_maps.png` (signed distortion per measurement with the fails marked).
- `check` lists how the bins in the data fall into the fail groups.
- Per-die tables have a `fail_group` column.
- The demo-only reconstruction table also reports the distortion error.

### Changed

- Demo v2: the same true surface, sampling plans and seed, but the bins now simulate an optical "light not found" bin 3 driven by local slope, an electrical read-fail bin 5 driven by low height after leveling, and a random bin 7. The demo wafer spec declares the optical and electrical groups.
- The bin map colors dies by fail group (pass, each group, other) when groups are declared. Without groups it colors by bin, as before.
- The slope maps mark each fail group with its own marker shape.
- AUC bar charts start at 0.5, so "fails lower" and "fails higher" read as equally strong.
- Bins must be whole numbers; a value such as 3.5 is now rejected instead of truncated.

### Compatible

- A wafer spec without `fail_groups` gives the same analysis as 0.1.0: all failing bins form one group and the report has no per-group section. The report gains the signed distortion quantity and the distortion maps either way.

## 0.1.0

First version: chuck surface fit (plane and thin-plate spline), coverage flags, separation of failing dies by surface quantity, fail rate against local slope, hot zones, three sampling plans in a synthetic demo.
