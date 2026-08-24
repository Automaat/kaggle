import argparse
import copy
import gzip
import json
import os
import pathlib
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from game_metrics import MetricsCollector, aggregate_reports
from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
EPISODES = ROOT / "replays_kaggle" / "episodes"
FIXTURES = ROOT / "replays_kaggle" / "fixtures"
INDEX = ROOT / "replays_kaggle" / "index.json"
TEAM = "Marcin Skalski"
PASS = {"farmer": ["PASS"], "hands": [], "market": []}


class ReplayAgent:
    def __init__(self, replay, seat):
        if "actions" in replay:
            self.actions = {
                index: copy.deepcopy(actions[seat] or PASS)
                for index, actions in enumerate(replay["actions"])
            }
        else:
            self.actions = {
                index: copy.deepcopy(replay["steps"][index + 1][seat].get("action") or PASS)
                for index in range(len(replay["steps"]) - 1)
            }

    def __call__(self, observation, _configuration=None):
        return copy.deepcopy(self.actions.get(int(observation["step"]), PASS))


def _load(path):
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def _episode(replay):
    return replay.get("episode", replay.get("info", {}).get("EpisodeId"))


def _seed(replay):
    return replay.get("seed", replay.get("info", {}).get("seed"))


def _teams(replay):
    return replay.get("teams", replay.get("info", {}).get("TeamNames", []))


def _rewards(replay):
    return replay["rewards"]


def _episode_path(episode):
    fixture = FIXTURES / f"episode-{episode}-actions.json.gz"
    if fixture.exists():
        return fixture
    return EPISODES / f"episode-{episode}-replay.json.gz"


def _available_paths():
    paths = {
        int(path.name.split("-")[1]): path
        for path in EPISODES.glob("episode-*-replay.json.gz")
    }
    paths.update({
        int(path.name.split("-")[1]): path
        for path in FIXTURES.glob("episode-*-actions.json.gz")
    })
    return [paths[episode] for episode in sorted(paths)]


def _submission_paths(submissions):
    index = json.loads(INDEX.read_text())
    paths = []
    for entry in index.values():
        if (
            entry.get("submission") not in submissions
            or not str(entry.get("type", "")).endswith("PUBLIC")
        ):
            continue
        episode = entry.get("episode")
        if episode is None:
            episode = int(entry["file"].split("-")[1])
        path = _episode_path(episode)
        if path.exists():
            paths.append(path)
    return paths


def _measured_agent(spec, collector):
    agent = load_agent(spec)
    if isinstance(agent, str):
        from kaggle_environments.envs.kaggriculture.kaggriculture import agents
        agent = agents[agent]
    return collector.wrap(agent)


def _run(job):
    candidate, path, seat = job
    replay = _load(path)
    opponent_collector = MetricsCollector()
    opponent = opponent_collector.wrap(ReplayAgent(replay, 1 - seat))
    collector = MetricsCollector()
    measured = _measured_agent(candidate, collector)
    seed = _seed(replay)
    if seat == 0:
        environment, rewards, statuses = run_match(measured, opponent, seed=seed)
    else:
        environment, rewards, statuses = run_match(opponent, measured, seed=seed)
    report = collector.finish(
        environment.steps[-1][seat].observation,
        rewards[seat],
        rewards[1 - seat],
        statuses[seat],
    )
    opponent_report = opponent_collector.finish(
        environment.steps[-1][1 - seat].observation,
        rewards[1 - seat],
        rewards[seat],
        statuses[1 - seat],
    )
    return {
        "episode": _episode(replay),
        "seat": seat,
        "original_team": _rewards(replay)[seat],
        "original_opponent": _rewards(replay)[1 - seat],
        "candidate": rewards[seat],
        "opponent": rewards[1 - seat],
        "statuses": statuses,
        "report": report,
        "opponent_report": opponent_report,
    }


def _arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", nargs="?", default="agents_1.0.x/v1_19_0_daily_routes")
    parser.add_argument("episodes", nargs="*")
    parser.add_argument("--team", default=TEAM)
    parser.add_argument("--submission", action="append", type=int, default=[])
    parser.add_argument("--minimum", type=int, default=0)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--output")
    return parser.parse_args()


def _margin(values):
    if len(values) < 2:
        return 0.0
    return 1.96 * statistics.stdev(values) / len(values) ** 0.5


def main():
    args = _arguments()
    if args.episodes:
        paths = [_episode_path(episode) for episode in args.episodes]
    elif args.submission:
        paths = _submission_paths(set(args.submission))
    else:
        paths = [
            path for path in _available_paths()
            if int(path.name.split("-")[1]) >= args.minimum
        ]
    if not paths:
        raise SystemExit("no replay files selected")
    jobs = []
    for path in paths:
        replay = _load(path)
        seats = [
            seat for seat, team in enumerate(_teams(replay))
            if team == args.team
        ]
        jobs.extend((args.candidate, path, seat) for seat in seats)
    if not jobs:
        raise SystemExit(f"team not found: {args.team}")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_run, jobs, chunksize=1))
    deltas = [row["candidate"] - row["opponent"] for row in results]
    lifts = [row["candidate"] - row["original_team"] for row in results]
    margin_lifts = [
        (row["candidate"] - row["opponent"])
        - (row["original_team"] - row["original_opponent"])
        for row in results
    ]
    fidelity = [
        row["candidate"] == row["original_team"]
        and row["opponent"] == row["original_opponent"]
        for row in results
    ]
    payload = {
        "candidate": args.candidate,
        "results": results,
        "aggregate": aggregate_reports(
            [row["report"] for row in results],
            [row["episode"] for row in results],
        ),
        "opponent_aggregate": aggregate_reports(
            [row["opponent_report"] for row in results],
            [row["episode"] for row in results],
        ),
    }
    if args.output:
        pathlib.Path(args.output).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n"
        )
    print(f"{args.candidate}: {len(results)} replay opponents")
    print(f"  fidelity    : {sum(fidelity)}/{len(fidelity)}")
    print(f"  wins        : {sum(delta > 0 for delta in deltas)}/{len(deltas)}")
    print(f"  score       : {statistics.mean(row['candidate'] for row in results):.1f}")
    print(f"  delta       : {statistics.mean(deltas):+.1f} +/- {_margin(deltas):.1f}")
    print(f"  replay lift : {statistics.mean(lifts):+.1f} +/- {_margin(lifts):.1f}")
    print(f"  margin lift : {statistics.mean(margin_lifts):+.1f} +/- {_margin(margin_lifts):.1f}")
    print(f"  failures    : {sum(status != 'DONE' for row in results for status in row['statuses'])}")
    for row in results:
        print(
            f"    {row['episode']} seat={row['seat']} "
            f"old={row['original_team']:.0f}:{row['original_opponent']:.0f} "
            f"new={row['candidate']:.0f}:{row['opponent']:.0f}"
        )
    if args.validate and not all(fidelity):
        raise SystemExit("replay fidelity failed")


if __name__ == "__main__":
    main()
