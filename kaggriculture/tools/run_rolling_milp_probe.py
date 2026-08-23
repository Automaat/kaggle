import argparse
import gzip
import hashlib
import importlib.metadata
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from kaggle_environments import make

from economics.rolling_milp import RollingMilpStrategy
from runner import ROOT, load_agent


DEFAULT_PACKAGE = "agents_2.0.x/round37_1_task_graph"
DEFAULT_CHAMPION = "agents_1.0.x/v1_14_0_central_herd.py"


def _module(loaded, name):
    return next(module for module in loaded.package_modules if module.__name__ == name)


def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_hash(path):
    digest = hashlib.sha256()
    for source in sorted(path.rglob("*.py")):
        digest.update(str(source.relative_to(path)).encode())
        digest.update(b"\0")
        digest.update(source.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def create_candidate(package, time_limit, mip_rel_gap):
    loaded = load_agent(package)
    adapter = _module(loaded, "agent_2.adapter")
    strategy = _module(loaded, "agent_2.strategy")
    controller = RollingMilpStrategy(
        strategy.CropStrategy,
        time_limit=time_limit,
        mip_rel_gap=mip_rel_gap,
    )
    candidate = adapter.create_agent(strategy_factory=lambda: controller)
    return candidate, controller


def _day_boundary_crop_counts(replay, seat, day):
    step_index = min((day + 1) * 24, len(replay["steps"]) - 1)
    observation = replay["steps"][step_index][seat]["observation"]
    counts = Counter()
    for row in observation["farms"][seat]["tiles"]:
        for tile in row:
            if (
                isinstance(tile, dict)
                and tile.get("kind") == "PLANT"
                and tile.get("planted_day") == day
            ):
                counts[tile["crop"]] += 1
    return dict(sorted(counts.items()))


def _game(package, champion, seed, seat, time_limit, mip_rel_gap, replay_dir):
    candidate, controller = create_candidate(package, time_limit, mip_rel_gap)
    agents = (candidate, load_agent(champion)) if seat == 0 else (
        load_agent(champion),
        candidate,
    )
    env = make(
        "kaggriculture",
        configuration={
            "episodeSteps": 720,
            "seed": seed,
            "actTimeout": max(30, int(time_limit) + 1),
            "runTimeout": 3600,
        },
        debug=True,
    )
    env.run(list(agents))
    rewards = [state.reward for state in env.steps[-1]]
    statuses = [state.status for state in env.steps[-1]]
    replay = env.toJSON()
    replay_path = replay_dir / f"round39_9_rolling_milp_{seed}_seat_{seat}.json.gz"
    encoded = json.dumps(replay, separators=(",", ":")).encode()
    replay_path.write_bytes(gzip.compress(encoded, mtime=0))
    records = []
    for record in controller.records:
        value = asdict(record)
        value["day_boundary_crop_counts"] = _day_boundary_crop_counts(
            replay,
            seat,
            record.day,
        )
        records.append(value)
    other = 1 - seat
    return {
        "candidate_seat": seat,
        "candidate_reward": rewards[seat],
        "champion_reward": rewards[other],
        "candidate_status": statuses[seat],
        "champion_status": statuses[other],
        "solve_count": len(records),
        "solver_wall_seconds": sum(record["wall_seconds"] for record in records),
        "maximum_solve_seconds": max(
            (record["wall_seconds"] for record in records),
            default=0.0,
        ),
        "successful_solves": sum(record["success"] for record in records),
        "verified_solves": sum(
            record["success"] and not record["verification_errors"]
            for record in records
        ),
        "daily_records": records,
        "replay": str(replay_path.relative_to(ROOT)),
        "replay_sha256": _file_hash(replay_path),
    }


def run(package, champion, seed, time_limit, mip_rel_gap, replay_dir):
    games = tuple(
        _game(
            package,
            champion,
            seed,
            seat,
            time_limit,
            mip_rel_gap,
            replay_dir,
        )
        for seat in (0, 1)
    )
    differences = tuple(
        game["candidate_reward"] - game["champion_reward"] for game in games
    )
    package_path = ROOT / package
    champion_path = ROOT / champion
    return {
        "schema": 1,
        "scope": "rolling-daily-crop-milp-probe",
        "seed": seed,
        "package": package,
        "package_sha256": _tree_hash(package_path),
        "controller_sha256": _file_hash(
            Path(__file__).with_name("economics") / "rolling_milp.py"
        ),
        "oracle_sha256": _file_hash(
            Path(__file__).with_name("economics") / "milp_oracle.py"
        ),
        "champion": champion,
        "champion_sha256": _file_hash(champion_path),
        "kaggle_environments_version": importlib.metadata.version(
            "kaggle-environments"
        ),
        "time_limit": time_limit,
        "mip_rel_gap": mip_rel_gap,
        "games": games,
        "candidate_mean_reward": sum(
            game["candidate_reward"] for game in games
        )
        / len(games),
        "champion_mean_reward": sum(game["champion_reward"] for game in games)
        / len(games),
        "mean_difference": sum(differences) / len(differences),
        "wins": sum(value > 0 for value in differences),
        "ties": sum(value == 0 for value in differences),
        "statistical_score_claim": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", default=DEFAULT_PACKAGE)
    parser.add_argument("--champion", default=DEFAULT_CHAMPION)
    parser.add_argument("--seed", type=int, default=3_980_000)
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--mip-rel-gap", type=float, default=0.0)
    parser.add_argument("--output", required=True)
    parser.add_argument("--replay-dir", default=str(ROOT / "replays"))
    args = parser.parse_args()
    replay_dir = Path(args.replay_dir)
    replay_dir.mkdir(parents=True, exist_ok=True)
    result = run(
        args.package,
        args.champion,
        args.seed,
        args.time_limit,
        args.mip_rel_gap,
        replay_dir,
    )
    encoded = json.dumps(result, indent=2, sort_keys=True)
    Path(args.output).write_text(encoded + "\n")
    print(encoded)
    if any(
        game["candidate_status"] != "DONE"
        or game["champion_status"] != "DONE"
        for game in result["games"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
