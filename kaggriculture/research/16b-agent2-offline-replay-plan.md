# Agent 2.0 offline execution and replay plan

Status: execution plan for standalone experiment 39.16B.

## Goal

Run a complete local 30-day match through `kaggle-environments`, execute an
in-process Agent 2.0 action provider, compare both seat orders with frozen
1.14.0 and save deterministic gzip replays. Do not package a Kaggle submission.

Frozen comparator is 1.14.0 commit `b74a3ea`, SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

## Files

1. Add `tools/offline_executor.py` with the provider and match contracts.
2. Add `tools/run_offline_executor_smoke.py` with the registered two-seat run.
3. Add `tests/test_offline_executor.py`.
4. Add this plan.
5. Add `research/round39_16b_offline_executor.json` and deterministic gzip
   replays only after validation.
6. Append the result to `EXPERIMENTS.md`.

The experiment does not change `main.py`, frozen 1.14.0 or any submission
artifact.

## Existing seams

- `tools/runner.py:14-37` resolves callable and file agents through
  `load_agent()`.
- `tools/runner.py:40-48` runs one 720-step local match through `run_match()`.
- `tools/run_milp_rollout_probe.py:40-64` is the existing two-seat replay
  pattern and writes gzip with `mtime=0`.
- `tools/artifact.py:18-29` exposes the loaded file agent as a callable.
- `agents_2.0.x/round37_1_task_graph/agent_2/model.py:6-15` defines the source
  step fallback and removes `remainingOverageTime` from observation identity.
- `tests/test_agent_2_shell.py:186-191` is the existing complete-match test.

## Provider boundary

`OfflineActionProvider` exposes `reset()` and `act(observation) -> dict`.
`ProviderAgent` owns one provider, the last processed source step and a
canonical observation identity. The source step is `observation["step"]` with
`day * 24 + hour` as fallback. Identity is canonical sorted JSON after removing
`remainingOverageTime`, matching the existing Agent 2 shell. It resets the
provider before the first observation and whenever a different observation has
a source step less than or equal to the previous step. An exact duplicate
returns a deep copy of the cached action.

The wrapper deep-copies the observation before the provider call. It validates
only the simulator action envelope: a mapping with `farmer`, `hands` and
`market`; each value is a list; the farmer action is nonempty; every hand and
market entry is a nonempty list. The simulator remains the owner of operation
names, argument counts and game semantics. A provider exception or invalid
envelope produces a typed execution failure with the original error as cause;
it does not silently fall back to 1.14.0.

`ProviderFactory` creates a fresh provider for every game. Seat-order runs never
share provider state. The later whole-farm backend and route planner implement
this boundary directly. No Kaggle package adapter is needed.

The smoke provider loads a fresh frozen 1.14.0 callable and delegates actions.
This validates the harness and replay path only. It does not claim that Agent
2.0 is playable or better.

## Match and replay boundary

Use the existing `tools.runner.run_match()` with `episodeSteps=720`. Run seed
3,980,000 twice, with the provider in seats 0 and 1. Require both players to
finish with status `DONE` and require 720 recorded steps.

Copy `env.toJSON()` and replace its random top-level UUID `id` with a stable
SHA-256 of experiment, seed and candidate seat. Preserve all viewer fields and
steps. Serialize this canonical replay with sorted compact JSON and compress it
with gzip `mtime=0`. Store the SHA-256, byte size, candidate and comparator rewards,
statuses, `farms[seat]["money"]` from the final observation and seat order.
Require each reward to equal its final farm money. Re-read every gzip file and
require exact equality with the canonical in-memory replay.

The result JSON records the comparator identity, Python package version,
provider identity, both games and a deterministic hash that excludes elapsed
time and absolute paths. Repeating the complete registered run in a fresh
directory must produce the same canonical result and replay hashes.

## Validation

Tests cover provider construction, reset, identity without overage time,
duplicate caching, changed same-step reset, step regression, deep-copy
isolation, provider exceptions, invalid envelopes, fresh state between games,
gzip round trip, deterministic replay bytes, both seat orders, reward/final
money equality, 720-step completion and comparator hashes.

Required gates:

- both registered games finish `DONE`;
- each replay has 720 steps;
- decompressed replay equals canonical `env.toJSON()` with only `id` replaced;
- repeated replay SHA-256 values match;
- full tests and Ruff pass;
- adversarial review returns `CLEAN`.

Status is `accepted-harness-only`. Stop before a score claim. The first real
Agent 2.0 game starts only after the whole-farm backend and full-route provider
implement `OfflineActionProvider`.

## Unresolved questions

- None for the harness.
