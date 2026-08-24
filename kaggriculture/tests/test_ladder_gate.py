import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from ladder_gate import _entries, _version


def test_version_parses_release_submission_and_rating():
    assert _version("1.19.0:55740379:843.8") == ("1.19.0", 55740379, 843.8)


def test_entries_select_public_submission_games():
    index = {
        "1": {"submission": 10, "type": "EpisodeType.EPISODE_TYPE_PUBLIC"},
        "2": {"submission": 10, "type": "EpisodeType.EPISODE_TYPE_VALIDATION"},
        "3": {"submission": 11, "type": "EpisodeType.EPISODE_TYPE_PUBLIC"},
    }

    assert _entries(index, 10) == [index["1"]]
