"""Figures. Each function returns a matplotlib Figure; nothing is shown on screen."""

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle
from scipy.spatial import ConvexHull

# Fixed colors: plans in a fixed order, pass/fail never reused for anything else.
PLAN_COLORS = ["#2a6fbb", "#d9822b", "#3a9d5d", "#8e5ea2", "#7f7f7f"]
PASS_COLOR = "#d9d9d9"
FAIL_COLORS = ["#c0392b", "#6c3483", "#b9770e", "#1f618d", "#117864"]
# Fail groups (v0.2): declared groups take these in the order declared; "other" is always gray.
GROUP_COLORS = ["#6a4ce2", "#e8590c", "#00897b", "#b8860b", "#c2185b"]
OTHER_COLOR = "#5f5f5f"
INK = "#333333"


def group_colors(groups):
    """Fixed color per fail group name: declared groups in order, then gray for other/fail."""
    out, i = {}, 0
    for g in groups:
        if g in ("other", "fail"):
            out[g] = OTHER_COLOR if g == "other" else FAIL_COLORS[0]
        else:
            out[g] = GROUP_COLORS[i % len(GROUP_COLORS)]
            i += 1
    return out


def _frame(ax, radius):
    ax.add_patch(Circle((0, 0), radius, fill=False, color="#888888", lw=1))
    ax.plot([0], [-radius], marker="^", color="#888888", ms=6)   # notch at 6 o'clock
    ax.set_aspect("equal")
    lim = radius * 1.06
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_xlabel("x (mm)", color=INK)
    ax.set_ylabel("y (mm)", color=INK)
    ax.tick_params(labelsize=8, colors=INK)


def _grid(radius, n=181):
    g = np.linspace(-radius, radius, n)
    gx, gy = np.meshgrid(g, g)
    outside = gx ** 2 + gy ** 2 > radius ** 2
    return gx, gy, outside


def _hull(ax, x, y, color):
    pts = np.column_stack([x, y])
    h = ConvexHull(pts)
    ax.add_patch(Polygon(pts[h.vertices], closed=True, fill=False, ls="--", lw=1.2, color=color))


GROUP_MARKERS = ["o", "s", "D", "v", "P"]


def _fails(ax, d, ms=26, groups=None):
    """Failing dies as black outlines. With fail groups, one marker shape per group."""
    if not groups:
        f = d[d.fail]
        ax.scatter(f.x_chuck_mm, f.y_chuck_mm, s=ms, facecolors="none", edgecolors="black", linewidths=0.9,
                   label="failing die")
        return
    i = 0
    for g in groups:
        f = d[d.fail_group == g]
        if g == "other":
            ax.scatter(f.x_chuck_mm, f.y_chuck_mm, s=ms * 0.8, marker="x", color="black", linewidths=0.9,
                       label=f"{g} fail")
            continue
        ax.scatter(f.x_chuck_mm, f.y_chuck_mm, s=ms, marker=GROUP_MARKERS[i % len(GROUP_MARKERS)],
                   facecolors="none", edgecolors="black", linewidths=0.9, label=f"{g} fail")
        i += 1


def bin_map(d, spec, title="Bin map"):
    """Without fail groups: one color per failing bin. With fail groups: one color per group."""
    fig = Figure(figsize=(6.4, 6.0), layout="constrained")
    ax = fig.subplots()
    px, py = spec.die_pitch_x_mm, spec.die_pitch_y_mm
    fail_bins = sorted(d.loc[d.fail, "bin"].unique())
    handles = [Rectangle((0, 0), 1, 1, facecolor=PASS_COLOR, label=f"pass (bin {', '.join(map(str, spec.pass_bins))})")]
    if spec.fail_groups:
        gcol = group_colors(spec.group_names())
        colors = [PASS_COLOR if g == "pass" else gcol[g] for g in d.fail_group]
        for g in spec.group_names():
            part = d[d.fail_group == g]
            if g == "other" and part.empty:
                continue
            members = sorted(part["bin"].unique()) if g == "other" else spec.fail_groups[g]
            label = f"{g}: bin {', '.join(map(str, members))} ({len(part)} dies)"
            handles.append(Rectangle((0, 0), 1, 1, facecolor=gcol[g], label=label))
    else:
        color = {b: FAIL_COLORS[i % len(FAIL_COLORS)] for i, b in enumerate(fail_bins)}
        colors = [color.get(b, PASS_COLOR) for b in d["bin"]]
        for b in fail_bins:
            n = int((d.bin == b).sum())
            handles.append(Rectangle((0, 0), 1, 1, facecolor=color[b], label=f"bin {b} ({n} dies)"))
    for r, c in zip(d.itertuples(), colors):
        ax.add_patch(Rectangle((r.x_chuck_mm - px / 2, r.y_chuck_mm - py / 2), px, py,
                               facecolor=c, edgecolor="white", lw=0.4))
    _frame(ax, spec.radius_mm)
    ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=False)
    ax.set_title(f"{title}: {len(d)} dies, {int(d.fail.sum())} failing", fontsize=11, color=INK)
    return fig


def reconstructions(results, spec, vmax=None, truth=None, quantity="slope", groups=None):
    """results: list of (plan name, Surface, die table). One panel per plan (plus truth).
    quantity: "slope" (local slope after leveling) or "distortion" (signed, after leveling)."""
    panels = list(results)
    n = len(panels) + (1 if truth is not None else 0)
    fig = Figure(figsize=(4.6 * n, 4.9), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, n))
    gx, gy, outside = _grid(spec.radius_mm)
    read = (lambda s: s.local_slope(gx, gy)) if quantity == "slope" else (lambda s: s.distortion(gx, gy))
    maps = []
    if truth is not None:
        maps.append(("True surface (demo only)", truth(gx, gy), None, None))
    for name, surf, d in panels:
        maps.append((name, read(surf), surf, d))
    if quantity == "slope":
        top = vmax or max(np.nanpercentile(np.where(outside, np.nan, m), 99) for _, m, _, _ in maps)
        lo, cmap, label = 0, "magma_r", "local slope after leveling (mrad)"
    else:
        top = vmax or max(np.nanpercentile(np.abs(np.where(outside, np.nan, m)), 99.5) for _, m, _, _ in maps)
        lo, cmap, label = -top, "RdBu_r", "distortion after leveling (um); blue = below the plane"
    for i, (ax, (name, m, surf, d)) in enumerate(zip(axes, maps)):
        m = np.where(outside, np.nan, m)
        im = ax.imshow(m, extent=[-spec.radius_mm, spec.radius_mm] * 2, origin="lower",
                       cmap=cmap, vmin=lo, vmax=top)
        if surf is not None:
            ax.plot(surf.x, surf.y, "o", ms=3.2, color=PLAN_COLORS[(i - (truth is not None)) % 5],
                    mec="white", mew=0.5, label="measured point")
            _hull(ax, surf.x, surf.y, PLAN_COLORS[(i - (truth is not None)) % 5])
        dd = d if d is not None else panels[0][2]
        _fails(ax, dd, ms=14, groups=groups)
        _frame(ax, spec.radius_mm)
        ax.set_title(name, fontsize=10, color=INK)
    fig.colorbar(im, ax=list(axes), shrink=0.8, label=label)
    what = "Local slope" if quantity == "slope" else "Distortion after leveling"
    if groups:
        axes[0].legend(loc="lower left", fontsize=7, frameon=True, framealpha=0.85, handletextpad=0.3,
                       borderpad=0.3)
        fig.suptitle(f"{what} with failing dies (marker shape = fail group); dashed line = area covered by the points",
                     fontsize=11, color=INK)
    else:
        fig.suptitle(f"{what} with failing dies (black circles); dashed line = area covered by the points",
                     fontsize=11, color=INK)
    return fig


def fail_vs_slope(quantile_tables, truth_table=None, title="Does the fail rate rise with local slope?"):
    """quantile_tables: list of (plan name, table from analysis.fail_rate_by_quantile)."""
    fig = Figure(figsize=(7.2, 4.4), layout="constrained")
    ax = fig.subplots()
    series = list(quantile_tables)
    if truth_table is not None:
        series.append(("True slope (demo only)", truth_table))
    for i, (name, t) in enumerate(series):
        c = "#000000" if name.startswith("True") else PLAN_COLORS[i % 5]
        xs = np.arange(len(t)) + 1 + (i - (len(series) - 1) / 2) * 0.08
        ax.errorbar(xs, t.fail_rate * 100, yerr=[(t.fail_rate - t.ci_low) * 100, (t.ci_high - t.fail_rate) * 100],
                    color=c, lw=2, marker="o", ms=5, capsize=3, label=name,
                    ls="--" if name.startswith("True") else "-")
    ax.set_xticks(range(1, len(series[0][1]) + 1))
    ax.set_xticklabels(["lowest 20 %", "2nd", "3rd", "4th", "highest 20 %"][:len(series[0][1])])
    ax.set_xlabel("dies grouped by local slope from each surface (equal counts)", color=INK)
    ax.set_ylabel("fail rate (%), 95 % interval", color=INK)
    ax.grid(axis="y", color="#e5e5e5")
    ax.legend(fontsize=8, frameon=False)
    ax.set_title(title, fontsize=11, color=INK)
    return fig


def _auc_bars(ax, tables, short_labels=True):
    """Grouped bars of AUC per feature, drawn from the 0.5 line so that 'fails lower' (below)
    and 'fails higher' (above) read as equally strong."""
    from .analysis import SHORT
    feats = list(tables[0][1].feature)
    w = 0.8 / len(tables)
    for i, (name, t) in enumerate(tables):
        xs = np.arange(len(feats)) + (i - (len(tables) - 1) / 2) * w
        auc = t.set_index("feature").reindex(feats)["auc"].to_numpy(float)
        ax.bar(xs, auc - 0.5, bottom=0.5, width=w * 0.9, color=PLAN_COLORS[i % 5], label=name)
    ax.axhline(0.5, color="#888888", lw=1)
    ax.set_xticks(range(len(feats)))
    labels = [SHORT[f] for f in feats] if short_labels else list(tables[0][1].label)
    ax.set_xticklabels([l.replace(" (", "\n(").replace("distance from", "distance\nfrom") for l in labels],
                       fontsize=8)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.grid(axis="y", color="#eeeeee")
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=8, colors=INK)


def separation_chart(tables, title="Which surface quantity separates failing dies?"):
    """tables: list of (plan name, separation table). Grouped bars of AUC per feature."""
    fig = Figure(figsize=(7.8, 4.4), layout="constrained")
    ax = fig.subplots()
    _auc_bars(ax, tables)
    ax.set_ylabel("AUC: failing vs passing dies", color=INK)
    ax.legend(fontsize=8, frameon=False, loc="upper center", ncol=len(tables), bbox_to_anchor=(0.5, -0.2))
    ax.set_title(f"{title}\nbars start at 0.5 (no separation); above = fails higher, below = fails lower",
                 fontsize=10, color=INK)
    return fig


def group_separation_chart(panels):
    """panels: list of (panel title, [(plan name, separation table), ...]).
    One panel per fail group, same axes, so the groups can be compared directly."""
    n = len(panels)
    cols = 2 if n > 1 else 1
    rows = int(np.ceil(n / cols))
    fig = Figure(figsize=(6.0 * cols, 3.7 * rows + 0.6), layout="constrained")
    axes = np.atleast_1d(fig.subplots(rows, cols, sharey=True)).ravel()
    for ax, (title, tables) in zip(axes, panels):
        _auc_bars(ax, tables)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
    for ax in axes[n:]:
        ax.set_visible(False)
    for ax in axes[::cols]:
        ax.set_ylabel("AUC vs passing dies", color=INK)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=len(labels), fontsize=8, frameon=False)
    fig.suptitle("Which surface quantity separates each kind of fail? Bars start at 0.5 (no separation); "
                 "above = fails higher, below = fails lower", fontsize=10.5, color=INK)
    return fig


def group_fail_rates(rows, features):
    """rows: list of (group name, [(plan name, {feature: quantile table}), ...]).
    One row of panels per fail group, one column per surface quantity."""
    from .analysis import SHORT
    nr, nc = len(rows), len(features)
    fig = Figure(figsize=(5.0 * nc, 3.1 * nr + 0.7), layout="constrained")
    axes = np.atleast_2d(fig.subplots(nr, nc, squeeze=False))
    ticks = ["lowest\n20 %", "2nd", "3rd", "4th", "highest\n20 %"]
    for r, (group, plans) in enumerate(rows):
        top = max(float(t.ci_high.max()) for _, qs in plans for t in qs.values())
        for c, feat in enumerate(features):
            ax = axes[r, c]
            for i, (name, qs) in enumerate(plans):
                t = qs[feat]
                xs = np.arange(len(t)) + 1 + (i - (len(plans) - 1) / 2) * 0.09
                ax.errorbar(xs, t.fail_rate * 100,
                            yerr=[(t.fail_rate - t.ci_low) * 100, (t.ci_high - t.fail_rate) * 100],
                            color=PLAN_COLORS[i % 5], lw=2, marker="o", ms=4.5, capsize=2.5, label=name)
            ax.set_xticks(range(1, len(t) + 1))
            ax.set_xticklabels(ticks[:len(t)], fontsize=8)
            ax.set_ylim(0, top * 100 * 1.08)
            ax.grid(axis="y", color="#eeeeee")
            ax.tick_params(labelsize=8, colors=INK)
            ax.set_title(f"{group} fails vs {SHORT[feat]}", fontsize=10, color=INK, loc="left")
            if c == 0:
                ax.set_ylabel("fail rate (%), 95 % interval", color=INK, fontsize=9)
            if r == nr - 1:
                hint = " (lowest = furthest below the plane)" if feat == "distortion_um" else ""
                ax.set_xlabel(f"dies grouped by {SHORT[feat]}{hint}", color=INK, fontsize=9)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=len(labels), fontsize=8, frameon=False)
    fig.suptitle("Fail rate of each kind of fail against local slope and against signed distortion\n"
                 "(each group vs passing dies; five equal-count groups of dies)", fontsize=10.5, color=INK)
    return fig


def sampling_error(results, true_slope):
    """Demo only: reconstructed vs true local slope at every die, per plan."""
    n = len(results)
    fig = Figure(figsize=(4.2 * n, 4.2), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, n, sharex=True, sharey=True))
    for i, (ax, (name, surf, d)) in enumerate(zip(axes, results)):
        t = true_slope(d.x_chuck_mm.to_numpy(), d.y_chuck_mm.to_numpy())
        r = d.local_slope_mrad.to_numpy()
        cov = d.covered.to_numpy()
        ax.scatter(t[cov], r[cov], s=8, color=PLAN_COLORS[i % 5], alpha=0.7, label="inside measured area")
        ax.scatter(t[~cov], r[~cov], s=10, facecolors="none", edgecolors="#555555", lw=0.7,
                   label="outside (extrapolated)")
        top = max(t.max(), r.max()) * 1.05
        ax.plot([0, top], [0, top], color="#888888", lw=1, ls=":")
        rmse = np.sqrt(np.mean((r - t) ** 2))
        ax.set_title(f"{name}\nRMS error {rmse:.3f} mrad", fontsize=10, color=INK)
        ax.set_xlabel("true local slope (mrad)", color=INK)
        ax.tick_params(labelsize=8)
    axes[0].set_ylabel("reconstructed local slope (mrad)", color=INK)
    axes[0].legend(fontsize=8, frameon=False, loc="upper left")
    return fig
