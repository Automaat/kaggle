import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from replay_scorecard import (
    EPISODES,
    TEAM,
    _aggregate,
    _daily,
    _daily_assets,
    _mean,
    _nested_map,
    _records,
)


ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "replays_kaggle" / "index.json"
DEFAULT_VERSIONS = (
    ("1.15.0", 55719132, 863.7),
    ("1.16.0", 55723378, 862.8),
    ("1.17.0", 55722896, 842.5),
    ("1.19.0", 55740379, 852.4),
    ("1.21.0", 55747156, 890.2),
)
DAYS = (3, 6, 9, 12, 15, 18, 21, 24, 27, 29)
OPERATIONS = (
    "WATER", "FEED", "CARE", "HARVEST", "FERTILIZE",
    "PLANT", "PICKUP", "DROP", "DIG",
)
PRODUCTS = (
    "WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON",
    "MILK", "WOOL", "EGG", "FERTILIZER",
)
METRICS = (
    "outcome.score",
    "outcome.score_delta",
    "field.productive_occupancy",
    "labour.movement_rate",
    "labour.work_rate",
    "labour.idle_rate",
    "crops.missed_water_rate",
    "animals.missed_feed_rate",
    "animals.missed_care_rate",
    "crops.crop_to_weed",
    "crops.lost_held_yield_units",
    "animals.escaped",
    "animals.lost_pending_care_units",
    "logistics.shed_overflow_exposure",
)


def _version(value):
    label, submission, rating = value.split(":", 2)
    return label, int(submission), float(rating)


def _entries(index, submission):
    return [
        entry
        for entry in index.values()
        if entry.get("submission") == submission
        and str(entry.get("type", "")).endswith("PUBLIC")
    ]


def _paths(index, submission):
    return [
        EPISODES / entry["file"]
        for entry in _entries(index, submission)
        if (EPISODES / entry["file"]).exists()
    ]


def _summary(records):
    aggregate = _aggregate(records)
    return {
        "games": len(records),
        "wins": sum(record["won"] for record in records),
        "metrics": {key: _mean(aggregate, key) for key in METRICS},
        "days": {
            str(day): {
                "owned": _daily(records, day, "owned_tiles"),
                "productive": _daily(records, day, "productive_tiles"),
                "crops": _daily_assets(records, day, "crops"),
                "animals": _daily_assets(records, day, "animals"),
                "hands": _daily(records, day, "hands_max"),
                "cash": _daily(records, day, "money_close"),
            }
            for day in DAYS
        },
        "operations": {
            operation: _nested_map(
                records, "labour", "by_operation", operation
            )
            for operation in OPERATIONS
        },
        "requested_sales": {
            product: _nested_map(
                records, "market", "by_product", f"requested_sold:{product}"
            )
            for product in PRODUCTS
        },
    }


def _opponent_records(records):
    return {
        record["episode"]: record
        for record in records
        if not record["mine"]
    }


def _dataset(index, version, team):
    label, submission, rating = version
    records = _records(_paths(index, submission), team)
    mine = [record for record in records if record["mine"]]
    opponents = _opponent_records(records)
    losses = [record for record in mine if not record["won"]]
    winning_opponents = [opponents[record["episode"]] for record in losses]
    return {
        "label": label,
        "submission": submission,
        "rating": rating,
        "all": _summary(mine),
        "losses": _summary(losses),
        "winning_opponents": _summary(winning_opponents),
        "matches": [
            {
                "episode": record["episode"],
                "opponent": record["opponent"],
                "won": record["won"],
                "score": record["report"]["outcome"]["score"],
                "opponent_score": record["report"]["outcome"]["opponent_score"],
            }
            for record in mine
        ],
    }


def _show(data):
    print("version rating games wins points score delta occupancy idle")
    for row in data:
        summary = row["all"]
        metrics = summary["metrics"]
        games = summary["games"]
        print(
            f"{row['label']:>7s} {row['rating']:6.1f} {games:5d} "
            f"{summary['wins']:4d} {summary['wins'] / max(1, games):6.1%} "
            f"{metrics['outcome.score']:8.0f} "
            f"{metrics['outcome.score_delta']:+8.0f} "
            f"{metrics['field.productive_occupancy']:8.1%} "
            f"{metrics['labour.idle_rate']:6.1%}"
        )
    print("\nloss gaps: opponent minus ours")
    print("version games score d06 d09 d12 d18 d24 plants pickup water feed")
    for row in data:
        ours = row["losses"]
        rivals = row["winning_opponents"]
        print(
            f"{row['label']:>7s} {ours['games']:5d} "
            f"{rivals['metrics']['outcome.score'] - ours['metrics']['outcome.score']:+7.0f} "
            + " ".join(
                f"{rivals['days'][str(day)]['productive'] - ours['days'][str(day)]['productive']:+5.1f}"
                for day in (6, 9, 12, 18, 24)
            )
            + f" {rivals['operations']['PLANT'] - ours['operations']['PLANT']:+6.1f}"
            + f" {rivals['operations']['PICKUP'] - ours['operations']['PICKUP']:+6.1f}"
            + f" {rivals['operations']['WATER'] - ours['operations']['WATER']:+6.1f}"
            + f" {rivals['operations']['FEED'] - ours['operations']['FEED']:+6.1f}"
        )
    print("\nloss sale gaps: opponent minus ours")
    print("version wheat carrot tomato strawberry melon milk wool egg fertilizer")
    for row in data:
        ours = row["losses"]["requested_sales"]
        rivals = row["winning_opponents"]["requested_sales"]
        print(
            f"{row['label']:>7s} "
            + " ".join(f"{rivals[item] - ours[item]:+8.1f}" for item in PRODUCTS)
        )
    repeats = {}
    for row in data:
        for match in row["matches"]:
            repeats.setdefault(match["opponent"], []).append((row["label"], match["won"]))
    print("\nrepeated opponents")
    for opponent, matches in sorted(
        repeats.items(), key=lambda item: (-len(item[1]), item[0])
    ):
        if len(matches) < 2:
            continue
        result = " ".join(f"{version}:{'W' if won else 'L'}" for version, won in matches)
        print(f"{opponent}: {result}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="append", type=_version, default=[])
    parser.add_argument("--team", default=TEAM)
    parser.add_argument("--output")
    args = parser.parse_args()
    versions = tuple(args.version) or DEFAULT_VERSIONS
    index = json.loads(INDEX.read_text())
    data = [_dataset(index, version, args.team) for version in versions]
    _show(data)
    if args.output:
        pathlib.Path(args.output).write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    main()
