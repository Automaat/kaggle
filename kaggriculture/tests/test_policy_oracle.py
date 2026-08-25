import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from policy_oracle import common_episodes, load_policy, summarize_oracle
from policy_stump import format_stump, thresholds


def _write(path, rows):
    path.write_text(json.dumps({"results": rows}))
    return path


def test_oracle_selects_the_best_margin_per_episode(tmp_path):
    first = _write(tmp_path / "first.json", [
        {"episode": 1, "candidate": 100, "opponent": 90},
        {"episode": 2, "candidate": 80, "opponent": 100},
    ])
    second = _write(tmp_path / "second.json", [
        {"episode": 1, "candidate": 95, "opponent": 90},
        {"episode": 2, "candidate": 110, "opponent": 100},
    ])
    policies = dict((load_policy(f"first={first}"), load_policy(f"second={second}")))

    result = summarize_oracle(
        policies,
        "first",
        common_episodes(policies),
        "margin",
    )

    assert result["wins"] == 2
    assert result["margin"] == 10
    assert result["margin_lift"] == 15
    assert result["counts"] == {"first": 1, "second": 1}


def test_thresholds_use_midpoints_between_unique_values():
    assert thresholds([3, 1, 1, 5]) == [2, 4]


def test_load_policy_rejects_duplicate_game_keys(tmp_path):
    path = _write(tmp_path / "duplicate.json", [
        {"episode": 1, "seat": 0, "candidate": 100, "opponent": 90},
        {"episode": 1, "seat": 0, "candidate": 110, "opponent": 90},
    ])

    with pytest.raises(ValueError, match="duplicate game key"):
        load_policy(f"duplicate={path}")


def test_load_policy_keeps_distinct_seats(tmp_path):
    path = _write(tmp_path / "seats.json", [
        {"episode": 1, "seat": 0, "candidate": 100, "opponent": 90},
        {"episode": 1, "seat": 1, "candidate": 110, "opponent": 80},
    ])

    _, rows = load_policy(f"seats={path}")

    assert set(rows) == {(1, 0), (1, 1)}


def test_stump_format_accepts_an_empty_recent_set():
    stump = {
        "feature": "cash",
        "threshold": 48,
        "left": "urgent",
        "right": "route",
        "train": 1,
    }

    result = format_stump(stump, {}, {}, [], "margin", "route")

    assert "cash <= 48.00" in result
    assert "recent_wins" not in result
