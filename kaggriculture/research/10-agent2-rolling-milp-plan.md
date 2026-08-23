# Agent 2.0 rolling daily MILP plan

Status: executed and rejected at the strategy-seam gate.

## Objective

Solve the accepted A2a crop MILP from the current observation at the start of
every game day. Keep that solution fixed for the remaining hours of the day.
Execute its current-day crop targets through the accepted Agent 2.0 strategy
seam and repeat through day 29.

Source predecessor: `ea73017`. Frozen comparator: 1.14.0 commit `b74a3ea`,
SHA-256 `86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

## Boundary

The controller is an offline research tool. It can import SciPy and does not
enter the Kaggle submission package. The game runner injects it into the
accepted Agent 2.0 strategy seam.

The current MILP controls crop targets. Frozen 1.14.0 remains the executor for
movement, tasks, crop watering and harvest, animals, land, hiring and market
order sequencing. Its existing seed-purchase logic reacts to the MILP crop
targets. Animal, land and hire quantities are not MILP variables in this
stage.

## Daily input adapter

At the first observation of each day, convert the live state into
`OracleInput`:

- exact source step, current money and a reserve capped by current money;
- crop seeds and crop goods in the shed;
- every standing plant with exact position and biological counters;
- all current empty unlocked positions, without reservations for animals that
  do not exist yet;
- fixed remaining crop action capacity;
- the registered absolute-day wheat demand path;
- current crop storage capacity after noncrop shed contents;
- current market inventory as the named no-future-opponent base path;
- current wheat buy quote;
- fixed market slot and terminal return budgets.

The adapter does not forecast future land unlocks. The next daily solve sees
new land after it becomes available. It does not forecast future animal goods
inside crop storage. The next solve corrects the observed capacity.

## Daily execution

Call `solve_oracle()` exactly once per player day. Record solver time, status,
gap, model size, input hash, forecast terminal cash and planned current-day
crop counts.

Convert only decisions with `plant_day == current_day` into target cells.
Assign shorter-lived crops nearer the shed. Set every other current empty cell
to an explicit empty crop target, while preserving an animal that the frozen
executor is buying now. Keep the target-to-cell mapping stable during the day
and remove a target after its cell becomes occupied. Return no override only
when the solve fails.

Do not re-solve after a normal turn, purchase, movement or planting action.
The next required solve is the first observation of the next day.

## Registered rollout

Run the full 30-day season against frozen 1.14.0 on seed 3,980,000 in both
seat orders. Use a research action timeout that does not reject the slow
solver. Save:

- terminal rewards and statuses;
- all 30 daily solve records per game;
- planned and day-boundary standing crop counts;
- total solver wall time and maximum daily solve time;
- compressed complete replays and hashes.

## Gates

- exactly one solve per day through day 29;
- daily input hashes change with observed state;
- target mapping is stable within a day;
- failed solves fall back to frozen strategy;
- all selected current-day targets are on current empty unlocked cells;
- both games finish with status `DONE`;
- post-solve verification errors are empty for every successful solve;
- all tests and Ruff for changed files pass;
- adversarial review has no surviving issue;
- no statistical claim from one paired seed.

## Non-goals

- Kaggle runtime compliance;
- MILP control of animals, land or hiring;
- exact cell-level routes;
- release of Agent 2.0;
- multi-seed score significance.

## Unresolved questions

- The frozen baseline protects every cell that its current dynamic plan values
  as an animal cell, including cells for animals that do not exist. A separate
  space planner must own this transition before rolling crop control can pass.
- The frozen executor does not guarantee the MILP-selected harvest day for an
  existing crop. Released-cell targets therefore need executable task plans,
  not a count-only crop strategy.
