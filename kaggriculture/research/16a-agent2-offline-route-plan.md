# Agent 2.0 offline complete-route plan

Status: execution plan for standalone experiment 39.16A.

## Objective

Build a deterministic offline planner that assigns and orders the complete
current-day task set across all existing units. Minimize movement plus executed
actions. Keep a committed route until an exact precondition changes. Model
shed pickup, carried goods, final drop and the simulator's shared-cell movement
rule.

This experiment does not connect the planner to Kaggle observations and does
not play a game. Frozen comparator 1.14.0 remains commit `b74a3ea`, SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

## Explored source contracts

The 1.14.0 agent rebuilds work each turn, assigns one target per unit with a
priority and distance heuristic, and stores only the target position. Its
daily zones are preferences. It does not preserve a complete ordered route.

The Agent 2.0 task graph preserves day, source order, operation, item and an
ordinal identifier. It has no dependency, deadline, resource or execution
contract.

The accepted exact ledgers and simulator 1.32.7 define these route facts:

- one cardinal movement or tile operation consumes one unit turn;
- movement outside the board is a no-op and movement onto locked land is legal;
- units can share a cell, so routes have no collision exclusion;
- matching animal placement resolves before shed placement;
- shed pickup and drop require one of four central access cells;
- purchases and hires happen after unit actions and cannot serve that turn;
- missing hand actions are no-ops and excess actions do not execute;
- step 718 is the last processed action and day 29 is a full game day.

## Files

1. Add `tools/routing/offline_route_planner.py`.
2. Add `tests/test_offline_route_planner.py`.
3. Add `tools/routing/run_offline_route_planner.py`.
4. Add `research/round39_16a_offline_routes.json` after validation.
5. Append the registered result to `EXPERIMENTS.md`.

No live agent, Kaggle adapter, exact ledger or 1.14.0 file changes.

## Typed input

All public inputs and outputs are frozen dataclasses with tuple storage.

`RouteTask` stores a unique identifier, board position, one exact action,
priority, relative completion deadline, dependency identifiers, required item
counts, produced item counts, a precondition fingerprint and an effect
fingerprint. A dependency edge makes both tasks one assignment component.

`RouteUnit` stores unit identifier, position and ordered carried inventory.

`RouteProblem` stores source step, board size, units, shed stock, shed capacity,
current task tuple, maximum remaining commands per unit and the exact route
precondition fingerprint. It rejects duplicate identifiers, missing or cyclic
dependencies, invalid positions, unsupported actions, resource names and
inconsistent day boundaries.

All route fingerprints use the accepted domain-separated canonical SHA-256
function. The caller owns conversion from a live observation or an economic
intent. The planner does not infer tasks from a board.

## Solver

For at most 12 tasks, use exact dynamic programming:

1. form undirected assignment components from dependency edges;
2. enumerate every component-closed subset for every unit;
3. compute the minimum feasible precedence-constrained route for that subset;
4. insert the best central access cell and one pickup per required item type;
5. append the nearest access cell and one `DROP` when projected carried stock
   remains;
6. partition all tasks across units with shed stock and per-unit command limits;
7. select lexicographically by total movement plus actions, maximum unit load,
   route identifiers and command sequence.

The route dynamic program tracks visited tasks, last position and elapsed
commands. A task completes after its action. Its dependency must already be
visited and its completion must not exceed its relative deadline.

Required stock is conservative: every shortage against starting carried stock
is picked up before leaving the shed. Produced items do not satisfy a later
requirement in 39.16A. This preserves feasibility but can add pickup work.

For more than 12 tasks, use deterministic component insertion. The result marks
`optimal=False`. It must still satisfy dependencies, shed stock, deadlines and
command limits or return `RouteFailure` with no partial executable plan.

The primary objective counts both movement and actions. All complete tasks are
mandatory. There is no priority penalty for dropping work. Priority is a stable
tie-break after feasibility and deadlines.

## Output and execution

`RoutePlan` contains one `UnitRoute` per unit, the exact ordered task IDs,
synthetic pickup and drop stops, every executable command, movement count,
action count, maximum unit load, total cost, optimal flag, collision policy,
problem fingerprint and route precondition fingerprint.

Every command stores expected pre-position, action, expected post-position,
task or synthetic stop identifier and effect fingerprint. A verifier replays
positions, resources, dependencies, deadlines, task coverage and shed totals.
It rejects any plan that depends only on solver bookkeeping.

`RouteExecutor` stores the accepted plan and one cursor per unit. Repeated
prepare calls with the same problem and precondition return the same plan
object. Progress acknowledgements advance cursors without replanning. A changed
task set, unit set, day or route precondition invalidates the route. Position,
effect or acknowledgement mismatch returns `RouteFailure` and clears the
executable route.

## Comparator and registered scenarios

Implement a frozen 1.14.0 proxy only in the runner. It repeatedly applies the
documented per-turn priority and Manhattan-distance target choice to the same
fixed task set. It uses the same unit starts, action costs and final shed return.
It does not claim action equivalence with the live 1.14.0 agent.

Registered deterministic scenarios cover:

- one unit with clustered crop work;
- multiple units with separated regions;
- feed and fertilizer pickup contention;
- harvest and fertilizer collection followed by shed drop;
- animal build, pickup and placement dependencies;
- same-cell crossings under the explicit shared-cell rule;
- urgent deadlines and an infeasible command budget;
- a 13-task deterministic fallback case.

Record task coverage, verified plans, exact-solver count, fallback count, total
movement, total actions, maximum load, comparator proxy cost and stable result
hash. Report comparison per scenario and in aggregate. Do not report game
score or superiority over 1.14.0.

## Gates

- plan committed before implementation;
- focused and full tests pass;
- Ruff passes for changed Python files;
- every successful registered plan verifies with zero errors;
- exact cases report `optimal=True`;
- infeasible cases return no partial plan;
- two registered runs match after no elapsed field is included;
- adversarial review has no surviving issue;
- signed conventional implementation and result commits;
- main and all other experiment worktrees remain unchanged.

## Non-goals

- live observation conversion or Kaggle adapter;
- economic, crop, animal, land or space decisions;
- current-turn purchases or hires in route resources;
- stochastic event prediction;
- a rendered replay or full 30-day game.

## Unresolved questions

None.
