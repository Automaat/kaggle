# Agent 2.0 route execution seam plan

Status: execution plan for standalone experiment 39.16C.

## Goal

Connect a daily whole-farm `ExecutionHandoff` to the accepted complete-route
planner and expose an offline `reset()` plus `act(observation)` provider. Keep
the frozen 1.14.0 control provider separate. Do not import or execute the MILP
backend inside the action provider.

## Source contracts

The whole-farm branch exports structural handoff fields:

- epoch, source step and economic and space fingerprints;
- crop targets with day, x, y and crop;
- animal intents with identifier, animal, purchase day and placement day;
- space targets with identifier, animal, x, y, mode and placement day;
- market orders with identifier, source step and an immutable order.

The offline replay branch requires an object with `reset()` and
`act(observation) -> dict`. It owns episode reset, duplicate observation
caching, action-envelope validation and match execution.

The accepted route planner owns task assignment, full route ordering, shed
pickup and drop, cursor progress and position validation.

## Files

1. Add `tools/routing/execution_provider.py`.
2. Add `tests/test_route_execution_provider.py`.
3. Add this plan.
4. Append the validated result to `EXPERIMENTS.md` after implementation.

Do not change frozen 1.14.0, the whole-farm backend, offline replay harness,
submission agents or the accepted route solver.

## Structural boundary

Define protocols for `ExecutionHandoffSource` and `OfflineActionProvider`.
`ExecutionRouteProvider` accepts only a callable source. The source receives a
deep-frozen observation view and returns the current handoff. A source with a
`reset()` method is reset with the provider.

The provider validates the handoff structurally. It does not require the
concrete whole-farm module, SciPy or a solver. A real backend can inject its
latest daily handoff. Tests use frozen local fixtures with the same fields.

The provider never imports or calls 1.14.0. Missing, invalid or infeasible
Agent 2.0 work raises `ExecutionRouteError`; it does not silently select the
control action.

## Observation conversion

Read the current player, farm, private inventory, unit positions, board, day,
hour and source step. Derive stable unit identifiers in simulator order:
farmer, then `hand-0`, `hand-1` and later hands.

Convert the current handoff and board into executable `RouteTask` values:

- current-day empty crop target: `PLANT`, then dependent `WATER`;
- existing plant: required `WATER`, economically active `FERTILIZE` and mature
  positive-yield `HARVEST`;
- every weed: urgent `DIG`;
- current animal space target: optional `DIG`, required structure build,
  `PLACE`, dependent `FEED` and dependent `CARE`;
- existing animal: required `FEED`, dependent `CARE`, positive-yield
  `HARVEST` and available fertilizer collection;
- matching existing structure: `PLACE` without another build;
- locked future land and an unfinished `wait_crop` target: defer until the
  observation makes the transition executable.

Task identifiers depend on day, cell, operation and subject. They stay stable
across the expected state sequence. Exact task requirements and production
match simulator semantics. Handoff market orders execute only at their exact
source step and remain limited to ten entries.

The provider derives fertilizer timing from the crop specification and current
plant state. An ongoing crop gets a fertilizer task only when the current
three-day effect reaches its next production and the existing effect has
expired. The task consumes one carried fertilizer. It also does not move or
destroy a crop for a `wait_crop` target.

## Route lifecycle

At the first action of a day, after a new handoff epoch, or after an invalidated
route, build one `RouteProblem` for the remaining processed turns of that day.
Use the observed shed, carried goods, units and converted complete task set.

After dispatch, store the exact command identifiers. On the next observation:

1. acknowledge expected unit positions;
2. rebuild the executable task set;
3. compare it with all tasks remaining after the acknowledged commands;
4. keep the same route object when they match;
5. rebuild once when an action did not take effect, a weed or other task
   appeared, units changed, the day changed or the handoff changed.

Pickup acknowledgement also requires the expected carried quantity. Drop
acknowledgement requires an empty unit inventory. A failed pickup or drop
invalidates the route before its dependent task executes.

If required seeds or carried goods are unavailable but matching current-step
market purchases exist, issue `PASS` unit actions with those market orders and
plan on the next observation. Otherwise an infeasible complete route is an
error. Current-turn hires and purchases never serve current unit actions.

## Validation

Tests cover structural compatibility, reset, crop plant-water order, existing
crop water-harvest order, weeds, animal build-place-feed-care order, existing
animal service, exact market steps, purchase latency, farmer and hand actions,
route persistence, failed action retry, pickup and drop verification, new hand
invalidation, handoff epoch replacement, day replacement, malformed
observations, infeasible routes and source isolation from 1.14.0.

Required gates:

- focused and full tests pass;
- Ruff passes for changed Python files;
- one daily plan persists across expected progress;
- unexpected topology or inventory changes rebuild before dispatch;
- the real 39.16B replay parses all 720 observations and covers empty,
  plant, structure, animal, weed, locked and multiple-unit states;
- no control-arm fallback exists;
- adversarial review returns `CLEAN`;
- signed conventional commits;
- other worktrees and main remain unchanged.

## Non-goals

- executing the MILP inside `act()`;
- building a Kaggle submission archive;
- using 1.14.0 for Agent 2.0 movement;
- a full-game score claim in this seam experiment;
- discretionary fertilizer scheduling;
- replacing the offline replay harness.

## Unresolved questions

None.
