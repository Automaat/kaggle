import argparse
import gzip
import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parent.parent
EPISODES = ROOT / "replays_kaggle" / "episodes"
FIXTURES = ROOT / "replays_kaggle" / "fixtures"
PASS = {"farmer": ["PASS"], "hands": [], "market": []}


def _fixture(replay):
    return {
        "actions": [
            [entry.get("action") or PASS for entry in step]
            for step in replay["steps"][1:]
        ],
        "episode": replay["info"]["EpisodeId"],
        "rewards": replay["rewards"],
        "seed": replay["info"]["seed"],
        "teams": replay["info"]["TeamNames"],
        "version": 1,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("episodes", nargs="*")
    args = parser.parse_args()
    if args.episodes:
        paths = [
            EPISODES / f"episode-{episode}-replay.json.gz"
            for episode in args.episodes
        ]
    else:
        paths = sorted(EPISODES.glob("episode-*-replay.json.gz"))
    FIXTURES.mkdir(exist_ok=True)
    for path in paths:
        with gzip.open(path, "rt") as handle:
            replay = json.load(handle)
        fixture = _fixture(replay)
        target = FIXTURES / f"episode-{fixture['episode']}-actions.json.gz"
        payload = json.dumps(fixture, separators=(",", ":"), sort_keys=True).encode()
        target.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
