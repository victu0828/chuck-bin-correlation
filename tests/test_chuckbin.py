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
    for col in ("distortion_um", "abs_distortion_um", "height_um", "radius_mm"):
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
    assert spec.fail_groups == {"optical": [3], "electrical": [5]}


# ----- v0.2: fail groups -----

def _spec_file(tmp_path, **extra):
    p = tmp_path / "spec.json"
    p.write_text(json.dumps({"diameter_mm": 300, "pass_bins": [1], **extra}))
    return p


def test_fail_groups_are_parsed(tmp_path):
    spec = load_wafer_spec(_spec_file(tmp_path, fail_groups={" optical ": [3, 4], "electrical": [5]}))
    assert spec.fail_groups == {"optical": [3, 4], "electrical": [5]}
    assert spec.group_names() == ["optical", "electrical", "other"]
    assert spec.group_of([1, 3, 4, 5, 7]) == ["pass", "optical", "optical", "electrical", "other"]


@pytest.mark.parametrize("groups, message", [
    ({"optical": [3], "electrical": [3]}, "two fail groups"),
    ({"optical": [1, 3]}, "pass_bins"),
    ({"  ": [3]}, "empty name"),
    ({"other": [3]}, "reserved"),
    ({"optical": []}, "non-empty list"),
    ({"optical": [3.5]}, "whole numbers"),
    ({"optical": "3"}, "non-empty list"),
    ([3, 5], "must be an object"),
])
def test_fail_groups_are_validated(tmp_path, groups, message):
    with pytest.raises(InputError, match=message):
        load_wafer_spec(_spec_file(tmp_path, fail_groups=groups))


def test_without_fail_groups_all_fails_form_one_group(tmp_path):
    spec = load_wafer_spec(_spec_file(tmp_path))
    assert spec.fail_groups == {}
    assert spec.group_names() == ["fail"]
    assert spec.group_of([1, 3, 7]) == ["pass", "fail", "fail"]


def test_bins_must_be_whole_numbers(tmp_path):
    dm = tmp_path / "dm.csv"
    dm.write_text("die_id,x_mm,y_mm\nA,0,0\nB,10,0\n")
    b = tmp_path / "bins.csv"
    b.write_text("die_id,bin\nA,1\nB,3.5\n")
    with pytest.raises(InputError, match="whole numbers"):
        load_bins(b, load_die_map(dm))


def test_group_view_compares_one_group_with_pass_only():
    d = pd.DataFrame({"fail_group": ["pass", "pass", "optical", "electrical", "other"]})
    d["fail"] = d.fail_group != "pass"
    v = analysis.group_view(d, "optical")
    assert list(v.fail_group) == ["pass", "pass", "optical"]
    assert list(v.fail) == [False, False, True]
    assert len(analysis.group_view(d, None)) == 5


def test_each_group_finds_its_own_quantity():
    rng = np.random.default_rng(3)
    n = 1500
    d = pd.DataFrame({"local_slope_mrad": rng.uniform(0, 1, n), "distortion_um": rng.normal(0, 1, n),
                      "height_um": rng.normal(0, 1, n), "radius_mm": rng.uniform(0, 140, n)})
    d["abs_distortion_um"] = d.distortion_um.abs()
    d["fail_group"] = np.where(d.local_slope_mrad > 0.9, "optical", np.where(d.distortion_um < -1.5, "electrical", "pass"))
    d["fail"] = d.fail_group != "pass"
    best = {g: analysis.best_separator(analysis.separation(analysis.group_view(d, g)))[0] for g in ("optical", "electrical")}
    assert best["optical"].feature == "local_slope_mrad" and best["optical"].auc > 0.9
    assert best["electrical"].feature == "distortion_um" and best["electrical"].auc < 0.1


def test_demo_has_optical_and_electrical_fails_that_follow_different_quantities():
    rng = np.random.default_rng(2026)
    dm = generate_die_map(demo.DEMO_SPEC)
    bins = demo.simulate_bins(dm, rng)
    counts = bins["bin"].value_counts()
    assert counts[demo.OPTICAL_BIN] >= 15 and counts[demo.ELECTRICAL_BIN] >= 15
    pts = demo.sampling_plans()["82 points (rings to edge)"]
    surf = Surface(pts[:, 0], pts[:, 1], demo.true_height(pts[:, 0], pts[:, 1]))
    d = analysis.die_table(dm, bins, demo.DEMO_SPEC, surf)
    best = {g: analysis.best_separator(analysis.separation(analysis.group_view(d, g)))[0] for g in ("optical", "electrical")}
    assert analysis.FAMILY[best["optical"].feature] == "angle (local slope)"
    assert analysis.FAMILY[best["electrical"].feature] == "height (Z)" and best["electrical"].auc < 0.5


def test_pipeline_runs_with_and_without_fail_groups(tmp_path):
    from chuckbin.pipeline import run
    paths = demo.write_demo_data(tmp_path / "data")
    points = {"82": paths["82 points (rings to edge)"]}
    report = run(points, paths["bins"], paths["wafer_spec"], tmp_path / "grouped", die_map_path=paths["die_map"])
    text = (tmp_path / "grouped" / "report.md").read_text(encoding="utf-8")
    assert "Kinds of fail" in text and (tmp_path / "grouped" / "fig_group_separation.png").is_file()
    assert report.is_file()
    spec = json.loads(paths["wafer_spec"].read_text(encoding="utf-8"))
    spec.pop("fail_groups")
    plain = tmp_path / "plain_spec.json"
    plain.write_text(json.dumps(spec))
    run(points, paths["bins"], plain, tmp_path / "plain", die_map_path=paths["die_map"])
    text = (tmp_path / "plain" / "report.md").read_text(encoding="utf-8")
    assert "Kinds of fail" not in text and "No fail groups declared" in text
    assert not (tmp_path / "plain" / "fig_group_separation.png").exists()
