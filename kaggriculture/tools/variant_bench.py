import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bench import _one, _print, summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--setting", action="append", required=True)
    parser.add_argument("--opponent", default="champion")
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--seeds", type=int, required=True)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    candidates = [f"variant:{setting}" for setting in args.setting]
    jobs = [
        (candidate, args.opponent, seed)
        for candidate in candidates
        for seed in range(args.seed_start, args.seed_start + args.seeds)
    ]
    if args.workers == 1:
        raw = [_one(job) for job in jobs]
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            raw = list(pool.map(_one, jobs, chunksize=1))
    summaries = []
    for index, candidate in enumerate(candidates):
        start = index * args.seeds
        result = summarize(candidate, args.opponent, raw[start:start + args.seeds])
        summaries.append(result)
        _print(result)
        print()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summaries, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
