import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from ladder_gate import DAYS, METRICS, OPERATIONS, PRODUCTS, _summary


def _records(rows, key):
    return [
        {
            "episode": row["episode"],
            "report": row[key],
            "won": key == "opponent_report",
        }
        for row in rows
        if row["candidate"] < row["opponent"]
    ]


def _day(report, day):
    return next(row for row in report["daily"] if row["day"] == day)


def _assets(report, day, key):
    return sum(_day(report, day)[key].values())


def _signatures(rows):
    losses = [row for row in rows if row["candidate"] < row["opponent"]]
    tests = {
        "d09 productive gap >= 10": lambda row: (
            _day(row["opponent_report"], 9)["productive_tiles"]
            - _day(row["report"], 9)["productive_tiles"] >= 10
        ),
        "d12 productive gap >= 10": lambda row: (
            _day(row["opponent_report"], 12)["productive_tiles"]
            - _day(row["report"], 12)["productive_tiles"] >= 10
        ),
        "d18 productive gap >= 10": lambda row: (
            _day(row["opponent_report"], 18)["productive_tiles"]
            - _day(row["report"], 18)["productive_tiles"] >= 10
        ),
        "d12 animal gap >= 2": lambda row: (
            _assets(row["opponent_report"], 12, "animals")
            - _assets(row["report"], 12, "animals") >= 2
        ),
        "candidate escaped >= 3": lambda row: row["report"]["animals"]["escaped"] >= 3,
        "candidate feed miss >= 10%": lambda row: (
            row["report"]["animals"]["missed_feed_rate"] >= 0.10
        ),
        "candidate care miss >= 10%": lambda row: (
            row["report"]["animals"]["missed_care_rate"] >= 0.10
        ),
    }
    return {
        label: sum(test(row) for row in losses)
        for label, test in tests.items()
    }


def _show(candidate, opponent, signatures):
    print(f"losses: {candidate['games']}")
    print("metric candidate opponent gap")
    for metric in METRICS:
        ours = candidate["metrics"][metric]
        theirs = opponent["metrics"][metric]
        print(f"{metric} {ours:.4f} {theirs:.4f} {theirs - ours:+.4f}")
    print("\nday candidate opponent gap")
    for day in DAYS:
        ours = candidate["days"][str(day)]["productive"]
        theirs = opponent["days"][str(day)]["productive"]
        print(f"d{day:02d} {ours:.1f} {theirs:.1f} {theirs - ours:+.1f}")
    print("\noperation candidate opponent gap")
    for operation in OPERATIONS:
        ours = candidate["operations"][operation]
        theirs = opponent["operations"][operation]
        print(f"{operation} {ours:.1f} {theirs:.1f} {theirs - ours:+.1f}")
    print("\nrequested sale candidate opponent gap")
    for product in PRODUCTS:
        ours = candidate["requested_sales"][product]
        theirs = opponent["requested_sales"][product]
        print(f"{product} {ours:.1f} {theirs:.1f} {theirs - ours:+.1f}")
    print("\nsignatures")
    for label, count in signatures.items():
        print(f"{label}: {count}/{candidate['games']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="+")
    parser.add_argument("--output")
    args = parser.parse_args()
    rows = [
        row
        for path in args.input
        for row in json.loads(pathlib.Path(path).read_text())["results"]
    ]
    candidate = _summary(_records(rows, "report"))
    opponent = _summary(_records(rows, "opponent_report"))
    signatures = _signatures(rows)
    result = {
        "candidate": candidate,
        "opponent": opponent,
        "signatures": signatures,
    }
    _show(candidate, opponent, signatures)
    if args.output:
        pathlib.Path(args.output).write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    main()
