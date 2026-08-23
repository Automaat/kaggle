# Agent 2.0 standalone animal MILP plan

Status: execution plan for controlled experiment D in shadow mode.

## Objective

Build a correctness-first, offline MILP that selects an animal portfolio from
a matched state through source step 718. It models existing and new animals,
their structures, daily service, products, fertilizer, feed, shed balances,
sales and terminal cash. It compares no purchase, one marginal goose, cow or
sheep, and a small unrestricted portfolio under one registered exogenous market
scenario.

Source predecessor: `ea73017`. Frozen score comparator remains 1.14.0 commit
`b74a3ea`, SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

This experiment is shadow-only. It does not change agent actions, run a live
game or make a simulator-score claim. Crop, land, hiring and routing remain
fixed registered inputs.

## Files

The implementation commit changes only:

1. `tools/economics/animal_milp.py`;
2. `tools/economics/run_animal_milp.py`;
3. `tests/test_economic_animal_milp.py`.

The result commit adds
`research/round39_10_animal_milp_seed_3980000.json` and updates
`EXPERIMENTS.md`.

## Runtime boundary

The model is a research tool. It imports SciPy and accepted A1a-A1d constants.
The runtime agent and submission artifact do not import it. Solver speed is
recorded but is not a Kaggle gate.

The horizon uses daily service and market buckets from the current day through
day 29. Refreshes that create animal product and fertilizer exist only through
day 28 because the last processed action is day 29 hour 22. The model permits
day-29 harvest and sale of product that already exists. All sale and return
work must finish by source step 718.

## Input contract

Frozen `AnimalOracleInput` stores:

- current and terminal source steps, cash and protected reserve;
- shed wheat, egg, milk, wool and fertilizer;
- animals already in the shed;
- every existing placed animal with exact A1d counters and position;
- empty coop and pasture counts;
- remaining animal tile, action, shed and market-order capacity by day;
- fixed cash flow and fixed shed occupancy from other farm systems;
- exogenous market inventory by animal product and fertilizer;
- daily base market inventory and marginal buy and sale limits;
- calibrated placement travel, feed handling and same-day return work;
- maximum new animal slots and allowed animal types;
- one named opponent and market scenario.

Validation rejects bad vector lengths, duplicate positions, inconsistent held
yield, future animals, invalid counters, nonfinite money, negative capacity,
an invalid terminal range and an unknown scenario. Existing animal-held product
and pending care can exceed neither their accepted state limits nor the
registered planning bound.

## Purchase, structure and placement model

Each potential new slot selects at most one animal type. Binary purchase and
placement variables select exact days. A shared shed balance by type enforces:

```text
animal_shed_end[d]
  = animal_shed_start[d] + accepted_buy[d] - accepted_place[d]
```

A market purchase occurs after unit actions. A bought animal becomes available
on the next observation, which can be a later hour of the same day. Same-day
placement is legal only when the remaining source steps cover the purchase
latency, pickup, registered travel and placement. An animal already in the shed
does not pay the purchase-latency step.

Coop and pasture balances start with existing empty structures. Building adds
one empty structure and placement consumes one. Structures persist after
placement. Existing placed animals and all built structures consume animal
tile capacity. A build costs one action. Placement costs pickup, placement and
the registered travel work. There is no invented structure cash cost.

The model does not choose cells. Existing positions remain fixed. Empty
structure and new placement decisions are counts. Experiment E owns layout.

## Daily animal state

Each existing animal and each optional slot/type pair has separate integer and
binary state. The model keeps:

- selected and active status;
- effective feed and care plus actions still required today;
- pending care bank;
- held product before and after harvest and refresh;
- base production, paid care bonus and cap overflow;
- harvest action and exact harvested quantity;
- fertilizer collection eligibility and action.

Production dates use accepted A1d timing:

```text
refresh_day + 1 - placed_day - first_yield_day >= 0
```

and the accepted interval. Product is created after that day's unit actions, so
it cannot be harvested until a later day. Harvest empties the selected animal's
whole held product. Production fills only to `max_held`; excess is recorded as
overflow.

Care banks one unit only when the animal is also fed. On a production refresh,
the complete pending bank is paid if fed and wiped if unfed. Current-day
`fed_today`, `cared_today`, held yield, pending care and fertilizer availability
come from the exact existing state.

The oracle keeps every selected animal alive through the useful refresh
horizon. Consecutive day constraints forbid two missed feeds. An existing
animal that starts with one missed day must be fed before the next refresh.
Intentional escape and animal replacement are outside this first controlled D
model and are reported as a restriction.

Each surviving animal exposes one fertilizer on the next day. It does not
accumulate. Fertilizer collection and product harvest use unit actions. A
direct return pays registered return work and permits a same-day sale. A
deferred return uses the free end-of-day unit dump and permits sale only on a
later day. Day-29 work cannot use a deferred return.

## Goods, market and cash

The model keeps daily balances for wheat, egg, milk, wool and fertilizer.
Wheat feed uses stock available before its feed action. Wheat bought in the
current market phase becomes available on the next observation. It can serve a
later same-day feed only when the remaining source steps cover the purchase
latency and registered feed handling. Product harvested and returned before the
market can be sold on the same day.

Animal purchases use fixed accepted costs. Wheat unit `k` uses the accepted A1a
post-buy quote at registered exogenous inventory minus `k + 1`. Product and
fertilizer sales use the accepted quote at the exogenous inventory plus our
zero-based sale unit. Prefix constraints select the correct marginal units.

Every nonzero animal buy by type, wheat buy or sale by product activates one
daily market order. Active orders cannot exceed registered capacity. Daily cash
after fixed flow, purchases, feed purchases and sales stays above the protected
reserve. Unsold terminal goods and animals have zero objective value.

The shed constraint includes goods, unplaced animals and fixed occupancy from
other systems. It is a post-market daily bound. Exact within-turn shed peaks and
opponent lockstep orders remain named scenario approximations.

## Objective and result

The objective maximizes forecast terminal cash:

```text
current cash + fixed flow + accepted sales
  - accepted animal cost - accepted wheat cost
```

`AnimalOracleResult` records solver status, gap, time, model size, terminal
cash, incremental animal profit, selected animals, structures, service days,
purchases, sales, daily balances, terminal inventory, input hash and scenario.
Failed, infeasible or timed-out solves do not contain a fabricated plan.

`verify_result()` independently replays each selected animal's feed, care,
production, held-product and fertilizer state. It also recomputes purchase
latency, structure, tile, action, goods, shed, market-order and cash balances.

## Registered experiment

Seed `3,980,000` uses the initial game state, no existing animals or structures,
four optional new slots, fixed crop/land/hiring effects, base market inventory
10,000, explicit remaining work and shed capacity, and scenario
`no-future-opponent-orders-v1`.

The runner solves five cases with the same inputs:

1. no new animal;
2. at most one goose;
3. at most one cow;
4. at most one sheep;
5. at most four animals of any type.

It reports counterfactual terminal-cash differences against no purchase. These
are model forecasts, not realized game scores.

## Tests and gates

Tests cover:

- fixed animal costs and accepted production dates;
- purchase arrival and earliest placement;
- existing shed animals and empty structures;
- build, tile and placement work;
- first-day feed state and two missed feed days;
- wheat market latency and feed balance;
- care bank payout and wipe;
- held-product cap, whole harvest and delayed harvest;
- fertilizer refresh, collection and nonaccumulation;
- product sale reachability and terminal day behavior;
- shed, order, action and cash-reserve limits;
- exact existing-animal continuation;
- no-purchase and one-marginal-animal counterfactuals;
- deterministic input and output hashes;
- infeasible and invalid inputs.

Gates:

- signed plan commit before implementation;
- all tests and Ruff for changed files pass;
- all five registered solves finish within 120 seconds each;
- requested and achieved relative gap are zero;
- post-solve verification has no error;
- repeated canonical results match after wall time is removed;
- adversarial review has no surviving issue;
- signed conventional implementation commit;
- separate signed result commit.

## Non-goals

- crop choice or home-grown feed;
- land purchase, hiring or cell-level layout;
- route generation or live action control;
- intentional animal escape or replacement;
- exact future opponent orders, town demand or within-turn order position;
- Kaggle runtime optimization;
- realized score comparison or Agent 2.0 release.

## Unresolved questions

None.
