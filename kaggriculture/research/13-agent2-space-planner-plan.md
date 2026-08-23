# Agent 2.0 space planner plan

Status: execution plan for standalone spatial experiment E.

## Objective

Convert concrete animal purchase intents into cell-level transitions without
reserving empty cells for animals that do not exist. Current crops use all
profitable cells. When the economy planner commits to an animal, this planner
chooses where and when to create its structure near the shed.

Source predecessor: `ea73017`. Frozen comparator remains 1.14.0 commit
`b74a3ea`, SHA-256
`86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

## Input contract

The immutable input contains:

- current day and terminal day;
- every board position with its unlock day and current occupant;
- crop type, remaining crop value and natural release day for plant cells;
- existing empty structures and placed animals;
- concrete animal intents with type, purchase day and daily economic value;
- daily spatial action capacity;
- action value, build and placement work, and expected daily animal service
  trips.

The crop planner supplies remaining crop value and release day. The animal
planner supplies only purchases it selected. The land planner supplies future
unlock days. The route planner later expands spatial tasks into unit paths.

## Candidate transitions

For each animal intent and compatible cell, enumerate:

- use a current empty cell;
- use a matching empty structure;
- wait for a crop's natural release;
- remove a crop with `DIG` and lose its remaining value;
- clear a weed with `DIG`;
- use a future unlocked cell after its unlock day.

Plants cannot move. An occupied animal structure is unavailable. Goose requires
`BUILD_COOP`; cow and sheep require `BUILD_PASTURE`. Every selected transition
ends with `PLACE`.

## Objective

Maximize animal value through day 29 minus:

- animal income lost while placement waits;
- remaining crop value destroyed by `DIG`;
- valued transition actions;
- expected lifetime service travel from the nearest shed-access cell.

Binary assignment variables select at most one transition per intent and at
most one intent per cell. Daily transition actions cannot exceed supplied
capacity. A skip option with zero value is always available.

## Output

Return selected assignments, rejected intents, objective value and ordered
cell tasks. Tasks are `DIG`, `BUILD_COOP`, `BUILD_PASTURE` and `PLACE`. The
result also records whether placement waited, destroyed a crop or used newly
unlocked land. An independent verifier reconstructs cell exclusivity, action
capacity and objective value.

## Isolated cases

1. No animal intent leaves every empty cell available to crops.
2. An empty near-shed cell beats a farther empty cell.
3. A low-value crop is removed when animal delay costs more.
4. A high-value crop is harvested and the animal waits.
5. A matching empty structure avoids a build.
6. Multiple intents receive unique cells under daily action capacity.
7. New quadrants move later animals toward the board centre.
8. A late animal with negative remaining value is skipped.

## Gates

- hand-computed cases select the exact expected transition;
- no fixed reservation exists without a selected animal intent;
- no plant-move operation exists;
- solver gap and reconstruction errors are zero;
- all tests and Ruff pass;
- adversarial review has no surviving issue;
- no live score claim from the shadow experiment.

## Non-goals

- choosing animal counts or purchase days;
- choosing crops or land purchases;
- moving an existing animal;
- generating full unit routes;
- live Agent 2.0 control or release.

## Unresolved questions

None.
