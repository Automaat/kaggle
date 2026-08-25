import argparse
import gzip
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from game_metrics import MetricsCollector, aggregate_reports


ROOT = pathlib.Path(__file__).resolve().parent.parent
EPISODES = ROOT / "replays_kaggle" / "episodes"
TEAM = "Marcin Skalski"


def _load(path):
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def _report(replay, seat):
    collector = MetricsCollector()
    steps = replay["steps"]
    for index in range(len(steps) - 1):
        observation = steps[index][seat]["observation"]
        action = steps[index + 1][seat].get("action") or {
            "farmer": ["PASS"],
            "hands": [],
            "market": [],
        }
        collector.record(observation, action)
    final = steps[-1][seat]["observation"]
    return collector.finish(
        final,
        replay["rewards"][seat],
        replay["rewards"][1 - seat],
        steps[-1][seat].get("status", "DONE"),
    )


def _records(paths, team):
    records = []
    for path in paths:
        replay = _load(path)
        teams = replay.get("info", {}).get("TeamNames", ["?", "?"])
        episode = replay.get("info", {}).get("EpisodeId")
        for seat, name in enumerate(teams):
            records.append({
                "episode": episode,
                "team": name,
                "opponent": teams[1 - seat],
                "mine": name == team,
                "won": replay["rewards"][seat] > replay["rewards"][1 - seat],
                "report": _report(replay, seat),
            })
    return records


def _mean(aggregate, key):
    metric = aggregate["metrics"].get(key)
    return metric["mean"] if metric else 0.0


def _aggregate(records):
    return aggregate_reports(
        [record["report"] for record in records],
        [record["episode"] for record in records],
    )


def _daily_row(report, day):
    return next((row for row in report["daily"] if row["day"] == day), None)


def _daily(records, day, key):
    values = [
        row[key]
        for record in records
        if (row := _daily_row(record["report"], day)) is not None
    ]
    return sum(values) / len(values) if values else 0.0


def _daily_assets(records, day, key):
    rows = [
        row
        for record in records
        if (row := _daily_row(record["report"], day)) is not None
    ]
    return sum(sum(row[key].values()) for row in rows) / len(rows) if rows else 0.0


def _nested_map(records, section, mapping, key):
    values = [
        record["report"][section].get(mapping, {}).get(key, 0)
        for record in records
    ]
    return sum(values) / len(values) if values else 0.0


def _show(name, records, daily):
    aggregate = _aggregate(records)
    print(f"{name}: {len(records)} games")
    for label, key, percent in (
        ("score", "outcome.score", False),
        ("delta", "outcome.score_delta", False),
        ("occupancy", "field.productive_occupancy", True),
        ("movement", "labour.movement_rate", True),
        ("work", "labour.work_rate", True),
        ("idle", "labour.idle_rate", True),
        ("same tile", "labour.same_tile_work_rate", True),
        ("miss water", "crops.missed_water_rate", True),
        ("miss feed", "animals.missed_feed_rate", True),
        ("miss care", "animals.missed_care_rate", True),
        ("escaped", "animals.escaped", False),
        ("premature", "animals.premature_escapes", False),
        ("pending lost", "animals.lost_pending_care_units", False),
        ("discard min", "logistics.shed_discarded_units", False),
        ("terminal carried", "logistics.terminal_carried_units", False),
        ("terminal shed", "logistics.terminal_shed_product_units", False),
        ("crop deaths", "crops.crop_to_weed", False),
        ("lost crop units", "crops.lost_held_yield_units", False),
        ("terminal crop", "crops.terminal_standing_units", False),
        ("terminal animals", "animals.terminal_animals", False),
        ("urgent water", "labour.urgent_water_backlog_per_call", False),
        ("urgent feed", "labour.urgent_feed_backlog_per_call", False),
    ):
        value = _mean(aggregate, key)
        rendered = f"{value:.1%}" if percent else f"{value:.1f}"
        print(f"  {label:<17s} {rendered:>9s}")
    print("  day assets")
    for day in (0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 29):
        productive = _daily(records, day, "productive_tiles")
        crops = _daily_assets(records, day, "crops")
        animals = _daily_assets(records, day, "animals")
        hands = _daily(records, day, "hands_max")
        money = _daily(records, day, "money_close")
        owned = _daily(records, day, "owned_tiles")
        print(
            f"    d{day:02d} tiles={owned:5.1f} productive={productive:5.1f} "
            f"crops={crops:5.1f} animals={animals:4.1f} hands={hands:4.1f} "
            f"cash={money:8.0f}"
        )
    print("  mean operations")
    print(
        "   "
        + " ".join(
            f"{operation}={_nested_map(records, 'labour', 'by_operation', operation):.1f}"
            for operation in (
                "WATER", "FEED", "CARE", "HARVEST", "FERTILIZE",
                "PLANT", "PICKUP", "DROP", "DIG",
            )
        )
    )
    print("  mean requested sales")
    print(
        "   "
        + " ".join(
            f"{product}={_nested_map(records, 'market', 'by_product', f'requested_sold:{product}'):.1f}"
            for product in (
                "WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON",
                "MILK", "WOOL", "EGG", "FERTILIZER",
            )
        )
    )
    if daily:
        print("  daily pressure")
        for day in range(30):
            turns = _daily(records, day, "unit_turns")
            print(
                f"    d{day:02d} turns={turns:5.1f} move={_daily(records, day, 'movement'):5.1f} "
                f"work={_daily(records, day, 'work'):5.1f} idle={_daily(records, day, 'idle'):5.1f} "
                f"water={_daily(records, day, 'missed_water'):4.1f} "
                f"feed={_daily(records, day, 'missed_feed'):4.1f} "
                f"care={_daily(records, day, 'missed_care'):4.1f} "
                f"escaped={_daily(records, day, 'escaped_animals'):3.1f} "
                f"crop_lost={_daily(records, day, 'crop_to_weed'):3.1f}"
            )


def _arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("episodes", nargs="*")
    parser.add_argument("--team", default=TEAM)
    parser.add_argument("--minimum", type=int, default=0)
    parser.add_argument("--daily", action="store_true")
    return parser.parse_args()


def main():
    args = _arguments()
    if args.episodes:
        paths = [EPISODES / f"episode-{episode}-replay.json.gz" for episode in args.episodes]
    else:
        paths = sorted(EPISODES.glob("episode-*-replay.json.gz"))
        paths = [
            path for path in paths
            if int(path.name.split("-")[1]) >= args.minimum
        ]
    if not paths:
        raise SystemExit("no replay files selected")
    records = _records(paths, args.team)
    mine = [record for record in records if record["mine"]]
    if not mine:
        raise SystemExit(f"team not found: {args.team}")
    all_opponents = [record for record in records if not record["mine"]]
    losses = [record for record in mine if not record["won"]]
    wins = [record for record in mine if record["won"]]
    loss_episodes = {record["episode"] for record in losses}
    opponents = [
        record for record in records
        if not record["mine"] and record["episode"] in loss_episodes
    ]
    _show("team", mine, args.daily)
    if wins:
        _show("team wins", wins, args.daily)
    if losses:
        _show("team losses", losses, args.daily)
    if opponents:
        _show("winning opponents", opponents, args.daily)
    if all_opponents:
        _show("all opponents", all_opponents, False)


if __name__ == "__main__":
    main()
