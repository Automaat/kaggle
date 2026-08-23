# Agent 2.0 A2a initial-state ranking calibration plan

Status: execution plan for a limited A2a ranking calibration. A2b remains
blocked unless every registered gate passes.

## Objective

Measure whether the crop MILP ranks explicit day-0 crop portfolios in the same
order as complete 30-day simulator rollouts through the accepted strategy
seam. Separate forecast error, ranking error, execution error and failures.

Source predecessor: `ea73017`. Frozen comparator: 1.14.0 commit `b74a3ea`,
SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

This experiment covers matched initial states only. It cannot satisfy the full
A2a requirement for intermediate days and market regimes by itself.

## Registered matrix

Use five explicit 13-tile portfolios:

1. `frozen-melon`: 13 melon;
2. `milp-carrot-melon`: 9 carrot and 4 melon;
3. `all-carrot`: 13 carrot;
4. `all-strawberry`: 13 strawberry;
5. `mixed`: 3 wheat, 4 carrot, 3 strawberry and 3 melon.

Use held-out seeds `3,980,101`, `3,980,102` and `3,980,103`. Run every
portfolio against frozen 1.14.0 in both seats. This gives 30 complete games and
six matched state groups.

The simulator arm copies the accepted task-graph runtime. A configured strategy
planner reserves the same 12 central herd tiles as frozen 1.14.0 and requests
only its registered portfolio during day 0. It returns no override from day 1.
The accepted baseline controls all other decisions and all later crop choices.

## MILP forecast

Add an optional exact first-plant-day crop-count constraint to the research
oracle. The default is unconstrained and preserves the accepted Round 39.7
result. For each registered portfolio, solve from the same registered day-0
input with zero requested gap and a 120-second limit. The forecast is the
resulting terminal cash.

The constraint fixes only new cohorts planted on `first_plant_day`. The MILP
still selects their harvest ages, later cohorts, purchases and sales. Its future
execution differs from the frozen executor after day 0. This is a named
capacity and policy-realization error, not a ledger-transition error.

## Metrics

Record:

- forecast and realized terminal cash for every portfolio;
- absolute terminal-cash error and mean absolute error for the initial regime;
- Spearman rank correlation for every seed and seat and for portfolio means;
- forecast-top regret against the best realized portfolio per matched group;
- normalized regret using the realized portfolio range;
- requested versus standing crop counts at the day-1 observation;
- exact planned-versus-executed unit ratio;
- solver infeasibility, simulator failure and timeout counts;
- realized difference between the forecast top and `frozen-melon`;
- model, candidate tree, comparator and replay hashes.

No ledger-transition error is inferred from terminal rewards. The result marks
intermediate-day calibration and market-regime calibration as missing.

## Gates

A2b remains blocked unless all conditions pass:

- every MILP solve succeeds at achieved gap zero;
- all 30 games finish with both agents in `DONE`;
- planned-versus-executed unit ratio is at least `0.90`;
- mean per-group Spearman is at least `0.50`;
- Spearman over portfolio means is at least `0.50`;
- mean normalized forecast-top regret is at most `0.25`;
- forecast top beats `frozen-melon` in mean realized terminal cash;
- intermediate-day and varied-market-regime calibration are complete.

The last gate is intentionally false in this experiment. A positive initial
ranking result can justify the next calibration arm but cannot promote live
rolling MILP control.

## Files

The implementation commit changes:

1. `tools/economics/milp_oracle.py`;
2. `tools/run_milp_ranking_calibration.py`;
3. `tests/test_economic_milp_oracle.py`;
4. `tests/test_milp_ranking_calibration.py`.

The result commit adds compressed deterministic replays, one canonical result
JSON and updates `EXPERIMENTS.md`.

## Gates for implementation

- the unconstrained oracle result remains unchanged except wall time;
- fixed first-day counts are exact and validated;
- repeated metric computation is deterministic;
- all tests and Ruff for changed files pass;
- signed conventional implementation commit;
- separate signed experiment-result commit.

## Non-goals

- daily MILP replanning;
- animals, land or hires inside the MILP;
- live Kaggle runtime optimization;
- Agent 2.0 release.

## Unresolved questions

None.
