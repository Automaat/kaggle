import argparse
import gzip
import json
import pathlib
import statistics
from collections import Counter

from policy_oracle import common_episodes, load_policy, value


PRODUCTS = (
    "WHEAT",
    "CARROT",
    "TOMATO",
    "STRAWBERRY",
    "MELON",
    "MILK",
    "WOOL",
    "EGG",
    "FERTILIZER",
)
ANIMALS = ("COW", "SHEEP", "GOOSE")


def farm_features(farm, prefix):
    crops = Counter()
    animals = Counter()
    for row in farm["tiles"]:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT":
                crops[tile["crop"]] += 1
            if tile.get("animal") in ANIMALS:
                animals[tile["animal"]] += 1
    result = {
        f"{prefix}.productive": float(sum(crops.values()) + sum(animals.values())),
        f"{prefix}.crops": float(sum(crops.values())),
        f"{prefix}.animals": float(sum(animals.values())),
        f"{prefix}.land": float(len(farm.get("unlocked_quadrants", ()))),
        f"{prefix}.money": float(farm["money"]),
    }
    result.update({f"{prefix}.crop.{item}": float(crops[item]) for item in PRODUCTS[:5]})
    result.update({f"{prefix}.animal.{item}": float(animals[item]) for item in ANIMALS})
    return result


def observation_at(replay, seat, day, hour):
    for step in replay["steps"]:
        observation = step[seat]["observation"]
        if int(observation["day"]) == day and int(observation["hour"]) == hour:
            return observation
    raise ValueError(f"missing day {day} hour {hour}")


def replay_features(path, team, checkpoints, seat=None):
    with gzip.open(path, "rt") as handle:
        replay = json.load(handle)
    if seat is None:
        seat = replay["info"]["TeamNames"].index(team)
    result = {}
    for day, hour in checkpoints:
        prefix = f"d{day:02d}h{hour:02d}"
        observation = observation_at(replay, seat, day, hour)
        mine = farm_features(observation["farms"][seat], f"{prefix}.mine")
        opponent = farm_features(observation["farms"][1 - seat], f"{prefix}.opponent")
        result.update(mine)
        result.update(opponent)
        result[f"{prefix}.gap.productive"] = (
            opponent[f"{prefix}.opponent.productive"]
            - mine[f"{prefix}.mine.productive"]
        )
        result[f"{prefix}.gap.crops"] = (
            opponent[f"{prefix}.opponent.crops"]
            - mine[f"{prefix}.mine.crops"]
        )
        result[f"{prefix}.gap.animals"] = (
            opponent[f"{prefix}.opponent.animals"]
            - mine[f"{prefix}.mine.animals"]
        )
        for item in PRODUCTS:
            result[f"{prefix}.market.inventory.{item}"] = float(
                observation["market"]["inventory"].get(item, 0)
            )
            result[f"{prefix}.market.price.{item}"] = float(
                observation["market"]["prices"].get(item, 0)
            )
    return result


def objective_value(row, objective):
    margin = value(row, "margin")
    if objective == "points":
        return 1.0 if margin > 0 else 0.5 if margin == 0 else 0.0
    return margin


def best_policy(policies, episodes, objective):
    return max(
        policies,
        key=lambda name: statistics.mean(
            objective_value(policies[name][episode], objective)
            for episode in episodes
        ),
    )


def thresholds(values):
    unique = sorted(set(values))
    return [(left + right) / 2 for left, right in zip(unique, unique[1:])]


def build_stumps(policies, features, episodes, objective, minimum):
    result = []
    for feature in next(iter(features.values())):
        for threshold in thresholds([features[episode][feature] for episode in episodes]):
            left = [episode for episode in episodes if features[episode][feature] <= threshold]
            right = [episode for episode in episodes if features[episode][feature] > threshold]
            if min(len(left), len(right)) < minimum:
                continue
            left_policy = best_policy(policies, left, objective)
            right_policy = best_policy(policies, right, objective)
            if left_policy == right_policy:
                continue
            selected = [
                policies[left_policy if episode in left else right_policy][episode]
                for episode in episodes
            ]
            result.append({
                "feature": feature,
                "threshold": threshold,
                "left": left_policy,
                "right": right_policy,
                "train": statistics.mean(
                    objective_value(row, objective) for row in selected
                ),
            })
    return sorted(result, key=lambda row: row["train"], reverse=True)


def evaluate(stump, policies, features, episodes, objective, baseline):
    selected = []
    names = Counter()
    for episode in episodes:
        name = (
            stump["left"]
            if features[episode][stump["feature"]] <= stump["threshold"]
            else stump["right"]
        )
        names[name] += 1
        selected.append(policies[name][episode])
    margins = [value(row, "margin") for row in selected]
    scores = [value(row, "score") for row in selected]
    baseline_margins = [value(policies[baseline][episode], "margin") for episode in episodes]
    baseline_scores = [value(policies[baseline][episode], "score") for episode in episodes]
    return {
        "objective": statistics.mean(
            objective_value(row, objective) for row in selected
        ),
        "wins": sum(margin > 0 for margin in margins),
        "score_lift": statistics.mean(
            score - base for score, base in zip(scores, baseline_scores)
        ),
        "margin_lift": statistics.mean(
            margin - base for margin, base in zip(margins, baseline_margins)
        ),
        "counts": names,
    }


def format_stump(stump, policies, features, episodes, objective, baseline):
    prefix = (
        f"  {stump['feature']} <= {stump['threshold']:.2f} "
        f"? {stump['left']} : {stump['right']} train={stump['train']:.1f}"
    )
    if not episodes:
        return prefix
    result = evaluate(stump, policies, features, episodes, objective, baseline)
    counts = " ".join(f"{name}={count}" for name, count in result["counts"].items())
    return (
        f"{prefix} recent_wins={result['wins']}/{len(episodes)} "
        f"score_lift={result['score_lift']:+.1f} "
        f"margin_lift={result['margin_lift']:+.1f} {counts}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", nargs="+")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--episodes", required=True)
    parser.add_argument("--team", default="Marcin Skalski")
    parser.add_argument("--checkpoints", default="0:1,0:2,0:3,1:0,3:0")
    parser.add_argument("--tail", type=int, default=11)
    parser.add_argument("--minimum", type=int, default=5)
    parser.add_argument("--top", type=int, default=12)
    args = parser.parse_args()
    policies = dict(load_policy(spec) for spec in args.policy)
    episodes = common_episodes(policies)
    checkpoints = tuple(
        tuple(int(value) for value in checkpoint.split(":"))
        for checkpoint in args.checkpoints.split(",")
        if checkpoint
    )
    root = pathlib.Path(args.episodes)
    features = {
        game: replay_features(
            root / f"episode-{game[0]}-replay.json.gz",
            args.team,
            checkpoints,
            game[1],
        )
        for game in episodes
    }
    if args.tail < 0 or args.tail >= len(episodes):
        raise SystemExit("tail must be between zero and the game count")
    split = len(episodes) - args.tail if args.tail else len(episodes)
    development = episodes[:split]
    recent = episodes[split:]
    for objective in ("points", "margin"):
        stumps = build_stumps(
            policies, features, development, objective, args.minimum
        )
        print(f"{objective}: {len(stumps)} stumps")
        for stump in stumps[:args.top]:
            print(format_stump(
                stump, policies, features, recent, objective, args.baseline
            ))


if __name__ == "__main__":
    main()
