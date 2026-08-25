import argparse
import json
import pathlib
import statistics


def load_policy(spec):
    name, separator, raw_path = spec.partition("=")
    if not separator or not name or not raw_path:
        raise ValueError(f"invalid policy specification: {spec}")
    payload = json.loads(pathlib.Path(raw_path).read_text())
    rows = payload["results"]
    keyed = {
        (int(row["episode"]), int(row["seat"]) if "seat" in row else None): row
        for row in rows
    }
    if len(keyed) != len(rows):
        raise ValueError(f"duplicate game key in {raw_path}")
    return name, keyed


def common_episodes(policies):
    episode_sets = [set(rows) for rows in policies.values()]
    return sorted(set.intersection(*episode_sets)) if episode_sets else []


def value(row, objective):
    if objective == "score":
        return float(row["candidate"])
    return float(row["candidate"]) - float(row["opponent"])


def summarize_policy(rows, episodes):
    scores = [float(rows[episode]["candidate"]) for episode in episodes]
    margins = [
        float(rows[episode]["candidate"]) - float(rows[episode]["opponent"])
        for episode in episodes
    ]
    return {
        "wins": sum(margin > 0 for margin in margins),
        "score": statistics.mean(scores),
        "margin": statistics.mean(margins),
    }


def summarize_oracle(policies, baseline, episodes, objective):
    selected = {
        episode: max(
            policies,
            key=lambda name: value(policies[name][episode], objective),
        )
        for episode in episodes
    }
    scores = [
        float(policies[selected[episode]][episode]["candidate"])
        for episode in episodes
    ]
    margins = [
        float(policies[selected[episode]][episode]["candidate"])
        - float(policies[selected[episode]][episode]["opponent"])
        for episode in episodes
    ]
    baseline_scores = [
        float(policies[baseline][episode]["candidate"])
        for episode in episodes
    ]
    baseline_margins = [
        float(policies[baseline][episode]["candidate"])
        - float(policies[baseline][episode]["opponent"])
        for episode in episodes
    ]
    counts = {
        name: sum(selected[episode] == name for episode in episodes)
        for name in policies
    }
    return {
        "wins": sum(margin > 0 for margin in margins),
        "score": statistics.mean(scores),
        "margin": statistics.mean(margins),
        "score_lift": statistics.mean(
            score - baseline_score
            for score, baseline_score in zip(scores, baseline_scores)
        ),
        "margin_lift": statistics.mean(
            margin - baseline_margin
            for margin, baseline_margin in zip(margins, baseline_margins)
        ),
        "counts": counts,
    }


def show_group(label, policies, baseline, episodes):
    print(f"{label}: {len(episodes)} games")
    for name, rows in policies.items():
        result = summarize_policy(rows, episodes)
        print(
            f"  {name:<8} wins={result['wins']:>2}/{len(episodes)} "
            f"score={result['score']:>9.1f} margin={result['margin']:>+9.1f}"
        )
    for objective in ("score", "margin"):
        result = summarize_oracle(policies, baseline, episodes, objective)
        counts = " ".join(
            f"{name}={count}" for name, count in result["counts"].items() if count
        )
        print(
            f"  oracle-{objective:<6} wins={result['wins']:>2}/{len(episodes)} "
            f"score={result['score']:>9.1f} margin={result['margin']:>+9.1f} "
            f"score_lift={result['score_lift']:>+8.1f} "
            f"margin_lift={result['margin_lift']:>+8.1f} {counts}"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", nargs="+")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--tail", type=int, default=0)
    args = parser.parse_args()
    policies = dict(load_policy(spec) for spec in args.policy)
    if args.baseline not in policies:
        raise SystemExit(f"unknown baseline: {args.baseline}")
    episodes = common_episodes(policies)
    if not episodes:
        raise SystemExit("no common episodes")
    if args.tail > 0:
        split = max(0, len(episodes) - args.tail)
        show_group("development", policies, args.baseline, episodes[:split])
        show_group("recent", policies, args.baseline, episodes[split:])
    show_group("all", policies, args.baseline, episodes)


if __name__ == "__main__":
    main()
