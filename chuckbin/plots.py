"""Figures. Each function returns a matplotlib Figure; nothing is shown on screen."""

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle
from scipy.spatial import ConvexHull

# Fixed colors: plans in a fixed order, pass/fail never reused for anything else.
PLAN_COLORS = ["#2a6fbb", "#d9822b", "#3a9d5d", "#8e5ea2", "#7f7f7f"]
PASS_COLOR = "#d9d9d9"
FAIL_COLORS = ["#c0392b", "#6c3483", "#b9770e", "#1f618d", "#117864"]
INK = "#333333"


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


def _fails(ax, d, ms=26):
    f = d[d.fail]
    ax.scatter(f.x_chuck_mm, f.y_chuck_mm, s=ms, facecolors="none", edgecolors="black", linewidths=0.9,
               label="failing die")


def bin_map(d, spec, title="Bin map"):
    fig = Figure(figsize=(6.4, 6.0), layout="constrained")
    ax = fig.subplots()
    px, py = spec.die_pitch_x_mm, spec.die_pitch_y_mm
    fail_bins = sorted(d.loc[d.fail, "bin"].unique())
    color = {b: FAIL_COLORS[i % len(FAIL_COLORS)] for i, b in enumerate(fail_bins)}
    for r in d.itertuples():
        c = color.get(r.bin, PASS_COLOR)
        ax.add_patch(Rectangle((r.x_chuck_mm - px / 2, r.y_chuck_mm - py / 2), px, py,
                               facecolor=c, edgecolor="white", lw=0.4))
    _frame(ax, spec.radius_mm)
    handles = [Rectangle((0, 0), 1, 1, facecolor=PASS_COLOR, label=f"pass (bin {', '.join(map(str, spec.pass_bins))})")]
    for b in fail_bins:
        n = int((d.bin == b).sum())
        handles.append(Rectangle((0, 0), 1, 1, facecolor=color[b], label=f"bin {b} ({n} dies)"))
    ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=False)
    ax.set_title(f"{title}: {len(d)} dies, {int(d.fail.sum())} failing", fontsize=11, color=INK)
    return fig


def reconstructions(results, spec, vmax=None, truth=None):
    """results: list of (plan name, Surface, die table). One panel per plan (plus truth)."""
    panels = list(results)
    n = len(panels) + (1 if truth is not None else 0)
    fig = Figure(figsize=(4.6 * n, 4.9), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, n))
    gx, gy, outside = _grid(spec.radius_mm)
    maps = []
    if truth is not None:
        maps.append(("True surface (demo only)", truth(gx, gy), None, None))
    for name, surf, d in panels:
        maps.append((name, surf.local_slope(gx, gy), surf, d))
    top = vmax or max(np.nanpercentile(np.where(outside, np.nan, m), 99) for _, m, _, _ in maps)
    for i, (ax, (name, m, surf, d)) in enumerate(zip(axes, maps)):
        m = np.where(outside, np.nan, m)
        im = ax.imshow(m, extent=[-spec.radius_mm, spec.radius_mm] * 2, origin="lower",
                       cmap="magma_r", vmin=0, vmax=top)
        if surf is not None:
            ax.plot(surf.x, surf.y, "o", ms=3.2, color=PLAN_COLORS[(i - (truth is not None)) % 5],
                    mec="white", mew=0.5, label="measured point")
            _hull(ax, surf.x, surf.y, PLAN_COLORS[(i - (truth is not None)) % 5])
        dd = d if d is not None else panels[0][2]
        _fails(ax, dd, ms=14)
        _frame(ax, spec.radius_mm)
        ax.set_title(name, fontsize=10, color=INK)
    fig.colorbar(im, ax=list(axes), shrink=0.8, label="local slope after leveling (mrad)")
    fig.suptitle("Local slope with failing dies (black circles); dashed line = area covered by the points",
                 fontsize=11, color=INK)
    return fig


def fail_vs_slope(quantile_tables, truth_table=None):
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
    ax.set_title("Does the fail rate rise with local slope?", fontsize=11, color=INK)
    return fig


def separation_chart(tables):
    """tables: list of (plan name, separation table). Grouped bars of AUC per feature."""
    fig = Figure(figsize=(7.6, 4.2), layout="constrained")
    ax = fig.subplots()
    feats = list(tables[0][1].feature)
    labels = list(tables[0][1].label)
    w = 0.8 / len(tables)
    for i, (name, t) in enumerate(tables):
        xs = np.arange(len(feats)) + (i - (len(tables) - 1) / 2) * w
        ax.bar(xs, t.set_index("feature").loc[feats, "auc"], width=w * 0.92, color=PLAN_COLORS[i % 5], label=name)
    ax.axhline(0.5, color="#888888", lw=1, ls=":")
    ax.set_xticks(range(len(feats)))
    ax.set_xticklabels([l.replace(" (", "\n(") for l in labels], fontsize=8)
    ax.set_ylabel("AUC: failing vs passing dies", color=INK)
    ax.legend(fontsize=8, frameon=False, loc="upper right", ncol=len(tables))
    ax.set_ylim(0, 1.08)
    ax.set_title("Which surface quantity separates failing dies?\n"
                 "dotted line 0.5 = no separation; below 0.5 = failing dies have lower values",
                 fontsize=10, color=INK)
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
