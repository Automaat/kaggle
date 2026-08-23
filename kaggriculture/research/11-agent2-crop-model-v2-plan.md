# Agent 2.0 crop model v2 plan

Status: implementation plan for a separate crop-economics experiment.

## Objective

Repair the failed A2a ranking model before any combined Agent 2.0 release.
Model all productions and harvests of tomato and strawberry, fertilizer use,
the timing of external income and the cash needed for animal feed.

Source predecessor: calibration commit `ebfde82`. Frozen comparator: 1.14.0
commit `b74a3ea`, SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

## Model changes

- Represent every ongoing crop option as a complete production and harvest
  schedule, not one terminal harvest.
- Enumerate the useful fertilizer schedules used by the frozen executor.
- Apply the four-unit held-yield cap between harvests.
- Charge one action for each water, fertilizer application and harvest.
- Add every harvested batch to inventory on its exact day.
- Keep ongoing crops on their tile through the modeled horizon.
- Accept exact initial fertilizer, daily fertilizer supply and fertilizer buy
  prices as input.
- Accept signed daily external cash flow so animal revenue, purchases, land and
  hiring can be supplied by another planner without entering crop variables.
- Keep feed demand explicit and enforce cash feasibility on every day.

## Isolated tests

- hand-computed tomato and strawberry schedules;
- repeated harvest prevents the held-yield cap from discarding production;
- fertilizer doubles only covered productions;
- fertilizer inventory and purchase cash are conserved;
- daily action, storage, market-order and cash limits include all new events;
- deterministic solve and independent result reconstruction;
- old one-time crop cases remain unchanged.

## Experiment

Run three isolated arms before combination:

1. ongoing schedules only;
2. external animal cash and actual feed timing only;
3. both changes together.

Repeat the five-portfolio calibration on the same three seeds and both seats.
Do not promote rolling control unless the registered rank and regret gates pass.

## Integration boundary

The animal planner supplies daily feed demand, fertilizer supply and net animal
cash flow. The land and hiring planner supplies its daily net cash flow and
capacity changes. The space planner supplies tile availability. The crop model
does not reserve tiles for animals that do not exist.

## Gates

- all solver and reconstruction checks pass;
- all simulator games finish;
- planned crop execution is at least 90%;
- mean and aggregate Spearman are at least 0.50;
- normalized top regret is at most 0.25;
- forecast top beats the frozen portfolio;
- no statistical claim before a fresh held-out seed block.

## Unresolved questions

- Exact daily animal cash and fertilizer paths arrive from the separate animal
  model after its review.
