import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from replay_eval import ReplayAgent, _episode, _rewards, _seed, _submission_paths, _teams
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


def test_submission_paths_select_public_games(monkeypatch, tmp_path):
    episode = tmp_path / "episode-1-replay.json.gz"
    episode.touch()
    monkeypatch.setattr("replay_eval.EPISODES", tmp_path)
    index = tmp_path / "index.json"
    index.write_text(
        '{"1":{"submission":10,"type":"EpisodeType.EPISODE_TYPE_PUBLIC",'
        '"file":"episode-1-replay.json.gz"},'
        '"2":{"submission":10,"type":"EpisodeType.EPISODE_TYPE_VALIDATION",'
        '"file":"episode-2-replay.json.gz"}}'
    )
    monkeypatch.setattr("replay_eval.INDEX", index)

    assert _submission_paths({10}) == [episode]


def test_submission_paths_use_compact_fixture(monkeypatch, tmp_path):
    episodes = tmp_path / "episodes"
    fixtures = tmp_path / "fixtures"
    episodes.mkdir()
    fixtures.mkdir()
    fixture = fixtures / "episode-1-actions.json.gz"
    fixture.touch()
    monkeypatch.setattr("replay_eval.EPISODES", episodes)
    monkeypatch.setattr("replay_eval.FIXTURES", fixtures)
    index = tmp_path / "index.json"
    index.write_text(
        '{"1":{"episode":1,"submission":10,'
        '"type":"EpisodeType.EPISODE_TYPE_PUBLIC",'
        '"file":"episode-1-replay.json.gz"}}'
    )
    monkeypatch.setattr("replay_eval.INDEX", index)

    assert _submission_paths({10}) == [fixture]
