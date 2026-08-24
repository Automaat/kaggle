import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from replay_eval import ReplayAgent, _episode, _rewards, _seed, _teams
from replay_scorecard import _daily_assets


def test_replay_agent_uses_next_step_action():
    replay = {
        "steps": [
            [{}, {}],
            [{"action": {"farmer": ["MOVE_E"], "hands": [], "market": []}}, {}],
            [{"action": {"farmer": ["PASS"], "hands": [], "market": []}}, {}],
        ]
    }
    agent = ReplayAgent(replay, 0)

    assert agent({"step": 0})["farmer"] == ["MOVE_E"]
    assert agent({"step": 1})["farmer"] == ["PASS"]


def test_replay_agent_uses_compact_fixture():
    replay = {
        "actions": [
            [
                {"farmer": ["MOVE_W"], "hands": [], "market": []},
                {"farmer": ["PASS"], "hands": [], "market": []},
            ]
        ],
        "episode": 9,
        "rewards": [10, 20],
        "seed": 30,
        "teams": ["A", "B"],
    }
    agent = ReplayAgent(replay, 0)

    assert agent({"step": 0})["farmer"] == ["MOVE_W"]
    assert _episode(replay) == 9
    assert _rewards(replay) == [10, 20]
    assert _seed(replay) == 30
    assert _teams(replay) == ["A", "B"]


def test_daily_assets_skips_missing_days():
    records = [
        {"report": {"daily": [{"day": 0, "crops": {"WHEAT": 3}}]}},
        {"report": {"daily": []}},
    ]

    assert _daily_assets(records, 0, "crops") == 3
    assert _daily_assets(records, 1, "crops") == 0
