import argparse
import json
import os
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from game_metrics import MetricsCollector, aggregate_reports
from runner import load_agent, run_match


def _measured_agent(spec):
    agent = load_agent(spec)
    if not isinstance(agent, str):
        return agent
    from kaggle_environments.envs.kaggriculture.kaggriculture import agents
    return agents[agent]


def _effective_status(status, calls, expected_calls):
    if calls != expected_calls:
        return "ERROR"
    return status


def _run(job):
    agent, opponent, seed, seat = job
    collector = MetricsCollector()
    observed = collector.wrap(_measured_agent(agent))
    if seat == 0:
        environment, rewards, statuses = run_match(observed, opponent, seed=seed)
    else:
        environment, rewards, statuses = run_match(opponent, observed, seed=seed)
    final_observation = environment.steps[-1][seat].observation
    status = _effective_status(
        statuses[seat], collector.counts["calls"], len(environment.steps) - 1
    )
    return collector.finish(
        final_observation,
        rewards[seat],
        rewards[1 - seat],
        status,
    )


def _arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("agent")
    parser.add_argument("opponent", nargs="?", default="champion")
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--seed-start", type=int, default=0)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--output")
    return parser.parse_args()


def _metric(aggregate, key):
    return aggregate["metrics"][key]["mean"]


def main():
    args = _arguments()
    jobs = [
        (args.agent, args.opponent, seed, seat)
        for seed in range(args.seed_start, args.seed_start + args.seeds)
        for seat in (0, 1)
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        reports = list(pool.map(_run, jobs, chunksize=1))
    group_ids = [seed for seed in range(args.seed_start, args.seed_start + args.seeds) for _ in (0, 1)]
    aggregate = aggregate_reports(reports, group_ids)
    payload = {
        "agent": args.agent,
        "opponent": args.opponent,
        "seed_start": args.seed_start,
        "seeds": args.seeds,
        "aggregate": aggregate,
        "reports": reports,
    }
    if args.output:
        pathlib.Path(args.output).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"{args.agent} vs {args.opponent}, {args.seeds} paired seeds")
    for label, key, percent in (
        ("score", "outcome.score", False),
        ("delta", "outcome.score_delta", False),
        ("occupancy", "field.productive_occupancy", True),
        ("movement", "labour.movement_rate", True),
        ("work", "labour.work_rate", True),
        ("idle", "labour.idle_rate", True),
        ("missed water", "crops.missed_water_rate", True),
        ("missed feed", "animals.missed_feed_rate", True),
        ("missed care", "animals.missed_care_rate", True),
        ("crop to weed", "crops.crop_to_weed", False),
        ("drought death", "crops.drought_deaths", False),
        ("decayed crop", "crops.decayed_to_weed", False),
        ("decayed yield", "crops.decayed_with_yield", False),
        ("lost held", "crops.lost_held_yield_units", False),
        ("drought yield", "crops.drought_expected_yield_units", False),
        ("terminal crop", "crops.terminal_standing_units", False),
        ("discard min", "logistics.shed_discarded_units", False),
    ):
        value = _metric(aggregate, key)
        rendered = f"{value:.1%}" if percent else f"{value:.1f}"
        print(f"  {label:<14s}: {rendered}")


if __name__ == "__main__":
    main()
