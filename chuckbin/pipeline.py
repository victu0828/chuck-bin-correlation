"""Load inputs, run the analysis for one or more chuck measurements, write figures and a report."""

from pathlib import Path

import numpy as np
import pandas as pd

from . import analysis, plots
from .io import load_bins, load_chuck_points, load_die_map, load_wafer_spec
from .report import Report
from .surface import Surface
from .wafer import generate_die_map

DPI = 110


def _save(fig, folder, name):
    fig.savefig(Path(folder) / name, dpi=DPI)
    return name


def hot_zones(zones, overall_rate, min_fails=3, min_ratio=2.0):
    z = zones[(zones.fails >= min_fails) & (zones.vs_overall >= min_ratio)].copy()
    return z.reset_index(drop=True)


def _zone_mask(d, radius, band, sector):
    sector_idx = analysis.SECTORS.index(sector)
    s = ((d.angle_deg + 22.5) // 45).astype(int) % 8
    lo, hi = next((a, b) for a, b, n in analysis.BANDS if n == band)
    rr = d.radius_mm / radius
    return (s == sector_idx) & (rr >= lo) & (rr < hi)


def run(points, bins_path, spec_path, out, die_map_path=None, truth=None, title=None, demo_note=None):
    """points: dict {plan name: path to chuck points CSV}. truth: optional (height_fn, slope_fn)
    for synthetic data, used only to show reconstruction error. Returns the report path."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    spec = load_wafer_spec(spec_path)
    die_map = load_die_map(die_map_path) if die_map_path else generate_die_map(spec)
    bins = load_bins(bins_path, die_map)

    results, seps, seps_cov, quants, covs, planes = [], [], [], [], [], []
    for name, path in points.items():
        pts = load_chuck_points(path)
        surf = Surface(pts.x_mm, pts.y_mm, pts.z_um)
        d = analysis.die_table(die_map, bins, spec, surf)
        slug = "".join(ch if ch.isalnum() else "_" for ch in name).strip("_").lower()
        d.drop(columns=["abs_distortion_um"]).to_csv(out / f"dies_{slug}.csv", index=False, float_format="%.4f")
        results.append((name, surf, d))
        seps.append((name, analysis.separation(d)))
        seps_cov.append((name, analysis.separation(d[d.covered])))
        quants.append((name, analysis.fail_rate_by_quantile(d, "local_slope_mrad")))
        covs.append((name, analysis.coverage_summary(d)))
        planes.append((name, len(pts), surf.plane))

    d0 = results[0][2]
    overall = d0.fail.mean()
    zones = analysis.zone_table(d0, spec.radius_mm)
    hz = hot_zones(zones, overall)

    figs = {"bins": _save(plots.bin_map(d0, spec), out, "fig_bin_map.png"),
            "recon": _save(plots.reconstructions(results, spec, truth=truth[1] if truth else None), out,
                           "fig_slope_maps.png"),
            "auc": _save(plots.separation_chart(seps), out, "fig_separation.png")}
    truth_q = None
    if truth:
        dt = d0.assign(local_slope_mrad=truth[1](d0.x_chuck_mm.to_numpy(), d0.y_chuck_mm.to_numpy()))
        truth_q = analysis.fail_rate_by_quantile(dt, "local_slope_mrad")
    figs["quant"] = _save(plots.fail_vs_slope(quants, truth_q), out, "fig_fail_vs_slope.png")
    if truth:
        figs["err"] = _save(plots.sampling_error(results, truth[1]), out, "fig_sampling_error.png")

    # ----- report -----
    r = Report(title or "Chuck surface vs die bin")
    if demo_note:
        r.note(demo_note)
    r.h("Inputs")
    r.bullets([f"Wafer: {spec.diameter_mm:g} mm, edge exclusion {spec.edge_exclusion_mm:g} mm, "
               f"die pitch {spec.die_pitch_x_mm:g} x {spec.die_pitch_y_mm:g} mm, {len(d0)} dies with results.",
               f"Pass bins: {', '.join(map(str, spec.pass_bins))}. Every other bin counts as a fail.",
               f"Failing dies: {int(d0.fail.sum())} ({overall:.1%}). Bins: "
               + ", ".join(f"bin {b}: {n}" for b, n in d0["bin"].value_counts().sort_index().items()) + "."]
              + [f"Chuck measurement '{n}': {k} points, plane tilt {p.tilt_mrad:.4f} mrad." for n, k, p in planes])

    r.h("Summary")
    summary = []
    if len(hz):
        summary.append("Fails concentrate in: " + "; ".join(
            f"{z.band} {z.sector} ({z.fails} of {z.n} dies, {z.fail_rate:.0%})" for z in hz.itertuples()) + ".")
    for (name, c), (_, s_all), (_, s_cov) in zip(covs, seps, seps_cov):
        t = s_all.set_index("feature")
        best = (t.auc - 0.5).abs().idxmax()
        summary.append(f"{name}: local slope AUC {t.auc['local_slope_mrad']:.2f} "
                       f"(inside measured area {s_cov.set_index('feature').auc['local_slope_mrad']:.2f}); "
                       f"strongest separator: {t.label[best].lower()}; "
                       f"{c['fails_outside_coverage']} failing dies lie outside the measured area.")
    if truth:
        for name, surf, d in results:
            t = truth[1](d.x_chuck_mm.to_numpy(), d.y_chuck_mm.to_numpy())
            summary.append(f"{name}: RMS error of the reconstructed local slope against the true surface "
                           f"{np.sqrt(np.mean((d.local_slope_mrad - t) ** 2)):.3f} mrad (demo only).")
    r.bullets(summary)

    r.h("Where the fails are")
    r.image(figs["bins"], "bin map")
    if len(hz):
        r.p(f"Zones whose fail rate is at least twice the wafer average ({overall:.1%}) and that hold at least "
            "3 failing dies. Sectors are compass directions with N = +y (away from the notch).")
        r.table(hz.assign(fail_rate=hz.fail_rate.map("{:.1%}".format),
                          vs_overall=hz.vs_overall.map("{:.1f}x".format)))
    else:
        r.p("No zone has a fail rate at least twice the wafer average with 3 or more failing dies.")

    r.h("What each chuck measurement can see")
    rows = []
    for (name, c), (_, s_all), (_, s_cov) in zip(covs, seps, seps_cov):
        a_all = s_all.set_index("feature").auc["local_slope_mrad"]
        a_cov = s_cov.set_index("feature").auc["local_slope_mrad"]
        rows.append({"measurement": name,
                     "dies outside measured area": f"{c['dies_outside_coverage']} of {c['dies']}",
                     "fails outside measured area": c["fails_outside_coverage"],
                     "median distance to nearest point (mm)": f"{c['median_nearest_point_mm']:.1f}",
                     "AUC local slope, all dies": f"{a_all:.2f}",
                     "AUC local slope, inside area only": f"{a_cov:.2f}"})
    r.table(pd.DataFrame(rows))
    r.p("Outside the area enclosed by the measured points (dashed outline in the maps) the surface is "
        "extrapolated, not measured. A high AUC that depends on extrapolated dies is not evidence.")
    r.image(figs["recon"], "local slope maps")

    if len(hz):
        r.h("Hot zones, measurement by measurement")
        rows = []
        for z in hz.itertuples():
            for name, surf, d in results:
                m = _zone_mask(d, spec.radius_mm, z.band, z.sector)
                fz = d[m & d.fail]
                rows.append({"zone": f"{z.band} {z.sector}", "measurement": name,
                             "dies inside measured area": f"{int(d[m].covered.sum())} of {int(m.sum())}",
                             "median nearest point (mm)": f"{d[m].nearest_point_mm.median():.1f}",
                             "fail dies: median local slope": f"{fz.local_slope_mrad.median():.3f}",
                             "all passing dies: median local slope": f"{d[~d.fail].local_slope_mrad.median():.3f}"})
        r.table(pd.DataFrame(rows))

    r.h("Fail rate against local slope")
    r.image(figs["quant"], "fail rate vs local slope")
    r.h("Which quantity separates failing dies")
    r.image(figs["auc"], "AUC by feature")
    for name, s in seps:
        r.p(f"{name}:")
        r.table(s.drop(columns=["feature"]).assign(
            auc=s.auc.map("{:.2f}".format), p_value=s.p_value.map("{:.1e}".format),
            median_fail=s.median_fail.map("{:.3f}".format), median_pass=s.median_pass.map("{:.3f}".format)))

    if truth:
        r.h("Demo only: reconstruction against the true surface")
        r.image(figs["err"], "reconstructed vs true slope")
        rows = []
        for name, surf, d in results:
            t = truth[1](d.x_chuck_mm.to_numpy(), d.y_chuck_mm.to_numpy())
            row = {"measurement": name,
                   "slope RMS error, all dies (mrad)": f"{np.sqrt(np.mean((d.local_slope_mrad - t) ** 2)):.3f}"}
            for z in hz.itertuples():
                m = _zone_mask(d, spec.radius_mm, z.band, z.sector).to_numpy()
                if m.sum() >= 3:
                    cc = np.corrcoef(t[m], d.local_slope_mrad.to_numpy()[m])[0, 1]
                    row[f"{z.band} {z.sector}: correlation with truth"] = f"{cc:.2f}"
            rows.append(row)
        r.table(pd.DataFrame(rows))

    r.h("Reading this report")
    r.bullets([
        "AUC compares failing and passing dies on one quantity: 0.5 is no separation, 1.0 is complete separation. "
        "Values below 0.5 mean failing dies have lower values; what matters is the distance from 0.5.",
        "Local slope is the surface slope after the best-fit plane is removed, i.e. the shape leveling cannot fix.",
        "A link between fails and slope says where to look, not what the cause is. Confirm with an independent "
        "measurement (for example a re-measurement of the chuck at the hot zone, or a test with the wafer rotated).",
        "Per-die tables with every quantity are saved next to this report as dies_<measurement>.csv.",
    ])
    return r.save(out)
