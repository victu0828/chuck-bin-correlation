"""
Command line.

  python -m chuckbin demo [--out demo_output]
      Write synthetic demo inputs and analyze them with three sampling plans.

  python -m chuckbin analyze --points chuck_points.csv [more.csv ...] --bins bins.csv
                             --wafer-spec wafer_spec.json [--die-map die_map.csv] [--out results]
      Analyze your own data in the documented formats (docs/DATA_FORMAT.md).
      Several --points files are compared side by side, for example two sampling plans
      or the same chuck measured cold and hot.

  python -m chuckbin check --points ... --bins ... --wafer-spec ... [--die-map ...]
      Only validate the input files and print what was found.
"""

import argparse
import sys
import webbrowser
from pathlib import Path

from . import demo as demo_mod
from .io import InputError, load_bins, load_chuck_points, load_die_map, load_wafer_spec
from .pipeline import run
from .wafer import generate_die_map

DEMO_NOTE = ("DEMO DATA ONLY. Every number in this report comes from a made-up chuck surface and simulated "
             "bins (chuckbin/demo.py). It shows what the analysis does; it says nothing about any real tool or wafer.")


def _points_dict(paths):
    return {Path(p).stem: p for p in paths}


def cmd_demo(args):
    data = Path(args.out) / "demo_data"
    paths = demo_mod.write_demo_data(data)
    points = {name: paths[name] for name in demo_mod.PLAN_FILES}
    report = run(points, paths["bins"], paths["wafer_spec"], args.out, die_map_path=paths["die_map"],
                 truth=(demo_mod.true_height, demo_mod.true_local_slope, demo_mod.true_distortion),
                 title="Chuck surface vs die bin: demo with three sampling plans", demo_note=DEMO_NOTE)
    print(f"Demo inputs:  {data}\nReport:       {report}")
    return report


def cmd_analyze(args):
    report = run(_points_dict(args.points), args.bins, args.wafer_spec, args.out, die_map_path=args.die_map,
                 title=args.title)
    print(f"Report: {report}")
    return report


def fail_group_report(spec, bins):
    """Lines describing how the bins in the data fall into the declared fail groups."""
    present = set(bins["bin"])
    counts = bins["bin"].value_counts()
    if not spec.fail_groups:
        fails = sorted(b for b in present if b not in spec.pass_bins)
        return [f"fail groups none declared: failing bins {', '.join(map(str, fails)) or 'none'} "
                "are analyzed together"]
    lines = []
    for name, members in spec.fail_groups.items():
        n = int(sum(counts.get(b, 0) for b in members))
        missing = [b for b in members if b not in present]
        note = f"; bin {', '.join(map(str, missing))} not in the data" if missing else ""
        lines.append(f"fail group  {name}: bin {', '.join(map(str, members))}, {n} die{'s' if n != 1 else ''}{note}")
    grouped = set(spec.pass_bins) | {b for m in spec.fail_groups.values() for b in m}
    other = sorted(b for b in present if b not in grouped)
    n_other = int(sum(counts.get(b, 0) for b in other))
    lines.append(f"fail group  other: " + (f"bin {', '.join(map(str, other))}, {n_other} dies "
                                           "(failing bins in no declared group)" if other else "no dies"))
    return lines


def cmd_check(args):
    spec = load_wafer_spec(args.wafer_spec)
    die_map = load_die_map(args.die_map) if args.die_map else generate_die_map(spec)
    bins = load_bins(args.bins, die_map)
    print(f"wafer spec  OK: {spec.diameter_mm:g} mm, pitch {spec.die_pitch_x_mm:g} x {spec.die_pitch_y_mm:g} mm")
    print(f"die map     OK: {len(die_map)} dies" + ("" if args.die_map else " (generated from the spec)"))
    print(f"bins        OK: {len(bins)} dies, bins " + ", ".join(map(str, sorted(bins['bin'].unique()))))
    for line in fail_group_report(spec, bins):
        print(line)
    for p in args.points:
        pts = load_chuck_points(p)
        print(f"points      OK: {p}: {len(pts)} points")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="chuckbin", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the synthetic demo")
    d.add_argument("--out", default="demo_output")
    d.add_argument("--open", action="store_true", help="open the report in a browser")
    for name in ("analyze", "check"):
        a = sub.add_parser(name, help="analyze your own files" if name == "analyze" else "validate input files")
        a.add_argument("--points", nargs="+", required=True, help="chuck point CSV file(s)")
        a.add_argument("--bins", required=True)
        a.add_argument("--wafer-spec", required=True)
        a.add_argument("--die-map", help="die centers CSV; generated from the spec if omitted")
        if name == "analyze":
            a.add_argument("--out", default="results")
            a.add_argument("--title")
            a.add_argument("--open", action="store_true")
    args = ap.parse_args(argv)
    try:
        report = {"demo": cmd_demo, "analyze": cmd_analyze, "check": cmd_check}[args.cmd](args)
    except InputError as err:
        print(f"Input problem: {err}", file=sys.stderr)
        return 2
    if getattr(args, "open", False) and report:
        webbrowser.open(Path(report).resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
