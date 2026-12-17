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


GROUP_FEATURES = ["local_slope_mrad", "distortion_um"]


def _fmt_auc(a):
    return "n/a" if pd.isna(a) else f"{a:.2f}"


def _fails_by_group(d, groups):
    parts = [f"{g} {int((d.fail_group == g).sum())}" for g in groups if (d.fail_group == g).any()]
    return ", ".join(parts)


def run(points, bins_path, spec_path, out, die_map_path=None, truth=None, title=None, demo_note=None):
    """points: dict {plan name: path to chuck points CSV}. truth: optional (height_fn, slope_fn) or
    (height_fn, slope_fn, distortion_fn) for synthetic data, used only to show reconstruction
    error. Returns the report path."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    spec = load_wafer_spec(spec_path)
    die_map = load_die_map(die_map_path) if die_map_path else generate_die_map(spec)
    bins = load_bins(bins_path, die_map)

    grouped = bool(spec.fail_groups)
    results, seps, seps_cov, quants, covs, planes = [], [], [], [], [], []
    gseps, gseps_cov, gquants = {}, {}, {}   # plan name -> {group: table}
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
        if grouped:
            gseps[name], gseps_cov[name], gquants[name] = {}, {}, {}
            for g in spec.group_names():
                if not (d.fail_group == g).any():
                    continue
                v = analysis.group_view(d, g)
                gseps[name][g] = analysis.separation(v)
                gseps_cov[name][g] = analysis.separation(v[v.covered])
                gquants[name][g] = {f: analysis.fail_rate_by_quantile(v, f) for f in GROUP_FEATURES}

    d0 = results[0][2]
    groups = [g for g in spec.group_names() if (d0.fail_group == g).any()] if grouped else []
    empty_groups = [g for g in spec.fail_groups if g not in groups]
    overall = d0.fail.mean()
    zones = analysis.zone_table(d0, spec.radius_mm)
    hz = hot_zones(zones, overall)

    figs = {"bins": _save(plots.bin_map(d0, spec), out, "fig_bin_map.png"),
            "recon": _save(plots.reconstructions(results, spec, truth=truth[1] if truth else None,
                                                 groups=groups), out, "fig_slope_maps.png"),
            "zmap": _save(plots.reconstructions(results, spec, truth=truth[2] if truth and len(truth) > 2 else None,
                                                quantity="distortion", groups=groups), out, "fig_distortion_maps.png"),
            "auc": _save(plots.separation_chart(
                seps, title="Which surface quantity separates failing dies? (all fails together)"),
                out, "fig_separation.png")}
    if groups:
        panels = [("All fails together", seps)]
        panels += [(f"{g} only (bin {', '.join(map(str, sorted(d0.loc[d0.fail_group == g, 'bin'].unique())))}, "
                    f"{int((d0.fail_group == g).sum())} dies)", [(n, gseps[n][g]) for n, _, _ in results])
                   for g in groups]
        figs["gauc"] = _save(plots.group_separation_chart(panels), out, "fig_group_separation.png")
        rows = [(g, [(n, gquants[n][g]) for n, _, _ in results]) for g in groups]
        figs["grates"] = _save(plots.group_fail_rates(rows, GROUP_FEATURES), out, "fig_group_fail_rates.png")
    truth_q = None
    if truth:
        dt = d0.assign(local_slope_mrad=truth[1](d0.x_chuck_mm.to_numpy(), d0.y_chuck_mm.to_numpy()))
        truth_q = analysis.fail_rate_by_quantile(dt, "local_slope_mrad")
    figs["quant"] = _save(plots.fail_vs_slope(quants, truth_q, title="Does the fail rate rise with local slope?"
                                              + (" (all fails together)" if groups else "")),
                          out, "fig_fail_vs_slope.png")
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
               ("Fail groups: " + "; ".join(
                   f"{g} = bin {', '.join(map(str, spec.fail_groups[g]))} ({int((d0.fail_group == g).sum())} dies)"
                   for g in spec.fail_groups)
                + (f"; other = every other failing bin ({int((d0.fail_group == 'other').sum())} dies)") + "."
                if grouped else
                "No fail groups declared: all failing bins are analyzed together as one group. "
                "Declare fail_groups in the wafer spec to analyze kinds of fail separately."),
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
    for g in groups:
        summary.append(_group_summary(g, [(n, gseps[n][g]) for n, _, _ in results],
                                      int((d0.fail_group == g).sum())))
    if empty_groups:
        summary.append("Declared fail groups with no failing dies in this data: " + ", ".join(empty_groups) + ".")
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

    if groups:
        _group_section(r, spec, results, groups, gseps, gseps_cov, figs)

    r.h("What each chuck measurement can see")
    rows = []
    for (name, c), (_, s_all), (_, s_cov) in zip(covs, seps, seps_cov):
        a_all = s_all.set_index("feature").auc["local_slope_mrad"]
        a_cov = s_cov.set_index("feature").auc["local_slope_mrad"]
        rows.append({"measurement": name,
                     "dies outside measured area": f"{c['dies_outside_coverage']} of {c['dies']}",
                     "fails outside measured area": _outside_label(c, results, name, groups),
                     "median distance to nearest point (mm)": f"{c['median_nearest_point_mm']:.1f}",
                     "AUC local slope, all dies": f"{a_all:.2f}",
                     "AUC local slope, inside area only": f"{a_cov:.2f}"})
    r.table(pd.DataFrame(rows))
    r.p("Outside the area enclosed by the measured points (dashed outline in the maps) the surface is "
        "extrapolated, not measured. A high AUC that depends on extrapolated dies is not evidence.")
    r.image(figs["recon"], "local slope maps")
    r.p("The same measurements read as signed distortion after leveling (height minus the fitted plane). "
        "Blue areas sit below the plane: there a probe card gets less overdrive.")
    r.image(figs["zmap"], "distortion maps")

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

    r.h("Fail rate against local slope" + (" (all fails together)" if groups else ""))
    r.image(figs["quant"], "fail rate vs local slope")
    r.h("Which quantity separates failing dies" + (" (all fails together)" if groups else ""))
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
            if len(truth) > 2:
                td = truth[2](d.x_chuck_mm.to_numpy(), d.y_chuck_mm.to_numpy())
                row["distortion RMS error, all dies (um)"] = f"{np.sqrt(np.mean((d.distortion_um - td) ** 2)):.2f}"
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
        "Per-die tables with every quantity are saved next to this report as dies_<measurement>.csv "
        "(column fail_group holds pass, the fail group, or other).",
    ] + ([
        "Each fail group is compared with the passing dies only; fails of the other groups are left out, so "
        "they neither count as fails nor dilute the passing dies.",
    ] if groups else []))
    return r.save(out)


def _group_summary(group, seps_by_plan, n_fails):
    """One sentence per fail group: which kind of surface quantity it follows, across measurements."""
    bests = [(name, analysis.best_separator(sep)[0]) for name, sep in seps_by_plan]
    clear = [(n, b) for n, b in bests if b is not None and b.p_value < analysis.CLEAR_P]
    aucs = " / ".join(f"{analysis.SHORT[b.feature]} {b.auc:.2f}" for _, b in bests if b is not None)
    if not clear:
        return (f"{group} fails ({n_fails} dies): no surface quantity separates them clearly in any measurement "
                f"(best AUC per measurement: {aucs}; none with p < {analysis.CLEAR_P}). "
                "This is consistent with fails unrelated to the chuck surface.")
    fams = {analysis.FAMILY[b.feature] for _, b in clear}
    if len(clear) == len(bests) and len(fams) == 1:
        fam = fams.pop()
        b0 = clear[0][1]
        return (f"{group} fails ({n_fails} dies) follow {fam} in every measurement (strongest quantity and AUC: "
                f"{aucs}). This points to {analysis.meaning(b0.feature, b0.auc, family=True)}.")
    return (f"{group} fails ({n_fails} dies): the measurements disagree on what they follow (" + "; ".join(
        f"{n}: {analysis.SHORT[b.feature]} {b.auc:.2f}" + ("" if b.p_value < analysis.CLEAR_P else ", not clear")
        for n, b in bests if b is not None) + "). Check coverage before reading this.")


def _outside_label(c, results, name, groups):
    """Failing dies outside the measured area, split by fail group when groups are declared."""
    n = c["fails_outside_coverage"]
    if not groups or n == 0:
        return n
    d = next(d for k, _, d in results if k == name)
    return f"{n} ({_fails_by_group(d[~d.covered & d.fail], groups)})"


def _group_section(r, spec, results, groups, gseps, gseps_cov, figs):
    d0 = results[0][2]
    r.h("Kinds of fail: which surface quantity each one follows")
    r.p("Each fail group is compared with the passing dies on its own. Fails of the other groups are left out "
        "of that comparison. A fail group that follows local slope points to an angle problem on the chuck; "
        "one that follows the signed distortion or the height points to a height (Z) problem. The two point to "
        "different fixes, which is why they are worth separating.")
    rows = []
    for g in groups:
        for name, _, _ in results:
            sep = gseps[name][g]
            b, runner = analysis.best_separator(sep)
            t = sep.set_index("feature").auc
            tc = gseps_cov[name][g].set_index("feature").auc
            rows.append({"fail group": g, "measurement": name,
                         "fails": int((d0.fail_group == g).sum()),
                         "strongest separator": analysis.SHORT[b.feature]
                         + ("" if b.p_value < analysis.CLEAR_P else " (not clear)"),
                         "AUC": f"{b.auc:.2f}",
                         "p": f"{b.p_value:.1e}",
                         "fails are": "higher" if b.auc > 0.5 else "lower",
                         "runner-up": f"{analysis.SHORT[runner.feature]} ({runner.auc:.2f})" if runner is not None else "",
                         "AUC local slope": _fmt_auc(t["local_slope_mrad"]),
                         "AUC distortion (signed)": _fmt_auc(t["distortion_um"]),
                         "same two, inside measured area": f"{_fmt_auc(tc['local_slope_mrad'])} / "
                                                           f"{_fmt_auc(tc['distortion_um'])}"})
    r.table(pd.DataFrame(rows))
    first = results[0][0]
    r.p(f"What the strongest separator of each group points to ({first}). 'Not clear' means p >= "
        f"{analysis.CLEAR_P}: the ranking could be chance.")
    lines = []
    for g in groups:
        b = analysis.best_separator(gseps[first][g])[0]
        if b.p_value < analysis.CLEAR_P:
            lines.append(f"{g}: {analysis.SHORT[b.feature]}, AUC {b.auc:.2f}, points to "
                         f"{analysis.meaning(b.feature, b.auc)}.")
        else:
            lines.append(f"{g}: not clear (best {analysis.SHORT[b.feature]}, AUC {b.auc:.2f}, p {b.p_value:.2f}); "
                         "no link to the chuck surface shows in this data.")
    r.bullets(lines)
    r.image(figs["gauc"], "AUC by feature for each fail group")
    r.image(figs["grates"], "fail rate of each group against local slope and distortion")

    r.p(f"Hot zones per fail group ({first}). A zone is listed when the group's fail rate there is at least "
        "twice the group's wafer average and it holds at least 3 dies of the group. n counts the passing dies "
        "and the dies of that group in the zone.")
    zrows = []
    for g in groups:
        v = analysis.group_view(d0, g)
        z = hot_zones(analysis.zone_table(v, spec.radius_mm), v.fail.mean())
        for zz in z.head(4).itertuples():
            zrows.append({"fail group": g, "zone": f"{zz.band} {zz.sector}", "n": zz.n, "fails": zz.fails,
                          "fail rate": f"{zz.fail_rate:.1%}", "vs group average": f"{zz.vs_overall:.1f}x"})
        if z.empty:
            zrows.append({"fail group": g, "zone": "none", "n": "", "fails": "", "fail rate": "",
                          "vs group average": ""})
    r.table(pd.DataFrame(zrows))

    r.p("Separation of each fail group, all quantities (AUC; below 0.5 = fails lower):")
    feats = list(analysis.FEATURES)
    mrows = []
    for g in groups:
        for name, _, _ in results:
            t = gseps[name][g].set_index("feature").auc
            mrows.append({"fail group": g, "measurement": name, **{analysis.SHORT[f]: _fmt_auc(t[f]) for f in feats}})
    r.table(pd.DataFrame(mrows))
    r.bullets([
        "These are expected mechanisms to test, not conclusions. The same bin can have other causes: probe card "
        "wear or contamination, fiber array damage, device defects, alignment or optical inspection problems.",
        "Where the chuck is both low and steep (a drooping edge, for example), height and slope rise together and "
        "both separate the fails. Then the comparison between them carries the information: look at places where "
        "they disagree, such as a bump that is steep on its flanks but high, not low, on top.",
        "A small group (fewer than about 10 dies) gives wide intervals; treat its ranking as a hint.",
    ])
