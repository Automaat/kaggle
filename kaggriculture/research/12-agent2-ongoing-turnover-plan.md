# Agent 2.0 ongoing crop turnover plan

Status: isolated follow-up to the rejected Round 39.12 ranking arm.

## Objective

Measure the value of releasing a tomato or strawberry tile after its final
production and harvest. Round 39.12 keeps every ongoing crop on its tile through
day 29, which understates later rotations and prevents the space planner from
using that cell for an animal.

Source predecessor: `03d0f6e`. Frozen comparator remains 1.14.0 commit
`b74a3ea`.

## Change

- A fully harvested ongoing plant enters cleanup on the next day.
- Cleanup costs one `DIG` action.
- The tile becomes available for a new crop on the cleanup day.
- A schedule that leaves final production standing keeps the tile occupied.
- Existing ongoing plants expose the same release event.
- The result records the release day for the later space planner.
- No tile is reserved for a future animal.

## Isolated experiment

Repeat the five-portfolio forecast against the unchanged 30 simulator games
from Round 39.9a. Compare only against Round 39.12 ongoing schedules. Keep feed,
animal income, land, hiring and market assumptions unchanged.

## Gates

- exact hand-computed cleanup and same-day reuse tests;
- no release when final yield remains standing;
- action and tile reconstruction include cleanup;
- all tests and Ruff pass;
- all five solves are optimal with zero reconstruction errors;
- rank and regret gates are reported without promotion.

## Unresolved questions

None.
