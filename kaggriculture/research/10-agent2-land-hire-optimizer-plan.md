# Agent 2.0 F land and hiring optimizer plan

Status: execution plan for the standalone Stage F research optimizer.

## Objective

Build a shadow-only hourly MILP that values land and hiring against terminal
cash. Test land and hiring independently before solving their interaction. The
model uses registered executor work opportunities and capacity. It assigns no
value to theoretical unit turns that the executor cannot use.

Source predecessor: `ea73017`. The optimizer changes no live-agent action and
makes no simulator-score claim.

## Files

The plan commit adds this file.

The implementation commit adds:

1. `tools/economics/land_hire_optimizer.py`;
2. `tools/economics/run_land_hire_optimizer.py`;
3. `tests/test_economic_land_hire_optimizer.py`.

The result commit adds
`research/round39_11_land_hire_optimizer_seed_3990000.json` and updates
`EXPERIMENTS.md`.

## Model boundary

The optimizer is a SciPy research tool outside `agent_2/`. It imports accepted
A1a land prices and uses accepted A1a semantics for validation. Accepted A1b
and A1d define daily hand removal, `hires_today` reset, new-hand spawn timing
and the next-observation availability boundary.

The horizon contains every processed source step from the input step through
the input terminal step. Step 719 is never modeled. A land or hand purchase at
source step `t` cannot serve work at `t`. Land can serve registered work from
`t + 1` through the terminal step. A hired hand can serve at most one
registered work action per source step from `t + 1` through hour 23 of the same
day. It disappears before the next day.

Each unlocked quadrant contains exactly 25 tiles. The three remaining land
stages use the accepted sequential prices `$1,000`, `$2,000` and `$4,000`.
Later land stages require all earlier stages. Multiple land orders at one
source step remain sequential and become available together at the next
observation.

## Input contract

Frozen `OptimizerInput` stores:

- source and terminal processed steps;
- current cash and protected cash reserve;
- current unlocked quadrants, hands and `hires_today`;
- maximum hands per day and accepted hire-cost multiplier;
- fixed cash flow available before investment orders at every source step;
- investment order slots remaining after frozen noninvestment orders;
- existing useful work opportunities at every source step;
- useful work opportunities per active bought quadrant at every source step,
  bounded by 25 tiles;
- productive base unit capacity at every source step;
- calibrated executor capacity at every source step;
- terminal cash value per completed useful work action;
- a registered scenario name.

All horizon vectors are immutable tuples. Validation rejects wrong lengths,
invalid source boundaries, nonfinite money, a reserve above current cash,
invalid player counters, more than ten available orders, land opportunities
above 25, negative capacity and unknown scenarios.

Fixed cash flow is available before the investment subsequence at its source
step. Work value is terminal value and cannot fund an earlier purchase. This
keeps cash ordering separate from terminal payback.

## Variables and constraints

Use `scipy.optimize.milp` with sparse linear constraints.

Variables:

- binary purchase step for every remaining sequential land stage;
- binary purchase step for every possible daily hire ordinal;
- integer completed useful work by source step.

Constraints:

1. every land stage is bought at most once;
2. a later land stage requires every earlier stage and cannot precede it;
3. daily hire ordinals follow accepted Fibonacci order from current
   `hires_today`, then restart from zero on the next day;
4. a later hire ordinal requires the earlier ordinal and cannot precede it;
5. current hands and new hires never exceed the registered daily hand limit;
6. each land or hire consumes one remaining market-order slot at its purchase
   step;
7. cumulative accepted investment cost leaves the protected cash reserve
   after every ordered purchase;
8. completed work cannot exceed existing plus next-observation land work;
9. completed work cannot exceed base capacity plus active partial-day hires;
10. completed work cannot exceed calibrated executor capacity.

The objective minimizes investment cost minus terminal value of completed
useful work. Land has no residual value after the terminal step. Unused hand
turns and unused tiles have zero value.

## Arms and result contract

Solve four modes on the same input in this order:

1. baseline with no investment;
2. land-only with all hire variables disabled;
3. hire-only with all land variables disabled;
4. combined.

Frozen `OptimizerResult` contains solver status, message, gap, wall time,
model size, ordered investments, hourly projections, investment cost,
terminal work value, forecast terminal cash, baseline terminal cash,
counterfactual terminal improvement, payback status, scenario and input hash.

Orders at one source step are emitted in deterministic market order: sequential
land stages first, then sequential hire ordinals. The verifier replays each
order against accepted A1a, checks exact cost and counters, checks source-step
availability, reconstructs work and cash balances, and rejects any report that
uses more executor capacity than registered.

## Registered run

`run_land_hire_optimizer.py` registers seed `3,990,000` and one explicit
executor scenario. It includes a late current-day state so a new hand has only
partial-day capacity, blocked order hours, separate existing and incremental
land work, and a finite executor cap. It solves baseline, land-only, hire-only
and combined with a 120-second limit and zero requested MIP gap.

The JSON records the canonical input, every arm, verification errors, model
hash, accepted A1a hash and environment metadata. Two runs must match after
solver wall time is removed.

## Tests and gates

Tests cover land before any combined case:

- all three sequential prices and quadrant order;
- exactly 25 tiles per quadrant;
- same-step unavailability and next-observation availability;
- terminal land purchase with no payback;
- land-order slot and reserve rejection.

Tests then cover hiring before any combined case:

- accepted Fibonacci cost from every relevant `hires_today` value;
- current-day partial capacity at hours 0, 22 and 23;
- daily reset of hands and `hires_today`;
- same-step unavailability;
- hand limit, order slot, reserve and terminal-payback rejection.

Combined tests cover shared slots, cash ordering, land-hire capacity
interaction, a hand without useful work, land without usable capacity, and a
small hand-computed optimum. Result verification, deterministic input hashing,
infeasible and time-limited status handling are also covered.

Gates:

- signed reviewed plan commit before implementation;
- land-only and hire-only tests pass before combined tests run;
- all tests and Ruff for changed files pass;
- every successful result passes independent reconstruction and accepted A1a
  order replay;
- registered run finishes within 120 seconds with requested relative gap zero;
- repeated registered runs are deterministic after elapsed time is removed;
- no file under `agent_2/` or a live submission changes;
- signed conventional implementation commit;
- separate signed result commit.

## Non-goals

- live economy control or simulator score comparison;
- crop, feed, animal, route or layout selection;
- prediction of future opponent orders or prices;
- residual land value after day 29;
- Kaggle runtime optimization.

## Unresolved questions

None.
