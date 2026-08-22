import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path

from runner import load_agent, run_match


MOVES = {
    "NORTH": (0, -1),
    "SOUTH": (0, 1),
    "EAST": (1, 0),
    "WEST": (-1, 0),
}


def _distance(left, right):
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def _frozen_score(module, candidate, tasks, taken, unit_index, targets):
    features = module["_route_rl_features"](
        candidate[:-1], tasks, taken, unit_index, targets
    )
    return sum(
        weight * value for weight, value in zip(module["ROUTE_RL_WEIGHTS"], features)
    )


def _candidate_action(module, candidate, position):
    _index, _priority, x, y, task, _raw_distance, _distance_value, _zone, _safe = candidate
    return module["_step_toward"](position, (x, y)) or module["_act"](*task)


def _next_position(position, action):
    delta = MOVES.get(action[0])
    if delta is None:
        return position
    return position[0] + delta[0], position[1] + delta[1]


class RouteProbe:
    def __init__(self, module, seed, seat):
        self.module = module
        self.seed = seed
        self.seat = seat
        self.original = module["_route_rl_choice"]
        self.states = {}
        self.events = []
        self.pair_swaps = []
        self.current = None
        self.seen = set()
        self.calls = []
        self.pending_returns = collections.defaultdict(dict)
        self.last_day = None
        self.last_units = None
        module["_route_rl_choice"] = self.choose

    def begin(self, obs):
        farm = obs["farms"][obs["player"]]
        units = [tuple(farm["farmer"])] + [tuple(pos) for pos in farm.get("hands", [])]
        day_break = self.last_day is not None and obs["day"] != self.last_day
        unit_break = self.last_units is not None and len(units) != self.last_units
        if day_break or unit_break:
            for state in self.states.values():
                state["continuous"] = False
        self.current = {
            "step": obs.get("step", obs["day"] * 24 + obs["hour"]),
            "day": obs["day"],
            "hour": obs["hour"],
            "units": units,
            "inventories": list(obs["private"].get("inventories", [])),
        }
        self.seen = set()
        self.calls = []
        self.last_day = obs["day"]
        self.last_units = len(units)

    def _reason(self, state, chosen, old_candidates, same_safe, same_priority):
        if state is None:
            return "no_old_target"
        old_target = state["target"]
        chosen_target = (chosen[2], chosen[3])
        if old_target == chosen_target:
            return "same_target"
        if not state["continuous"]:
            return "selector_interruption"
        if not old_candidates:
            return "old_target_missing"
        if not same_safe:
            return "safe_class_change"
        if not same_priority:
            return "priority_change"
        return "discretionary_switch"

    def _path_data(self, chosen, position, candidates, chosen_action):
        target = chosen[2], chosen[3]
        if chosen[1] == 0 or chosen[5] == 0:
            return None
        x_changes = position[0] != target[0]
        y_changes = position[1] != target[1]
        if not x_changes or not y_changes or chosen_action[0] not in MOVES:
            return None
        possible = []
        if x_changes:
            possible.append(["EAST"] if position[0] < target[0] else ["WEST"])
        if y_changes:
            possible.append(["SOUTH"] if position[1] < target[1] else ["NORTH"])
        alternative = next(action for action in possible if action != chosen_action)
        frozen_position = _next_position(position, chosen_action)
        alternative_position = _next_position(position, alternative)
        frozen_tasks = sorted(
            {candidate[4][0] for candidate in candidates if (candidate[2], candidate[3]) == frozen_position}
        )
        alternative_tasks = sorted(
            {candidate[4][0] for candidate in candidates if (candidate[2], candidate[3]) == alternative_position}
        )
        return {
            "frozen_step": chosen_action[0],
            "alternative_step": alternative[0],
            "frozen_next": frozen_position,
            "alternative_next": alternative_position,
            "frozen_next_tasks": frozen_tasks,
            "alternative_next_tasks": alternative_tasks,
            "opportunity": bool(alternative_tasks and not frozen_tasks),
        }

    def choose(self, player, step, candidates, tasks, taken, unit_index, targets):
        selected_index = self.original(
            player, step, candidates, tasks, taken, unit_index, targets
        )
        chosen = next(candidate for candidate in candidates if candidate[0] == selected_index)
        position = self.current["units"][unit_index]
        state = self.states.get(unit_index)
        old_target = state["target"] if state is not None else None
        old_candidates = [
            candidate for candidate in candidates if (candidate[2], candidate[3]) == old_target
        ]
        same_safe_candidates = [
            candidate for candidate in old_candidates if candidate[-1] == chosen[-1]
        ]
        comparable_old = [
            candidate for candidate in same_safe_candidates if candidate[1] == chosen[1]
        ]
        best_old = None
        if comparable_old:
            best_old = max(
                comparable_old,
                key=lambda candidate: _frozen_score(
                    self.module, candidate, tasks, taken, unit_index, targets
                ),
            )
        chosen_target = chosen[2], chosen[3]
        chosen_score = _frozen_score(
            self.module, chosen, tasks, taken, unit_index, targets
        )
        current_old_distance = _distance(position, old_target) if old_target is not None else None
        continuous = bool(state is not None and state["continuous"])
        initial_old_distance = state["initial_distance"] if continuous else None
        old_progress = (
            max(0, initial_old_distance - current_old_distance)
            if initial_old_distance is not None else None
        )
        shared_progress = None
        abandoned_progress = None
        if old_progress is not None and chosen_target != old_target:
            shared_progress = max(
                0,
                _distance(state["start_position"], chosen_target)
                - _distance(position, chosen_target),
            )
            abandoned_progress = max(0, old_progress - shared_progress)
        chosen_action = _candidate_action(self.module, chosen, position)
        old_action = (
            _candidate_action(self.module, best_old, position) if best_old is not None else None
        )
        reason = self._reason(
            state, chosen, old_candidates, bool(same_safe_candidates), bool(comparable_old)
        )
        event = {
            "seed": self.seed,
            "seat": self.seat,
            "step": step,
            "day": self.current["day"],
            "hour": self.current["hour"],
            "unit": unit_index,
            "position": position,
            "old_target": old_target,
            "new_target": chosen_target,
            "old_task": state["task"] if state is not None else None,
            "new_task": chosen[4],
            "priority": chosen[1],
            "safe_class": chosen[-1],
            "old_target_valid": bool(old_candidates),
            "same_safe_class": bool(same_safe_candidates),
            "same_priority": bool(comparable_old),
            "continuous": continuous,
            "initial_old_distance": initial_old_distance,
            "current_old_distance": current_old_distance,
            "old_progress": old_progress,
            "shared_progress": shared_progress,
            "abandoned_progress": abandoned_progress,
            "new_distance": chosen[5],
            "score_gap": (
                chosen_score
                - _frozen_score(self.module, best_old, tasks, taken, unit_index, targets)
                if best_old is not None else None
            ),
            "reason": reason,
            "target_changed": old_target is not None and old_target != chosen_target,
            "task_changed": state is not None and tuple(state["task"]) != tuple(chosen[4]),
            "selected_action": chosen_action,
            "old_action": old_action,
            "selection_changes_action": old_action is not None and old_action != chosen_action,
            "path": self._path_data(chosen, position, candidates, chosen_action),
            "return_after_steps": None,
        }
        pending = self.pending_returns[unit_index].pop(chosen_target, None)
        if pending is not None:
            pending["return_after_steps"] = step - pending["step"]
        if event["target_changed"]:
            self.pending_returns[unit_index][old_target] = event
        self.events.append(event)
        self.calls.append({
            "unit": unit_index,
            "chosen": chosen,
            "candidates": candidates,
            "tasks": tasks,
            "taken": set(taken),
            "targets": dict(targets),
        })
        self.seen.add(unit_index)
        if state is None or chosen_target != old_target or not continuous:
            initial_distance = chosen[5]
            start_position = position
        else:
            initial_distance = state["initial_distance"]
            start_position = state["start_position"]
        self.states[unit_index] = {
            "target": chosen_target,
            "task": chosen[4],
            "initial_distance": initial_distance,
            "start_position": start_position,
            "last_distance": chosen[5],
            "last_step": step,
            "continuous": True,
        }
        return selected_index

    def _candidate_for_unit(self, source, unit_index, task_index, zone):
        priority, x, y, task = source["tasks"][task_index]
        carried = (
            self.current["inventories"][unit_index]
            if unit_index < len(self.current["inventories"]) else {}
        )
        if not self.module["_can_do"](*task, carried):
            return None
        protected = self.module["_protected_underfoot_tasks"](
            source["tasks"], self.current["units"], self.current["inventories"]
        )
        if protected.get(task_index, unit_index) != unit_index:
            return None
        position = self.current["units"][unit_index]
        raw_distance = _distance(position, (x, y))
        distance = raw_distance
        if zone is not None and zone != unit_index and priority > 0:
            distance += self.module["ZONE_PENALTY"]
        key = self.module["_task_key"](priority, distance)
        if self.module["UNDERFOOT"] and distance == 0 and priority > 0:
            key = (0, 1, 0)
        if priority == 0:
            safe_class = (0, 0)
        elif key[0] == 0:
            safe_class = (0, 1)
        else:
            safe_class = (key[0], 0)
        return (
            task_index, priority, x, y, task, raw_distance, distance, zone, safe_class
        )

    def _measure_pair_swaps(self):
        for earlier_index, earlier in enumerate(self.calls):
            first = earlier["chosen"]
            for later in self.calls[earlier_index + 1:]:
                second = later["chosen"]
                if first[1] == 0 or first[1] != second[1]:
                    continue
                second_for_first = next(
                    (
                        candidate for candidate in earlier["candidates"]
                        if candidate[0] == second[0]
                    ),
                    None,
                )
                first_for_second = self._candidate_for_unit(
                    later, later["unit"], first[0], first[7]
                )
                if second_for_first is None or first_for_second is None:
                    continue
                if second_for_first[-1] != first[-1] or first_for_second[-1] != second[-1]:
                    continue
                if min(
                    first[5], second[5], second_for_first[5], first_for_second[5]
                ) == 0:
                    continue
                saving = (
                    first[5] + second[5] - second_for_first[5] - first_for_second[5]
                )
                if saving < 2:
                    continue
                first_current_score = _frozen_score(
                    self.module, first, earlier["tasks"], earlier["taken"],
                    earlier["unit"], earlier["targets"],
                )
                first_swapped_score = _frozen_score(
                    self.module, second_for_first, earlier["tasks"], earlier["taken"],
                    earlier["unit"], earlier["targets"],
                )
                second_current_score = _frozen_score(
                    self.module, second, later["tasks"], later["taken"],
                    later["unit"], later["targets"],
                )
                second_swapped_score = _frozen_score(
                    self.module, first_for_second, later["tasks"], later["taken"],
                    later["unit"], later["targets"],
                )
                first_position = self.current["units"][earlier["unit"]]
                second_position = self.current["units"][later["unit"]]
                current_actions = [
                    _candidate_action(self.module, first, first_position),
                    _candidate_action(self.module, second, second_position),
                ]
                swapped_actions = [
                    _candidate_action(self.module, second_for_first, first_position),
                    _candidate_action(self.module, first_for_second, second_position),
                ]
                if current_actions == swapped_actions:
                    continue
                score_delta = (
                    first_swapped_score + second_swapped_score
                    - first_current_score - second_current_score
                )
                self.pair_swaps.append({
                    "seed": self.seed,
                    "seat": self.seat,
                    "step": self.current["step"],
                    "day": self.current["day"],
                    "first_unit": earlier["unit"],
                    "second_unit": later["unit"],
                    "first_task": first[4],
                    "second_task": second[4],
                    "priority": first[1],
                    "distance_saving": saving,
                    "score_delta": score_delta,
                    "score_safe": score_delta >= 0,
                    "current_actions": current_actions,
                    "swapped_actions": swapped_actions,
                })

    def finish(self, action):
        self._measure_pair_swaps()
        operations = [action["farmer"]] + list(action.get("hands", []))
        for event in reversed(self.events):
            if event["step"] != self.current["step"]:
                break
            operation = operations[event["unit"]]
            event["actual_action"] = operation
            event["prediction_exact"] = operation == event["selected_action"]
        for unit_index, state in self.states.items():
            if unit_index not in self.seen:
                state["continuous"] = False


def _traced_agent(agent, probe, trace):
    def wrapped(obs):
        if probe is not None:
            probe.begin(obs)
        action = agent(obs)
        if probe is not None:
            probe.finish(action)
        trace.append(action)
        return action

    return wrapped


def _run(agent_path, seed, seat, instrumented):
    candidate = load_agent(agent_path)
    opponent = load_agent(agent_path)
    probe = RouteProbe(candidate.__globals__, seed, seat) if instrumented else None
    trace = []
    traced = _traced_agent(candidate, probe, trace)
    players = [traced, opponent] if seat == 0 else [opponent, traced]
    _environment, rewards, statuses = run_match(*players, seed=seed)
    payload = json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()
    return {
        "trace": trace,
        "trace_sha256": hashlib.sha256(payload).hexdigest(),
        "rewards": rewards,
        "statuses": statuses,
        "events": probe.events if probe is not None else [],
        "pair_swaps": probe.pair_swaps if probe is not None else [],
    }


def _quantiles(values):
    ordered = sorted(values)
    if not ordered:
        return {}
    return {
        "min": ordered[0],
        "p25": ordered[(len(ordered) - 1) // 4],
        "median": ordered[(len(ordered) - 1) // 2],
        "p75": ordered[3 * (len(ordered) - 1) // 4],
        "max": ordered[-1],
    }


def _summary(events, comparisons, pair_swaps):
    reasons = collections.Counter(event["reason"] for event in events)
    tasks = collections.Counter(
        event["new_task"][0] for event in events if event["target_changed"]
    )
    days = collections.Counter(
        str(event["day"]) for event in events if event["target_changed"]
    )
    eligible = [
        event for event in events
        if event["reason"] == "discretionary_switch"
        and event["priority"] > 0
        and (event["abandoned_progress"] or 0) >= 1
        and event["current_old_distance"] > 0
        and event["new_distance"] > 0
    ]
    path_opportunities = [
        event for event in events if event["path"] and event["path"]["opportunity"]
    ]
    score_safe_swaps = [swap for swap in pair_swaps if swap["score_safe"]]
    return {
        "selector_calls": len(events),
        "target_changes": sum(event["target_changed"] for event in events),
        "task_changes": sum(event["task_changed"] for event in events),
        "selection_action_changes": sum(event["selection_changes_action"] for event in events),
        "prediction_mismatches": sum(not event.get("prediction_exact", False) for event in events),
        "reasons": dict(reasons),
        "switches_by_new_task": dict(tasks),
        "switches_by_day": dict(days),
        "sunk_walk_hysteresis_opportunities": len(eligible),
        "sunk_walk_action_changes": sum(event["selection_changes_action"] for event in eligible),
        "sunk_walk_returned_later": sum(event["return_after_steps"] is not None for event in eligible),
        "sunk_walk_progress": _quantiles(
            [event["abandoned_progress"] for event in eligible]
        ),
        "sunk_walk_score_gap": _quantiles(
            [event["score_gap"] for event in eligible]
        ),
        "equal_length_path_opportunities": len(path_opportunities),
        "equal_length_path_by_task": dict(
            collections.Counter(event["new_task"][0] for event in path_opportunities)
        ),
        "pair_swap_candidates": len(pair_swaps),
        "pair_swap_steps": len({
            (swap["seed"], swap["seat"], swap["step"]) for swap in pair_swaps
        }),
        "pair_swap_distance_saving": _quantiles([
            swap["distance_saving"] for swap in pair_swaps
        ]),
        "score_safe_pair_swaps": len(score_safe_swaps),
        "score_safe_pair_steps": len({
            (swap["seed"], swap["seat"], swap["step"]) for swap in score_safe_swaps
        }),
        "score_safe_pair_distance_saving": _quantiles([
            swap["distance_saving"] for swap in score_safe_swaps
        ]),
        "equivalence": {
            "games": len(comparisons),
            "exact_action_traces": sum(item["exact_action_trace"] for item in comparisons),
            "exact_rewards": sum(item["exact_rewards"] for item in comparisons),
            "exact_statuses": sum(item["exact_statuses"] for item in comparisons),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default="champion")
    parser.add_argument("--seed-start", type=int, default=3800000)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--output", type=Path, default=Path("research/round38_switch_diagnostics.json"))
    parser.add_argument("--events", type=Path, default=Path("research/round38_switch_events.jsonl.gz"))
    parser.add_argument("--pair-events", type=Path, default=Path("research/round38_pair_events.jsonl.gz"))
    args = parser.parse_args()

    events = []
    pair_swaps = []
    comparisons = []
    for seed in range(args.seed_start, args.seed_start + args.seeds):
        for seat in (0, 1):
            baseline = _run(args.agent, seed, seat, False)
            instrumented = _run(args.agent, seed, seat, True)
            events.extend(instrumented["events"])
            pair_swaps.extend(instrumented["pair_swaps"])
            comparison = {
                "seed": seed,
                "seat": seat,
                "baseline_trace_sha256": baseline["trace_sha256"],
                "instrumented_trace_sha256": instrumented["trace_sha256"],
                "exact_action_trace": baseline["trace"] == instrumented["trace"],
                "exact_rewards": baseline["rewards"] == instrumented["rewards"],
                "exact_statuses": baseline["statuses"] == instrumented["statuses"],
            }
            comparisons.append(comparison)
            print(
                seed,
                seat,
                comparison["exact_action_trace"],
                len(instrumented["events"]),
            )

    args.events.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.events, "wt", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")
    with gzip.open(args.pair_events, "wt", encoding="utf-8") as handle:
        for swap in pair_swaps:
            handle.write(json.dumps(swap, sort_keys=True, separators=(",", ":")) + "\n")
    result = {
        "baseline": args.agent,
        "seed_start": args.seed_start,
        "seeds": args.seeds,
        "seats": [0, 1],
        "summary": _summary(events, comparisons, pair_swaps),
        "comparisons": comparisons,
        "events_file": str(args.events),
        "events_sha256": hashlib.sha256(args.events.read_bytes()).hexdigest(),
        "pair_events_file": str(args.pair_events),
        "pair_events_sha256": hashlib.sha256(args.pair_events.read_bytes()).hexdigest(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result["summary"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
