import json

import numpy as np
import pandas as pd
import pytest

from chuckbin import analysis, demo
from chuckbin.io import InputError, WaferSpec, load_bins, load_chuck_points, load_die_map, load_wafer_spec, to_chuck_frame
from chuckbin.surface import Surface, fit_plane
from chuckbin.wafer import generate_die_map


def test_demo_wafer_has_684_dies():
    assert len(generate_die_map(demo.DEMO_SPEC)) == 684


def test_sampling_plans_have_82_64_30_points():
    assert [len(p) for p in demo.sampling_plans().values()] == [82, 64, 30]


def test_plane_fit_recovers_tilt():
    rng = np.random.default_rng(0)
    x, y = rng.uniform(-140, 140, (2, 50))
    p = fit_plane(x, y, 1.5 + 0.02 * x - 0.01 * y)
    assert p.tx == pytest.approx(0.02) and p.ty == pytest.approx(-0.01) and p.z0 == pytest.approx(1.5)


def test_local_slope_ignores_plane():
    pts = demo.sampling_plans()["82 points (rings to edge)"]
    z = 0.03 * pts[:, 0] + 0.02 * pts[:, 1]
    s = Surface(pts[:, 0], pts[:, 1], z, smoothing=0)
    assert np.allclose(s.local_slope(np.array([0.0, 50.0]), np.array([0.0, -40.0])), 0, atol=1e-6)


def test_coverage_flags_extrapolation():
    pts = demo.sampling_plans()["64 points (8x8 grid)"]
    s = Surface(pts[:, 0], pts[:, 1], np.zeros(len(pts)))
    assert s.inside_coverage(np.array([0.0]), np.array([0.0]))[0]
    assert not s.inside_coverage(np.array([130.0]), np.array([0.0]))[0]


def test_wafer_rotation_and_offset():
    spec = WaferSpec(wafer_rotation_deg=90, wafer_offset_x_mm=1.0)
    x, y = to_chuck_frame(np.array([10.0]), np.array([0.0]), spec)
    assert x[0] == pytest.approx(1.0) and y[0] == pytest.approx(10.0)


def test_separation_finds_planted_link():
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"local_slope_mrad": rng.uniform(0, 1, 400)})
    d["fail"] = d.local_slope_mrad > 0.8
    for col in ("abs_distortion_um", "height_um", "radius_mm"):
        d[col] = rng.uniform(0, 1, 400)
    s = analysis.separation(d).set_index("feature")
    assert s.auc["local_slope_mrad"] > 0.95
    assert abs(s.auc["radius_mm"] - 0.5) < 0.15


def test_loaders_report_problems(tmp_path):
    p = tmp_path / "pts.csv"
    p.write_text("point_id,x_mm,y_mm,z_um\nP1,0,0,1\nP2,1,0,abc\n")
    with pytest.raises(InputError, match="line"):
        load_chuck_points(p)
    p.write_text("point_id,x_mm,y_mm\nP1,0,0\n")
    with pytest.raises(InputError, match="missing column"):
        load_chuck_points(p)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"diameter_mm": 300, "die_size": 5}))
    with pytest.raises(InputError, match="unknown key"):
        load_wafer_spec(spec)


def test_bins_must_match_die_map(tmp_path):
    dm = tmp_path / "dm.csv"
    dm.write_text("die_id,x_mm,y_mm\nA,0,0\nB,10,0\n")
    b = tmp_path / "bins.csv"
    b.write_text("die_id,bin\nA,1\nC,2\n")
    with pytest.raises(InputError, match="not in the die map"):
        load_bins(b, load_die_map(dm))


def test_templates_are_valid():
    from pathlib import Path
    t = Path(__file__).resolve().parent.parent / "templates"
    spec = load_wafer_spec(t / "wafer_spec_template.json")
    dm = load_die_map(t / "die_map_template.csv")
    load_bins(t / "bins_template.csv", dm)
    load_chuck_points(t / "chuck_points_template.csv")
    assert spec.pass_bins
