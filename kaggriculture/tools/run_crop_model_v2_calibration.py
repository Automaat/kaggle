import argparse
import hashlib
import json
from pathlib import Path

from run_milp_ranking_calibration import PORTFOLIOS, _forecast, summarize
from runner import ROOT


SOURCE_RESULT = ROOT / "research/round39_9a_milp_ranking_calibration.json"


def _file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(
    source_path,
    time_limit=120.0,
    mip_rel_gap=0.0,
    scope="crop-model-v2-ongoing-schedules-only",
):
    source_path = Path(source_path)
    source = json.loads(source_path.read_text())
    forecasts = dict(
        _forecast(name, counts, time_limit, mip_rel_gap)
        for name, counts in PORTFOLIOS
    )
    summary = summarize(forecasts, source["games"])
    return {
        "schema": 1,
        "scope": scope,
        "source_calibration": str(source_path.relative_to(ROOT)),
        "source_calibration_sha256": _file_hash(source_path),
        "reused_simulator_games": len(source["games"]),
        "simulator_games_replayed": False,
        "forecasts": forecasts,
        **summary,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(SOURCE_RESULT))
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--mip-rel-gap", type=float, default=0.0)
    parser.add_argument(
        "--scope",
        default="crop-model-v2-ongoing-schedules-only",
    )
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    document = run(args.source, args.time_limit, args.mip_rel_gap, args.scope)
    encoded = json.dumps(document, indent=2, sort_keys=True)
    Path(args.output).write_text(encoded + "\n")
    print(encoded)
    if any(not value["success"] for value in document["forecasts"].values()):
        raise SystemExit(1)
    if any(value["verification_errors"] for value in document["forecasts"].values()):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
