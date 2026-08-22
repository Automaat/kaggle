import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import main


def test_plant_cap_limits_new_crop_plan(monkeypatch):
    monkeypatch.setattr(main, "HERD_SPEC", "")
    monkeypatch.setattr(main, "PLANT_CAP", 1)
    tiles = [(0, 0, None), (1, 0, None), (2, 0, None)]
    plan = main._dynamic_plan(
        tiles, 0, {crop: 10_000 for crop in main.CROPS}, [], budget=10_000
    )
    assert sum(item in main.CROPS for item in plan.values()) == 1


def test_plant_cap_counts_standing_crops(monkeypatch):
    monkeypatch.setattr(main, "HERD_SPEC", "")
    monkeypatch.setattr(main, "PLANT_CAP", 1)
    planted = {"kind": "PLANT", "crop": "MELON"}
    tiles = [(0, 0, planted), (1, 0, None)]
    plan = main._dynamic_plan(
        tiles, 0, {crop: 10_000 for crop in main.CROPS}, [], budget=10_000
    )
    assert plan[(1, 0)] is None


def test_wheat_quota_precedes_marginal_crop_value(monkeypatch):
    monkeypatch.setattr(main, "HERD_SPEC", "")
    monkeypatch.setattr(main, "PLANT_CAP", 0)
    monkeypatch.setattr(main, "WHEAT_QUOTA", 2)
    tiles = [(0, 0, None), (1, 0, None), (2, 0, None)]
    plan = main._dynamic_plan(
        tiles, 0, {crop: 10_000 for crop in main.CROPS}, [], budget=10_000
    )
    assert list(plan.values()).count("WHEAT") == 2
