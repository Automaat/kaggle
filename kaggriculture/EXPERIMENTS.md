# Experiment log

Every idea tried, the measurement, and the outcome. Numbers come from
`tools/bench.py` (20 seeds unless stated) and `tools/sweep.py`.

Metric note: **win rate against a fixed opponent** is the score that matters, not
mean money. Both players share one market, so a strong opponent drags both means
down and a weak one lifts both.

## Version history

| Version | Change | vs `starter` (20 seeds) |
| --- | --- | --- |
| v0 `agents/v0_carrot.py` | Carrot monoculture, 8 hands, sell shed every turn | 12/20, mean $4,813 |
| v1 `agents/v1_carrot.py` | Trend-aware selling + final-day cash-out | 20/20, mean $6,537 |
| v2 `agents/v2_melon.py` | Crop mix `MELON:4,STRAWBERRY:1,CARROT:1` | 20/20, mean $36,868 |
| v3 `agents/v3_fixes.py` | Hire batching, critical watering, seed-bill selling, mix `MELON:4,STRAWBERRY:2,CARROT:1` | 20/20, mean $38,151 |
| v4 `agents/v4_animals.py` | Animal support added, off by default | same as v3 |
| v5 `agents/v5_harvest.py` | Harvest at the yield cap, not at `max_yield_day` | — |
| v6 `agents/v6_tiling.py` | Fixed the tile-assignment aliasing bug | — |
| v7 `agents/v7_orders.py` | Sells first in the market order list | — |
| v8 `agents/v8_dynamic.py` | Dynamic crop planner replaces the fixed mix | — |
| v9 `agents/v9_peritem.py` | Per-product hold/dump instead of one global flag | — |
| v10 `agents/v10_livestock.py` | Livestock working: 4 cows, care and fertilizer prioritised | 20/20, mean $48,780 |
| v11 `agents/v11_forecast.py` | Forward supply forecast replaces trailing price drift | — |
| v12 `agents/v12_fertilize.py` | FERTILIZE ongoing crops: strawberry and tomato yield doubles | — |
| v16 `agents/v16_endgame.py` | Steepness-ordered sells, mixed herd, endgame tidy-ups | 20/20, mean $53,960 |
| v20 `main.py` | Ten bugs found by a source audit | 60/60, mean **$66,374** |
| v21 `main.py` | Expected future shops + correct fertilized projection | held-out +$1,676 +/- $931 vs v20 |
| v22 `main.py` | Carried feed + exact standing supply | fresh +$3,621 +/- $1,019 vs v21 |

v2 beats v1 20/20 ($34,914 vs $5,266). v3 beats v2 20/20 ($26,396 vs $13,810).
v4 with the default mix is v3: 3/20 wins and matching means is what a mirror
match looks like here.

Mirror-match numbers run lower than the `starter` numbers throughout, because
two strong farms glut the same market.

## Ideas tried

### Hire the maximum farm hands every day — kept
Hire cost is `fib(n)` per day, so 8 hands cost $54/day against thousands in
output. Never a close call.

### Sell the shed every turn (v0) — replaced
Simple, but dumps into a falling market and leaves the last day's harvest
unsold.

### Trend-aware selling (v1) — kept
Re-implemented the market price curve in `main.py` (`tests/test_price_model.py`
pins it to the environment). Track each product's price once per day; hold while
the 3-day trend is positive, dump when it turns negative. Sell overflow past 70
of the 100 shed slots, cheapest units first, because the cap counts units, not
value.

Worth +36% vs `starter`. The first version held unconditionally and **lost 7/20
to v0** — two carrot farms glut carrot from $35 to $12, and holding into that
collapse is a straight loss. The trend check is what fixed it.

### Final-day cash-out (v1) — kept
Produce in a unit's hands or in the shed at the final bell is worth nothing, and
the season ends before the end-of-day auto-drop can be sold. From hour 17 on day
29 every unit walks to the shed and drops. Large: a full day of harvest.

### Crop mix (v2) — kept, biggest win so far
Carrot monoculture was the mistake. Per tile-day at base price:

| Crop | Yield/tile/day | Base | $/tile/day | Glut curve above `I0` |
| --- | --- | --- | --- | --- |
| Melon | 0.55 | 250 | **137** | `sq` 3.60 — crashes hard |
| Strawberry | 0.24 | 120 | 29 | `linear` 1.60 |
| Carrot | 0.75 | 35 | 26 | `sqrt` 0.70 — absorbs gluts |
| Wheat | 0.80 | 25 | 20 | `log` 0.20 — barely moves |
| Tomato | 0.33 | 60 | 20 | `sqrt` 0.60 |

Melon is worth 5x carrot per tile-day, and no town shop demands melon, so only
the town center drains it. It still crashes to the $1 floor after roughly 150
units, which is why the mix is not pure melon.

Sweep results (8 seeds, opponent in the header):

```
opponent: MELON:2,CARROT:1,WHEAT:1
MELON:2,STRAWBERRY:1,CARROT:1     8/8   26168
MELON:2,TOMATO:1,CARROT:1         8/8   22648
MELON:1                           8/8   21763
TOMATO:1,STRAWBERRY:1             0/8   15653
WHEAT:1                           0/8    9060
CARROT:1                          0/8    5664
```

```
opponent: MELON:5,STRAWBERRY:2,CARROT:2   (20 seeds)
MELON:4,STRAWBERRY:1,CARROT:1    15/20   19994   <- chosen
MELON:5,STRAWBERRY:2,CARROT:2     5/20   21141   (mirror)
MELON:3,STRAWBERRY:1              4/20   19587
MELON:3,STRAWBERRY:1,TOMATO:1     0/20   16646
MELON:2,STRAWBERRY:1,CARROT:1     0/20   15357
```

`MELON:5,STRAWBERRY:2,CARROT:2` had the higher mean but lost the head-to-head.
Mean was the misleading metric here.

### Hire batching (v3) — kept, and it was a bug
Only 10 market orders clear per turn, and every hire is one order. Issuing them
all at hour 0 truncated the sell and seed orders sharing that list, and silently
capped hiring at 10. Now at most 3 hires per turn over the first 4 hours.

Worth a lot on its own: mean against v2 went $19,604 -> $24,997.

Hands are only cheap in small numbers. The n-th hire of the day costs `fib(n)`,
so 8 hands cost $54/day, 14 cost $986/day and 17 cost $4,180/day. Sweeping
hands-per-tile at 25 tiles puts the optimum at 8:

```
0.34 (8 hands)   16/16   24997
0.24 (6 hands)   16/16   24481
0.44 (11 hands)  16/16   22955
0.54 (14 hands)  16/16   22955
```

### Critical watering priority (v3) — kept
A plant already on one dry day dies tonight, so it now outranks every other
task, ordinary watering included. Before this, 5-9 plants per day were left dry
and the farm slowly filled with weeds.

### Sell to cover the seed bill (v3) — kept
The trend-aware hold was starving the farm of cash: money hit $0 on days 4-13
and empty tiles stayed empty because melon seeds were unaffordable. The sell
quota now always covers the cost of the seeds the empty tiles are planned to
hold.

### Animal support (v4) — built, measured, left off
Full pipeline: buy livestock, build the coop or pasture only once the animal is
in the shed, carry wheat out from the shed (feed only moves in hand), then feed,
harvest, collect fertilizer and care, with feeding promoted to critical once an
animal has missed a day. Wheat held back for the herd is excluded from sale.

Every ratio tested loses to the crop-only mix (`agents/v3_fixes.py` opponent):

```
MELON:4,STRAWBERRY:2,CARROT:1   (crop-only baseline)   20784
MELON:4,STRAWBERRY:2,COW:1                     0/6     17312
MELON:4,STRAWBERRY:2,CARROT:1,GOOSE:1          1/10    15509
MELON:4,STRAWBERRY:2,GOOSE:1                   0/6     14624
MELON:4,GOOSE:2,WHEAT:1                        0/6     12832
MELON:5,STRAWBERRY:2,GOOSE:1                   0/10    10838
GOOSE:1,WHEAT:1                                0/6      8090
```

The arithmetic behind the loss:

- **Capital.** A goose is $300 against a melon seed at $80 that returns six
  melons. Cash is the binding constraint early — money bottoms out near $0
  around day 12 even with no animals — so livestock is bought around day 13 and
  the first egg lands on day 17. That leaves about 12 productive days.
- **Feed.** One wheat per animal per day. Bought at market that is $25 rising to
  $48 as town shops drain wheat, which eats most of the $45 egg. Growing the
  wheat instead spends the tile that made the problem worth solving.
- **Labour.** An animal tile wants up to four actions a day (feed, harvest,
  collect, care) plus wheat-fetching trips, against one for a crop tile. Labour
  is already the constraint that killed land buying.

The code stays in `main.py` behind the mix (`GOOSE`, `COW`, `SHEEP` are valid
tokens) and is inert with the default mix. Worth revisiting only if melon's
economics change.

## Ideas rejected

- **Pure melon.** Loses to any melon/strawberry blend: 300 melons of capacity
  against a floor that arrives at about 150 units.
- **Tomato and strawberry as the core.** 0.33 and 0.24 units/tile/day is too
  little throughput; the tiles sit occupied for 11 and 16 days.
- **Unconditional holding.** See v1 above.
- **Buying land.** Tested at every quadrant count, before and after the v3 fixes,
  and with staple-heavy mixes in case the melon glut was to blame. It loses
  every time:

  ```
  KAGG_LAND   wins vs v2   mean        (16 seeds, after the v3 fixes)
  0           16/16        24997
  1           16/16        18953
  2           15/16        18333
  3            7/16        11857
  ```

  The cause is structural. Every tile needs roughly one action per day whatever
  is on it, so twice the land needs twice the labour — but hire cost is
  Fibonacci, so 8 to 16 hands is about 75x the daily bill ($54 to roughly
  $4,000). The extra tiles cannot carry that. Land buying stays behind
  `KAGG_LAND`, defaulting to 0.
- **Fertilizer on melon.** It only moves melon's cap-reaching age from 10 to 8.
  Melon revenue is capped by the glut curve, not by tile turnover, so faster
  melons sell into a worse price. On wheat and carrot the bonus is +2 and +1
  units, worth far less than the $100 the fertilizer costs.

### Mix re-sweep after the v3 fixes
The best mix moved once the farm stopped starving and drying out:

```
opponent: MELON:4,STRAWBERRY:1,CARROT:1   (16 seeds)
MELON:4,STRAWBERRY:2,CARROT:1    16/16   23113   <- chosen
MELON:5,STRAWBERRY:2,CARROT:2    10/16   20479
MELON:3,STRAWBERRY:1             10/16   19900
MELON:1                           9/16   15391
MELON:6,STRAWBERRY:1,CARROT:1     0/16   16452
```

Re-sweep the mix after any change to labour or cash flow; it is not stable.

## The recurring pattern

Three ideas have now been rejected — land, animals, fertilizer — and all three
failed for the same two reasons. **Labour is the hard constraint** (Fibonacci
hire costs make a bigger farm unaffordable), and **melon dominates return on
capital early**, when cash is scarce. Any future idea should be checked against
both before it is built.

## Not tried yet

- **Wheat arbitrage.** Wheat is one of only two products that can be bought back,
  town shops drain it all season, and its price climbs $25 -> $48. Buying early
  with idle mid-game cash and selling late costs no tiles and no labour. Capped
  by the 100-slot shed, so worth roughly $2k — small, but free.
- **Sell into scarcity spikes.** Carrot, tomato and egg use the `hinge` curve, so
  their prices run away once town demand passes `T`. Watch `unlocked_shops` and
  plant into whatever the town just started eating.
- **Opponent modelling.** Both farms are visible. Counting the opponent's melon
  tiles predicts the coming glut and should shift our sell timing.
- **Care and fertilizer actions for animals**, `CARE` banks +1 per fed day.
- **Parameter tuning with CMA-ES** over the mix weights, shed target, drift
  window and cash floor, against a pool of frozen agents.


---

# Exploration round 2

Two subagents audited the simulator source and generated quantified strategy
ideas. Their reports drove most of what follows. Both are cited where their
finding was the origin.

## Corrections to earlier conclusions

### "Labour is the hard constraint" — WRONG
`tools/opstats.py` counts what every unit-turn is spent on. On 25 tiles with 9
units:

```
unit-turns: 5852
  movement : 3281  56.1%
  idle     : 1665  28.5%
  work     :  906  15.5%
```

Nearly a third of the budget is already idle. 216 unit-turns a day against about
82 of actual demand. The Fibonacci hire cost is real but never binds, because we
never want more than 8 hands.

Two experiments confirm it. Watering only when it pays (see below) freed labour
and money went **down**, because the freed turns had nothing to do. A
task-centric assignment that cut movement from 56% to 48% also **lost**, 7/20.

Land still loses, but the reason was misdiagnosed. The real cause is that the
extra tiles were planted with melon, whose total market depth is fixed.

### "Melon dominates" — only until it floors
A price trace of a mirror match shows melon pinned at **$1 to $30 from day 14
onward**, while strawberry climbs to $239, milk to $264 and wool to $251. No
town shop demands melon, so the town drains only 1 a day; the whole melon pie is
about 188 units for **both** players combined. A fixed melon-heavy mix keeps
planting into a floored market.

## Ideas kept

### Harvest at the yield cap, not at `max_yield_day` (v5)
`WATER` adds yield only inside the bonus window and only up to `max_yield`.
Melon's window opens at age 6 and its cap of 6 is reached at age **10**, but
`max_yield_day` is 12 — so the old rule sat on a finished melon for two days.
Harvesting at the cap turns melon into a 10-day crop.

20/20 against v4, $26,328 vs $13,766.

### Tile-assignment aliasing (v6) — a bug
The mix was tiled by `(y * board_size + x) % len(mix)`. With a 10-wide board any
pattern whose length divides 10 collapses to `x % len(mix)`: every tile in a
column gets the same crop and most of the mix is never planted. Three "different"
mixes in a sweep returned byte-identical results, which is what exposed it.
Tiles are now indexed by position in the tile list.

### Sells first in the market order list (v7) — the largest single win
Both players share one descending price curve **per order index**. A sell at
index 0 clears above a sell the opponent placed at index 3, and truncation at 10
orders drops the tail. The old order was HIRE, BUY_LAND, SELL, BUY_SEED — so on
hours 0-3 every sale sat behind three hires, and overflow dropped sales rather
than hires.

Reordering to sells, seeds, feed, livestock, land, hires: **20/20, $27,271 vs
$15,412**. Cost: nothing. (Subagent finding.)

### Dynamic crop planner (v8)
Each empty tile is assigned the crop with the best profit per tile-day, priced
at the market we will actually sell into: `market_price(crop, projected + yield)`.
Quoting at post-harvest inventory is what stops the farm piling into one crop —
each tile allocated pushes the next tile's quote down that crop's glut curve.
The forecast also subtracts the town's drain over the crop's lifespan, which is
exactly computable from `unlocked_shops`.

Beats the best fixed mix 16/20. The drain forecast must be discounted, because
the opponent is producing into the same market:

```
KAGG_DRAIN_FACTOR   wins vs v7   mean
0.25                16/20        26582   <- chosen
0.5                 16/20        26315
0                   15/20        25168
1.0                 10/20        24645
```

### Per-product hold/dump (v9)
The hold decision was one global flag over the whole shed. Melon starts falling
the moment either farm sells one, so every melon-triggered dump also liquidated
the strawberry and milk that climb all season. Now each product is judged on its
own drift. 16/20 against v8. (Subagent finding.)

### Livestock, reversed (v10) — the v4 rejection was a bug, not economics
Four separate defects were starving the animal pipeline:

1. **`CARE` and `COLLECT_FERTILIZER` were priority 7 and 6**, below `PLANT` and
   `BUILD`. `CARE` banks one unit per fed day and pays out on the next
   production, so on a cow (interval 2) it is a **3x** on milk. It almost never
   fired.
2. **Each tile emitted only its most urgent job per turn.** An animal wants four
   actions a day; lower-priority crop work pulled the unit off the tile between
   them. Tiles now emit every pending job at once.
3. **A deadlock on placement.** `PLACE` was gated on the animal being in the
   shed — but picking it up empties the shed slot, so the animal being carried to
   the pasture could never be placed. Two pastures stood empty all season with
   two cows sitting in the shed. Availability now counts shed plus every unit's
   hands.
4. Fertilizer was never collected, and nothing in the game drains fertilizer —
   the curve is untouched all season.

After the fixes, a cow mix beat the crop-only planner **20/20**. Sweeping the
herd against `agents/v9_peritem.py`:

```
COW   herd=3    0/12   27191        SHEEP herd=3    9/12   29230
COW   herd=4   12/12   32404        SHEEP herd=4    6/12   27226
COW   herd=5    7/12   28432        SHEEP herd=5    0/12   16459
COW   herd=6    3/12   23501        GOOSE herd=3    3/16   18223
```

Four cows, verified over 20 seeds: **19/20 against v9, $32,713 vs $25,063.**
Goose is the animal `CARE` helps least (2x, not 3x) and egg has the flattest
curve — which is exactly what v4 tested in five of six runs.

## Ideas tested and rejected in this round

- **Water only when it pays.** A plant dies only after two dry days running, so
  watering every other day keeps it alive; and for unfertilized ongoing crops
  watering never adds yield at all. Cut work from 906 to 695 actions — and lost
  11/20. Idle time rose to 39.7%. The saved labour had no use, and skipping a
  day means a single missed critical watering kills the plant. Daily watering is
  free insurance.
- **Task-centric assignment** (each task, in priority order, takes the nearest
  able unit). Cut movement from 56.1% to 48.5% and lost 7/20. Same reason.
- **Land, again**, now with the water saving freeing labour: still 0/10 at every
  quadrant count.
- **Livestock inside the dynamic planner.** Letting the value model bid for every
  tile floods the farm with animals it cannot pay for, and a tile reserved for an
  unaffordable animal simply sits empty (mean $9,858 vs $30,552). A fixed
  four-tile reservation works; a bidding model does not.
- **Wheat arbitrage**, previously on the lead list. `BUY_PRODUCT` deposits into
  the shed, so 100 wheat occupies the entire 100-slot shed for 17 days and every
  harvest in that window is discarded at the end-of-day drop. The round trip is
  priced to net zero; only the town's drain between buy and sell pays, roughly
  $1,200. A single lost melon harvest costs more. It is a shed-denial attack on
  ourselves. (Subagent finding.)

## Still open

- **Melon as a race.** No shop demands melon, so whoever sells first takes the
  pie. Both farms holding 112 melons: selling first is worth $26,883, selling
  second $7,822. The current trailing 3-day drift reacts too slowly. A forward
  model — `town_drain − forecast combined supply`, both computable — would dump
  melon on sight.
- **Opponent sales are exactly observable.** For every product except wheat and
  fertilizer, `BUY_PRODUCT` is illegal, so
  `delta_inventory = our_sells + their_sells − town_drain`, and all three other
  terms are known. Their tiles give their future harvests exactly. This is
  inference, not estimation.
- **The carrot hinge as an option.** Carrot's `hinge` curve gives p90 $116 and
  p99 $377 at day 29, and the signal is readable on day 3: if the first shop is a
  pet cafe the expected carrot price nearly doubles. Carrot's 3-day cycle means
  tiles can be converted late. Needs 40 seeds to measure — the payoff is
  tail-heavy.
- **Distance-aware cash-out.** Step 718 (day 29, hour 22) is the last actionable
  turn. A unit 8 steps out leaving at hour 17 arrives at hour 25 and its whole
  load is lost, while units next to the shed idle for five hours. Sweeping
  `KAGG_CASHOUT_HOUR` showed no signal yet, because little ripens on day 29.


---

# Exploration round 3

A third subagent looked for angles not already in this log. Its two best ideas —
fertilizing ongoing crops and ordering sells by curve steepness — matched what
the measurements were pointing at, and one of them is the biggest win of the
round.

## Kept

### Forward supply forecast (v11) — biggest win of the round
The hold/dump decision used a trailing 3-day price drift, which reacts three
days after a price starts falling. Both farms' tiles are public and `CROPS`/
`ANIMALS` are fixed, so the supply still to reach the market is a **hard
ceiling, not an estimate**. Compared against the town's drain — also exact, from
`unlocked_shops` — it says directly whether a product's price still has room to
climb:

```
scarcity(item) = drain(item) * days_left - remaining_supply(item)
```

Hold while scarcity exceeds what we hold; dump otherwise.

**20/20 against v10, $43,567 vs $29,874.** Against `starter` it changes almost
nothing ($48.8k either way) — the gain is entirely in head-to-head play, which
is what the leaderboard measures.

### FERTILIZE the ongoing crops (v12)
`_daily_refresh_plants` doubles an ongoing crop's scheduled yield to 2 when the
tile was fertilized **and** watered that day. One `FERTILIZE` covers three days,
and strawberry produces at ages 10, 12, 14, 16 — so **two applications double a
strawberry from 4 units to 8**, same 16-day occupancy. Tomato likewise, at ages
8, 9, 10, 11.

Fertilizer is free: every animal makes one a day and nothing in the game drains
it. Selling it nets about $90; spending it on a strawberry returns two more
strawberries at roughly $240 each.

18/20 against v11.

**Fertilizing one-time crops loses** (1/20). On melon it only moves the
cap-reaching age from 10 to 8, and melon revenue is capped by depth, not by tile
turnover — so faster melons just sell into a worse price. Fertilizer is worth
more on a strawberry or in the market.

### Sells ordered by curve steepness
`held.sort()` sorted ascending by price, so wheat took order index 0 and melon
landed at index 2-4. Two sells of one item at the same index split the curve
evenly, but index 0 clears the whole top before the opponent's index 3 starts.
Dumps are now ordered by how much they lose to being second in line —
`(price now - price after selling the lot) * lot`. 14/20.

### Mixed herd
`LIVESTOCK` was a single string, so every earlier herd sweep varied one animal.
Milk, wool and egg sit on independent curves, so a mixed herd saturates several
instead of glutting one. `COW:4,SHEEP:3` measured best, but only 13/24 — inside
the noise. Kept because the reasoning is sound and it is not worse.

### Opponent fertilizer in the forecast
`fertilized_until_day` is public on every opponent tile. Without reading it the
forecast under-counts a fertilizing opponent's supply by 2x — and our own agent
now fertilizes, so every frozen version is such an opponent.

## Rejected

- **Exact opponent supply inside the planner.** The scarcity model uses it well,
  but feeding the same forecast into per-tile crop choice made everything look
  glutted and lost 0/20. Counting only the opponent's farm (our own standing crop
  is already handled by the marginal pricing loop) recovered to 10/20 — a tie.
  The 0.25 discount factor stays.
- **Watering only when it pays** and **task-centric assignment** — see round 2.
- **Partial-yield late planting.** Valuing a late tile by what it can actually
  reach before day 29 (a carrot sown on day 27 returns 2 units) lost 5/20.
- **Per-unit departure time for the cash-out.** Step 718 — day 29, hour 22 — is
  the last turn the market clears, and a unit 8 steps out that leaves at the same
  hour as a shed-adjacent one never arrives. Correct in principle, and it scored
  **identically to the digit across 20 seeds**. Day-29 behaviour changes the
  final score by exactly zero, because almost nothing ripens that day. Kept, as
  it costs nothing and matters if the endgame ever fills up.
- **Spreading the final liquidation over the last days.** Swept 1 to 10 days:
  identical win rates, means within 2%.

## What the round showed about method

Effect sizes have collapsed relative to the noise. Standard deviation is now
about $11k on a mean of $45k, so a 20-seed run resolves nothing below roughly
10%. Everything after v12 in this round is inside that band. Future work needs
either much larger seed counts or changes big enough to clear it.

## Still open

- **The Lagrangian whole-season planner.** The problem is a concave separable
  knapsack in tile-days: maximise `sum R_c(Q_c)` subject to
  `sum n_c * L_c <= 25 * 30`, where `R_c` is concave because price falls
  monotonically with inventory. That gives a water-filling solution — bisect on
  the shadow price of a tile-day, invert each curve analytically, then place
  plantings earliest-deadline-first. The current planner only allocates tiles
  that are empty today, so it never reserves early tile-days for strawberry
  (which must be sown by day 13) and never caps a crop's seasonal total.
- **The melon race.** Melon depth is 158 units for both players combined and 13
  melon tiles each saturates it exactly. Units 0-78 are worth $17,952; units
  78-156 are worth $8,522. A fertilized first wave reaches the cap at age 8
  instead of 10, and that two-day lead is worth up to $9,430.
- **Adversarial denial** is mostly dead on the arithmetic. Flooring a product
  needs capacity above its market depth, which is true only for melon. Wheat-feed
  denial needs 825 units against a 100-slot shed; fertilizer denial raises the
  price the opponent sells into.
- **Robustness.** Benchmarks are almost all self-play against frozen versions. A
  fertilized melon rusher (dump ~150 melons on day 8) or a fertilized strawberry
  farm would both be untested opponents worth writing.


---

# Exploration round 4

## First: fix the measurement

Round 3 ended with effect sizes inside the noise. `tools/bench.py` now runs
paired comparisons — both agents on the same seeds — and reports a Wilson
interval on the win rate plus a confidence interval on the **per-seed
difference**. That is roughly ten times more sensitive than comparing unpaired
means, because the shared market moves both scores together.

The first thing it showed: **v16 was not measurably better than v12**
(+$834 +/- $1,334 over 60 seeds). Three of that round's four changes were noise,
exactly as suspected.

Default seed count is now 60. Anything below about $1,400 of difference is not
resolvable at that size.

## Then: a source audit found ten bugs

A subagent read `main.py` and the simulator line by line looking for defects
rather than ideas. It found real ones. Ranked by what they cost:

### The entire day-29 harvest was thrown away
Units left for the shed at `hour >= 22 - walk`, arrived at hour 22, and dropped
**on step 718 — the last turn the interpreter runs**. The market orders for that
turn were built from the pre-drop shed, so the goods were never sold. And
`_tile_task` deliberately force-harvests every ripe tile once `day >= LAST_DAY`,
so the agent pulled the whole farm into its hands and then binned it.

This also explains the round-3 result that per-unit departure timing "scored
identically across 20 seeds". It was not evidence the endgame is worthless —
every departure time lost the load, so shuffling them changed nothing.

Fixed by leaving one turn earlier. With the last-day reserves fix below:
**+$1,033 +/- $694, significant.**

### The mixed herd never ran
`_empty_structures` and the `PLACE` picker both took the **first** entry of
`ANIMALS` matching the structure kind, which for a pasture is always `COW`. So
with `COW:4,SHEEP:3` the sheep were bought ($1,500), never carried, never
placed, and never sold — `SHEEP` is not in `MARKET_PARAMS`. Meanwhile the
pastures still reported as empty, so more cows were bought to fill them.

Both now pick by the remaining herd deficit. This is why v16's "mixed herd"
measured 13/24: it was inert.

### Livestock was re-bought while in a unit's hands
A pasture counts as empty until the animal is *placed*, `PICKUP` takes the whole
shed stock at once, and `PLACE` puts down one per turn — so for several turns the
agent saw a deficit with an empty shed and bought another wave. About $1,600.
The correct count (shed plus every unit's hands) was already in scope.

### Wheat and carrot were harvested one watering early
`WATER` adds a unit inside the bonus window, and the old rule emitted `HARVEST`
alone the moment `age >= max_yield_day` — before that day's watering. Carrot came
in at 2 units instead of 3, wheat at 3 instead of 4. **A quarter of every wheat
and carrot tile**, and `EXPECTED_YIELD` claimed the full figure, so the planner
also overpriced both. Melon was unaffected: it exits on the yield cap, which is
only reached after watering.

### The planner priced strawberry and tomato at half
`_crop_value` used the unfertilized yield while the agent deliberately fertilizes
every ongoing crop. Strawberry was valued at `(4p - 100)/16` when it actually
returns `(8p - 100)/16`. The supply forecast ten lines away already applied the
2x.

### `_fertilize_pays` was off by one
A production at age `p` is computed during the refresh of day `p-1`, and a
`FERTILIZE` at age `a` sets the flag through `a+2` — so it doubles productions at
ages `a+1..a+3`, not `a..a+2`. The old rule fired at strawberry ages 8, 11, 14
(three applications, one of them wasted on the final production, which it could
not affect). The correct rule fires at 9 and 13 and still doubles all four.

### The supply forecast double-counted spent tiles
Any standing ongoing crop contributed its **full** lifetime yield regardless of
how many productions it had already fired, for both farms. So `_scarcity` saw
more glut than existed and flipped climbing products into the dump bucket too
early — undercutting the v11 change that was the previous round's biggest win.

### Last-day reserves were left unsold
Feed wheat and fertilizer were still held back from the day-29 dump, and
`_feed_orders` kept buying wheat on day 29, turning cash into unsellable stock.

### Dead code and fragility
- The whole price-history subsystem (`_drift`, `_record_prices`, `_history`,
  `DRIFT_WINDOW`) ran every day and **nothing read it** — the forward forecast
  replaced it in v11. Removed. `_animal_value`, `CASHOUT_HOUR` and `SHED_CAP`
  were also dead; `CASHOUT_HOUR` was an env knob wired to nothing, so the
  round-3 sweep of it measured literally nothing.
- `configuration.marketParams` can override the price curves. The agent read
  only its frozen copy, so an override would silently mis-price everything with
  no crash and no signal. Now honoured, with a test.
- `SHED_TILE` was hardcoded to `(4,4)` while `boardSize` is configurable down to
  4. Now derived.
- `_tile_task` had one `None` return in a function whose callers iterate the
  result. The simulator swallows agent exceptions and substitutes a default
  action for the rest of the game, so that would have been a silent total loss.
- `BUY_PRODUCT` and `BUY_ANIMAL` are refused once the shed is full; neither
  order path checked.

### Result
**60/60 against `starter`, mean $66,374** (v16: $53,960). Against v16:
**+$4,991 +/- $1,463, significant**, 80% win rate. `tests/test_tables.py` now
pins every hand-derived table — crop constants, production ages, animal rates,
the shop table, the tick rate and the market-param override — to the simulator.

## Also tried this round

- **Adversarial opponents.** `KAGG_PLANNER_1` / `KAGG_MIX_1` turn the agent into
  a specialist opponent. Against a melon monoculture, a strawberry monoculture
  and a cow-and-strawberry farm it wins 16/16 each. Specialists are weak: a
  strawberry monoculture scores $4,042, because strawberry needs 16 days and
  there is no early cash.
- **The planner counting its own pipeline.** Re-planning every turn without
  knowing what it already has growing looks like an obvious gap. Adding it: 42%
  win rate, not significant. Adding the opponent's too: 0/20. The per-turn
  marginal pricing already handles it.
- **Banning crops** to stop melon over-production: banning melon costs
  -$992 +/- $2,609. Not significant either way.
- **Herd size** at 4, 6, 8 and 10 cows: all inside the noise. Capital, not tiles,
  is the limit.

## Where the money actually goes

`tools/revenue.py` reconstructs sales per product from the market inventory
delta. Combined across both farms in one match:

```
product      units   revenue   avg $  peak $
MILK           672    172510     257     289
STRAWBERRY     431    101935     237     271
FERTILIZER     174     14198      82     100
WHEAT          278     12642      45      51
CARROT         213      9798      46      57
TOMATO         134      9391      70      81
EGG            160      9001      56      63
MELON          197      8303      42     272
WOOL            29      6384     222     229
```

---

# Exploration round 5

Every strategy was implemented behind an independent `KAGG_*` switch and
compared with frozen `agents/v20_audit.py`. The new benchmark swaps seats for
every seed; reported differences use the seed-pair as the sampling unit.

## Isolated results

| Experiment | 40 paired seeds vs v20 | Decision |
| --- | ---: | --- |
| Effective fertilized-yield projection | +$783 +/- $519 | keep |
| Expected future shop demand | +$2,106 +/- $1,088 | keep |
| Partial scarcity liquidation | -$1,736 +/- $852 | reject |
| Integrated sale-order loss | +$12 +/- $7 | disabled; immaterial |
| Fertilized first-wave melon race | +$994 +/- $1,369 | disabled; unresolved |
| Deadline-aware seasonal quotas | +$97 +/- $1,932 | disabled; unresolved |
| Opponent hidden-stock trigger | -$1,013 +/- $697 | reject |
| Four-cow NE dairy expansion, day 10 | -$372 +/- $1,206 | disabled; unresolved |

Ten-unit sale lots lost -$8,009 +/- $1,318. Delaying the herd to day 3 lost
-$11,277 +/- $1,965. A seven-cow herd reached 57% held-out wins but only
+$658 +/- $869, so the existing four-cow/three-sheep herd remains the default.

The melon-race policy correctly buys fertilizer, applies it at age 5, reaches
the cap at age 8 and sells immediately. Against the pure-melon specialist it
still reduced our advantage by roughly $4k because v20 already exploits that
opponent without paying for fertilizer.

## Combined result

Effective-yield projection plus future-shop demand:

```
development  seeds 0..59        67% wins   +2176 +/- 910
held-out     seeds 100000..100059 61% wins  +1676 +/- 931
```

Held-out regression pool, 20 paired seeds per opponent:

```
v10 livestock       40/40
v12 fertilize       40/40
v16 endgame         37/40
melon specialist    40/40
strawberry specialist 40/40
dairy specialist    32/40
aggregate          229/240
```

Only the two replicated planner fixes default on. All other implementations
remain switchable for future tuning: `KAGG_PARTIAL_SCARCITY`,
`KAGG_EXACT_SELL_ORDER`, `KAGG_SELL_LOT`, `KAGG_MELON_RACE`,
`KAGG_SEASONAL_PLANNER`, `KAGG_HERD_EXPERIMENT`, `KAGG_HERD_START_DAY`,
`KAGG_HERD_BUY_PER_DAY`, `KAGG_OPPONENT_STOCK`, and
`KAGG_DAIRY_LAND_COWS`.

---

# Exploration round 6

The benchmark now reports ties as half-points and clusters uncertainty by seed;
the two seat-swapped games are not treated as independent samples. Variants are
loaded in isolated modules, preventing `KAGG_*` settings from leaking into the
opponent. All tuning used new seed ranges starting at 200,000.

## Diagnostics

The working livestock pipeline changed the workload materially:

```
movement  65.0%   (was 56.1%)
idle      13.9%   (was 28.5%)
work      21.1%
PICKUP      316
FEED        104
```

Two bugs explained most of the wasted motion and cash:

- Wheat picked up from the shed disappeared from the feed-purchase calculation,
  so it was bought again while still in a unit's hands.
- Scarcity omitted output already held on public tiles and future fertilizer
  applications the agent itself would make.

## Initial screen

| Experiment | 12 paired seeds vs v21 | Decision |
| --- | ---: | --- |
| Count carried feed | +$3,483 +/- $2,559 | validate |
| Exact standing supply | +$1,795 +/- $1,360 | validate |
| Earlier fertilizer collection | +$682 +/- $1,043 | reject |
| Future-shop factor 0.75 | +$814 +/- $1,473 | reject |
| Drain factor 0.20 | +$430 +/- $935 | reject |
| Integrated crop revenue | -$25 +/- $304 | reject |
| Near-shed herd | -$11,808 +/- $3,796 | reject |
| Ten hands | -$7,834 +/- $3,070 | reject |
| Animal harvest batching | -$5,187 +/- $2,326 | reject |
| Duplicate-pickup budget | -$3,391 +/- $2,720 | reject |

Carried feed replicated at +$3,490 +/- $1,653 on a second range and
+$4,228 +/- $997 over 60 untouched seeds. Adding standing-supply accounting
reached +$4,588 +/- $1,040 before a one-time-crop double-count was removed.
After wiring the player identity into live scarcity calls, the corrected supply
increment scored 76% points (+$1,072 +/- $830).

## Herd tournament

The feed fix invalidated every earlier herd sweep. Seven cows beat the old
4-cow/3-sheep target at 71% points. Larger head-to-head results:

```
14 cows vs 10 cows   82% points   +1549 +/- 468
14 cows vs 16 cows   97% points   +7391 +/- 1147
```

Fourteen cow slots then scored 162/168 games (96% points) across crop-only,
strawberry-dairy, carrot, melon, land, front-runner and holder specialists.
Only about seven animals actually reach pastures; promoting `PLACE` completed
more of the herd but lost -$7,779 +/- $3,647. Purchase caps from 5 to 13 did not
improve match points. A final fresh range reversed the result: 14 cow slots
scored only 38% points against v21 while the accounting fixes with the original
mixed herd scored 84%. The 14-slot policy was rejected as league overfitting.

## Post-herd retuning

With 14 slots, crop harvest batching initially gained +$1,636 +/- $1,209 but
failed the 60-seed validation (42% points, +$361 +/- $522). Nine or ten hands,
near-shed placement, fertilizer priority, animal batching, feed reserves of one
or three days, and cash reserves from $200 to $800 all lost. Shed targets from
50 through 90 were behaviorally identical.

Final corrected v22 versus reconstructed v21 on seeds 2,200,000..2,200,059:

```
84% points   +3621 +/- 1019   significant score difference
```

Milk and strawberry are the business. Melon sells 197 units at an average of $42
against a peak of $272 — both farms dump it at the floor. Wool at 29 units was
the inert-sheep bug.

# Round 7: the first real opponent

> Reconstructed on 2026-08-20. An accidental `git reset --hard` during a signing
> check discarded the uncommitted copy of this log. Rounds 7, 7c and 7d are
> restored verbatim from the session that wrote them; round 7b's per-variant
> tables could not be recovered and are summarised instead.

Everything before this round was self-play against our own frozen versions and hand-written specialists. On 2026-08-19 `main.py` (v22) was submitted to Kaggle for the first time. Submission 55630506 validated and played one public episode, 94619184, and **lost**: 47,160 against 49,912 for "Howey do it".

## "Buying land loses" — WRONG, and the refutation is measured

The rejection at the top of this log rested on one structural claim: every tile needs about one action per day whatever is on it, so four quadrants need four times the hands, and the Fibonacci hire cost makes 16 hands cost roughly $4,000 a day.

The opponent ran 100 tiles on **12 hands**, which costs $376 a day.

```
hands   cost/day
    8         54
   10        143
   12        376
   16       2583
   20       6154
```

Our own model asks for `0.34` hands per tile (`KAGG_HANDS_PER_TILE`). The opponent needed `0.12`. The difference is what sits on the tiles. Wheat is planted, watered, and harvested inside four days and needs nothing else. Geese are fed and harvested in one pass down a row. Strawberry and melon demand daily attention for ten to sixteen days.

So the labour cost of land is not a property of land. It is a property of the crop mix put on it, and every land experiment in this log planted the extra quadrants with our existing high-touch mix.

## The compounding test error

Land was always tested alone, and hands were always tested alone.

- `KAGG_LAND` from 1 to 3 lost at every count, with `MAX_HANDS` capped at 10.
- Round 6 tested nine and ten hands on 25 tiles and lost -$7,834, because idle hands have nothing to do.

Neither test could have found the winning setting. `want_hands = min(MAX_HANDS, round(tiles * HANDS_PER_TILE))` means buying land without raising `MAX_HANDS` leaves 100 tiles to 10 hands, and raising hands without buying land leaves them idle. **Land, hands and mix have to move together or all three read as losses.**

## Why wheat and eggs beat strawberry and milk at scale

Final prices in the lost episode:

| Product | Day 0 | Day 29 |
| --- | ---: | ---: |
| Egg | 50 | 62 |
| Wheat | 27 | 54 |
| Strawberry | 128 | 279 |
| Melon | 256 | 13 |
| Milk | 169 | 139 |

The opponent produced eggs from 25 geese for half the season and the egg price still **rose**. Egg uses `log` above `I0` at `above_target 0.20`, so it cannot be glutted; bakeries and brunch spots drain it, and there is no floor risk. Wheat doubled because both players buy it as feed while the town drains it.

Our business is strawberry and milk, both `above_target 1.60`. They pay more per unit but the curve punishes volume, which is exactly why extra tiles never paid: we can only scale into products that collapse when scaled.

Melon fell from 256 to 13 by day 15. We planted 18 melons in the opening; that crash is ours.

Round 9 revisits this reading against 26 replays rather than one, and it does not survive: the top of the ladder sells the same premium goods we do.

## What the loss actually says

We lost by $2,752 with 25 tiles against 100. Per tile our engine is roughly four times better. The ceiling is the problem, not the engine.

## Open

1. Re-cost land with wheat and geese as the target product, not the current mix. Land, `MAX_HANDS` and mix must be swept jointly; sweeping any one alone reproduces the old wrong answer.
2. Measure actions per tile per day by crop, instead of assuming a flat 0.34.
3. Pull more leaderboard replays and check whether full-land wheat-and-egg is the field's dominant strategy or one player's idea.

## Round 7b: land fails on a labour budget the planner does not have

The round 7 replay said land works. A joint sweep of land and hands against frozen 0.22.0 said it does not, on 12 paired seeds each. Every quadrant count lost, and the diagnostic showed why: 41 of the newly unlocked tiles stood as weeds while `_land_profit` priced them as tended. The per-variant tables were lost with the uncommitted log; rounds 7c and 7d below repeat the measurement with the same conclusion.

## Round 7c: a labour budget, and why land still cannot be tuned into paying

Added `KAGG_LABOUR_BUDGET`. It estimates unit-turns per tile-day per crop, from actual required actions over the crop's occupancy, computes a daily capacity from the hiring ceiling, and stops the planner allocating tiles once projected tending demand passes it. When the budget is on, crops are ranked by value per unit of labour rather than value per tile-day.

12 paired seeds against frozen 0.22.0:

| Variant | Points | Seat-pair | Mean |
| :--- | ---: | ---: | ---: |
| budget, one quadrant | 67% | +576 +/- 1,282 | 55,545 |
| budget, `LAND=1` | 0% | -16,143 +/- 3,424 | 43,852 |
| budget, `LAND=2` | 0% | -20,344 +/- 1,979 | 37,308 |
| budget, `LAND=3` | 0% | -22,872 +/- 2,089 | 33,110 |

The budget on its own is mildly positive and unresolved: 67% points but +$576 +/- $1,282. It does not rescue land at any quadrant count or any capacity setting.

### The budget was not the binding constraint

A diagnostic match with the budget on and three quadrants bought: on day 11 the planner holds 50 unlocked tiles and plants 25 of them, leaving 43 empty. It is already restraining itself. Weeds still climb to 42 by day 20.

The real damage is on the other side of the balance sheet:

```
day 14   land  3 cows, 4 empty pastures, $3,828
         base  4 cows, 2 sheep,          $11,199
day 20   land                            $2,024
         base                            $12,033
```

The herd never completes. $7,000 of quadrants is bought with the cash that would otherwise have bought four cows and three sheep for $3,100, and milk is where the money is. We buy dirt instead of the business, and then cannot afford to work either.

Round 9 found a second reason the herd never completes, and it was a bug rather than a budget.

### Copying the opponent's engine directly also fails

Banning the premium crops and running geese, which is what episode 94619184's winner did:

| Variant | Points | Seat-pair | Mean |
| :--- | ---: | ---: | ---: |
| wheat and geese, one quadrant | 0% | -48,163 +/- 3,361 | 22,744 |
| wheat and geese, `LAND=2` | 0% | -56,471 +/- 2,730 | 14,761 |
| wheat and geese, `LAND=3`, 16 geese | 0% | -59,451 +/- 2,755 | 9,780 |

The engine loses by $48,000 **before any land is bought**. This does not refute the strategy. It says our agent cannot execute it: the goose pipeline needs wheat carried from the shed to 25 animals every day, and our logistics were built for seven animals next to the shed.

### Conclusion

Land cannot be made to pay by tuning. Every configuration tested loses, and the two candidate causes are both structural:

1. **Cash sequencing.** Land competes with the herd for the same early money, and the herd wins by a wide margin.
2. **Animal logistics.** A 25-goose engine is a different feeding problem from a 7-animal herd, and ours does not scale to it.

Both are strategy changes, which is what 1.0.0 is for. Neither is a parameter.

## Round 7d: pricing the quadrant as an investment

`KAGG_LAND_PAYBACK` replaces "buy as soon as affordable" with a return test. When the gate is on, a quadrant is bought only if the profit its tiles can still return before the season ends clears its own price, and only if the cash left over still covers the animals the herd is missing.

The valuation, `_land_profit`, prices tile by tile on the glut curve each previous tile creates, counts only complete crop cycles that fit in the days left, and nets out seed cost. `_land_workable` caps it at the tiles the day has spare unit-turns for, charging each distant tile `KAGG_LAND_WALK` extra turns for the walk, since movement is 65% of all unit-turns.

### What the valuation says

```
day  5, 25 tiles   $50,504
day 10, 25 tiles   $27,460
day 15, 25 tiles   $24,642
day 18, 25 tiles   $24,642
```

Against quadrant prices of $1,000, $2,000 and $4,000, every quadrant clears its price by more than an order of magnitude. The gate fires on day 11 and buys all three in three consecutive turns.

### What actually happens

12 paired seeds against `champion` (frozen 0.22.0):

| Variant | Points | Seat-pair | Mean |
| :--- | ---: | ---: | ---: |
| payback gate, margin 1 | 0% | -23,404 +/- 2,305 | 30,808 |
| payback gate, margin 4 | 0% | -23,021 +/- 2,079 | 33,745 |
| payback gate, margin 10 | 0% | -17,480 +/- 1,468 | 41,667 |
| payback gate, walk 6, margin 10 | 0% | -11,866 +/- 3,139 | 45,019 |

The result is monotone in how hard the gate is to pass. Every knob that makes land rarer makes the agent richer, and the best configuration is the one closest to never buying.

### The gap is the finding

The model predicts a quadrant returns about $27,000. Buying it costs about $23,000 in final money. That gap is not a pricing error — the price model is the same one the planner already uses to choose crops, and it wins matches with it.

The gap is execution. `_land_profit` values a tile at what a *tended* tile returns. The diagnostic in round 7b showed 41 of the new tiles standing as weeds. The valuation is not wrong about what land is worth; the agent is wrong about what it can do with it.

### What would change the answer

1. Watering and harvesting routed as trips over clusters, not per-unit nearest-job, so a far quadrant costs one walk for five tiles instead of five walks.
2. An opening that reaches land through a cash crop instead of out of the herd budget.
3. Only then re-run this gate.

Round 8 did the first of those and land started to pay. Round 9 tested the second and it lost.

### Status: reverted

`main.py` went back to the submitted 0.22.0 byte for byte. The payback gate, the labour budget and their knobs were removed rather than left as dead switches.


# Round 8: routing, then land, from measured labour and 26 ladder replays

Tooling first, then four experiments, two of which failed. Every number is paired, seat-swapped, and scored against the regression pool unless it says otherwise. `tools/bandit.py` ran the sweeps: sequential halving with a floor of 40 paired seeds per arm in round one, ranked on the paired money difference, with the survivor confirmed on a fresh block against the standing default.

## What failed

**A sell schedule instead of hold-or-dump.** Releasing stock at the town's daily drain, with the excess spread over the days left, scored 62% points against the pool where the default scored 91%, about -$8,700 a seed. Gating the schedule on whether the town can absorb the backlog before the season ends recovered most of it but still lost: 84% against 91%. A glutted product never recovers, so holding it only sells the same units later at a lower price. Reverted.

**A denial term in the crop planner.** Pricing each tile at our revenue plus what our extra volume takes off the rival's realised price, weighted by their standing supply of that crop. It loses monotonically in the weight: 89% points at 0.5, 90% at 1, 89% at 2, against 91% for the default. Against a mirror the term is symmetric and changes nothing at all, byte-identical episodes even at weight 10. Against a varied pool it pushes the farm toward crops that are already crowded. Reverted.

## What worked

**Trip routing.** A unit now prefers work within two tiles over higher-priority work further away; an emergency watering still outranks the trip. Radius 2 beat radius 1 and 3 and beat a sticky-target variant, and confirmed twice on fresh seeds: +$3,901 +/- $1,837 and +$4,306 +/- $1,309. Against the frozen 0.22.0 it scored 60% points and +$1,775 +/- $557 over 200 held-out paired seeds. Movement fell from 65.0% of unit-turns to 56.8%, work rose from 20.9% to 22.0%, and idle rose from 14.1% to 21.2%. Frozen as `agents_0.0.x/v0_23_0_trips.py`, 0.23.0.

**Land, on the third attempt, once the labour number was measured.** `tools/labour.py` attributes every work action to the tile the unit stands on and divides by the days that tile was occupied:

```
occupant      ops/tile-day   hands/tile
COW                   3.22        0.134
SHEEP                 2.94        0.123
STRAWBERRY            1.37        0.057
MELON                 1.20        0.050
WHEAT                 1.50        0.062
```

`KAGG_HANDS_PER_TILE` was 0.34 for every tile. Crops need a sixth of that and animals about a third. That single wrong constant is what killed every earlier land test: `want_hands = min(MAX_HANDS, round(tiles * HANDS_PER_TILE))` asked for 17 hands on 50 tiles, and the Fibonacci hire cost makes that unaffordable, so the farm bought dirt it could not staff.

With the measured figure the joint sweep of land, hands and herd finally clears: one quadrant, `HANDS_PER_TILE` 0.2, 12 hands and a herd of 6 cows and 4 sheep confirmed at +$5,614 +/- $2,208 on 80 fresh paired seeds. Against 0.23.0 it scores 72% points and +$5,037 +/- $1,062 over 200 held-out seeds; against the submitted 0.22.0, 80% points and +$6,698 +/- $1,365 over 100 seeds. A second bought quadrant still loses at every hand count tried. Frozen as `agents_1.0.x/v1_0_0_land.py`, 1.0.0.

## What the ladder replays say

`replays_kaggle/` downloads, summarises and reads real episodes. Twenty-six of them, gzipped to about 0.4 MB each:

```
player                money  tiles  hands  weeds  top sales
ning gu              145025     75     14      2  melon 144, milk 237, strawberry 313
Toni Blanco          125048     75     13      0  egg 31, melon 60, milk 200
CompilingCoder        99602    100     13      1  carrot 32, melon 108, milk 159
Marcin Skalski        75880     25      8      7  melon 110, milk 118, strawberry 84
```

This refutes the conclusion round 7 drew from a single episode. The field does not run wheat and eggs: the top of this sample sells melon, milk and strawberry, the same premium goods we sell. What separates them is scale, 50 to 100 tiles against our 25 and 12 to 14 hands against our 8, and tending, with zero to two weed tiles where we carry three to eight on a quarter of the board.

Banning melon, which is what copying the round 7 winner implies, scored 15% points and -$33,366 in the joint sweep. The engine is not the problem; the acreage was.

## Discipline note

A herd of 6 cows and 6 sheep won all three halving rounds at 94%, 98% and 94% points, then failed its confirmation at -$874 +/- $3,170 and was dropped. That is the same league-overfitting failure the herd tournament produced in round 6, and this time the abort rule caught it before it shipped.

# Round 9: why a second bought quadrant still loses, and the herd bug it uncovered

Question from the replays: every strong player on the ladder buys land, most of them two quadrants, so what are we doing wrong at 75 tiles? One real bug came out of it, and five candidate fixes died.

## The bug: bought livestock that was never put down

A diagnostic on the day-by-day state showed 1 cow and 4 sheep sitting in unit inventories from day 12 to the end of the season, with five empty structures standing next to them and $34,000 in the bank. Units picked the animals up every morning, carried them all day, and dropped them back in the shed at nightfall.

`PLACE` sat at priority 7, below watering, harvesting and fertilizer collection, so a carrying unit always found something else to do first. `_animal_orders` then counted the carried animals as held stock and refused to buy replacements, so the herd froze at five of the ten it wanted.

`KAGG_PLACE_PRIORITY` already existed and had been rejected in round 6 at -$7,779. Under 1.0.0 it is worth **+$3,408 +/- $2,099** on 80 fresh paired seeds, 97% match points against 91%. What changed is the board: with a quadrant of land and a measured labour cost, a completed herd has somewhere to live and something to eat. The herd now reaches ten animals by day 24 instead of stalling at five.

Against the frozen 1.0.0 the fix scores 78% points and +$5,456 +/- $809 over 200 held-out paired seeds. Against the submitted 0.22.0, 88% points and +$11,283 +/- $1,606. Frozen as `agents_1.0.x/v1_1_0_herd.py`, 1.1.0.

## Why a second bought quadrant still loses

At 75 tiles the farm rots. Measured on the same seed, one bought quadrant against two:

```
              plants  animals  weeds  money day 16   final
one quadrant      32       10      5        $7,687  83,626
two quadrants     48       10     13        $1,851  70,599
```

Weeds are not overgrown empty tiles. Tracing every tile transition, 99 of the 127 weeds at two quadrants came from **plants dying of thirst**, against 45 of 53 at one. Death rates per tile-day: 3.1% in the home quadrant, 8.4% and 8.0% in the two bought ones. The leak is small and constant, one to seven plants a day going unwatered at nightfall, and it compounds, because a dead plant costs the crop, a `DIG`, and a replant.

## Five fixes that did not work

| Fix | Result |
| :--- | :--- |
| Water only when it pays yield, alternating days otherwise | Deaths unchanged, and a third of all plant-turns sit one dry day from death |
| One quadrant per unit per turn, weighted by the work in it | 32% points at two quadrants; re-assignment thrashes |
| Raise the hiring ceiling | 60% at 14 hands, 44% at 16. Hire cost is Fibonacci: 12 hands cost $376 a day, 14 cost $986 |
| Buy land earlier by cutting the seed reserve | No effect at all, at any reserve from $10 to $80 a tile |
| Open with wheat or carrot for early cash | Loses monotonically: 92% at six tiles, 88% at ten, 54% at fifteen with two quadrants |

The hiring result explains the fourth: the reserve never binds, because until the first melon harvest on day 10 the farm simply has no money. The fifth says the melon those tiles would have grown is worth more than the land they would have bought sooner.

## Geese, retested now that placement works

Round 7c's goose experiment ran with the placement bug in force, so the geese were bought and never put down. Retested with the fix: 72% points at four geese, 44% at eight beside eight cows, 32% at eight geese. The engine is not held back by placement alone.

## What the ladder actually does at 75 tiles

```
ning gu      145,025   75 tiles   61 plants   14 animals   0 weeds   str42 mel12 whe7
Toni Blanco  125,048   75 tiles   64 plants   11 animals   0 weeds   whe35 str28
Hongjie04     78,031   75 tiles   72 plants    3 animals   0 weeds   str48 mel16 tom7
chizhu        87,469   50 tiles   37 plants   13 animals   0 weeds   whe29 mel8
```

Zero weeds, all season, on a board twice ours. They buy the first quadrant between day 4 and day 10 and the second by day 11 to 13, each time spending down to a few hundred dollars, and they run 12 to 14 hands. The gap is not the crop mix and not the hiring ceiling; it is that they can keep 60 to 70 plants watered and we cannot. Until a unit's day is planned as a route rather than as a sequence of nearest jobs, the second bought quadrant stays a loss.

# Round 10: one experiment per idea, then the mixture

Eight single-idea sweeps under the 1.1.0 baseline, each a separate `tools/bandit.py` run with a floor of 40 paired seeds per arm and the survivor confirmed on a fresh block. The baseline was held fixed across all eight so the ideas stay comparable, and only then were the winners mixed.

| Idea | Result |
| :--- | :--- |
| Selling: exact sell order, partial scarcity, sell lots | Default wins. Exact sell order is a near no-op, the other two lose |
| Liquidation and cash floor | **`KAGG_LIQ_DAYS=6` confirmed, +$2,644 +/- $811** |
| Forecast factors: drain, future shops | Best arm failed confirmation at +$1,800 +/- $2,201 |
| Planner: integrated value, seasonal quotas, melon cap, projection | **`KAGG_EFFECTIVE_PROJECTION=0` confirmed, +$4,791 +/- $2,039** |
| Logistics: pickup budget, feeder units, feed days, shed target | Best arm failed confirmation at -$1,111 +/- $2,195 |
| Batching and ordering | **`KAGG_CARE_BEFORE_WATER=1` confirmed, +$2,652 +/- $2,080** |
| Melon race and opponent stock | **`KAGG_OPPONENT_STOCK=1` confirmed, +$4,533 +/- $1,559** |
| Hands: more hands, higher hiring ceiling | Default wins. 0.28 hands per tile with a 14-hand ceiling scores 79% |

The projection result is worth naming: charging fertilized output to the glut curve was a 0.22.0 improvement, and on a bigger board it now costs money. A parameter that paid on 25 tiles does not have to pay on 50.

## The mixture

Seven combinations of the four winners, halving down over 120 paired seeds and confirmed on 100 fresh ones:

```
LIQ_DAYS=6 + EFFECTIVE_PROJECTION=0 + OPPONENT_STOCK=1   +9,685 +/- 1,843   CONFIRMED
```

The three compose almost additively, +$9,685 against a sum of individual effects of about $11,900. `CARE_BEFORE_WATER` drops out: every mixture containing it scored below the same mixture without it.

Against 1.1.0 the mixture takes 80% and 82% of match points on two independent 100-seed blocks, at +$7,039 +/- $1,655 and +$7,738 +/- $1,593. On the regression pool it is positive against all eight opponents at 97% of match points. Frozen as `agents_1.0.x/v1_2_0_market.py`, 1.2.0.

## Two measurement repairs

The incident that cost this repository its uncommitted work also reverted `tools/bench.py` to an older regression pool: three superseded agents and three specialists, with neither the champion nor `v20_audit` in it. Every sweep in this round ran against that weaker pool, which is why match points saturate near 100% in the tables above. The pool now carries the champion, the earlier 1.x versions, the submitted 0.22.0, `v20_audit`, `v16_endgame` and the three specialists.

A first reading of the mixture against the champion reported +$77,553 with 400 wins in 400 games. It does not reproduce: two fresh 100-seed blocks give +$7,039 and +$7,738. The number was an artifact and is recorded here so it is not quoted later.

# Round 11: five shots at the tending gap, all missed

The ladder had just priced the problem, so this round aimed at it directly. Seventeen episodes of 1.1.0 gave 9 wins and 8 losses, and the day-20 picture separates them cleanly:

```
              day 20        wins            losses
   our plants               34.3            32.5
   their plants             26.7            40.9
   our weeds                 3.8             4.9
   their weeds               4.2             1.1
   our money              19,495          18,071
   their money            13,952          23,994
   their tiles              66.7            62.5
```

We beat the players who buy a bigger board and leave it half empty, and we lose to the ones who turn 62 tiles into 41 plants. Our own 50 tiles carry 33. So the target is productive tiles, not acreage, and not weeds on their own: mid-season weed counts are close, 4.3 against 2.8. The season-peak counts that look alarming, 14 against 13, are mostly the last three days when both sides stop tending.

Five experiments against the 1.2.0 baseline, each its own sweep, floor of 40 paired seeds, survivor confirmed on a fresh block:

| Idea | Result |
| :--- | :--- |
| Water the tiles where water buys yield first, ordinary survival watering after | Default wins the sweep outright |
| Cap planted tiles at 30, 34, 38 or 42 so the day can cover them | Best arm confirmed at +$462 +/- $1,550, dropped |
| Dig weeds sooner: priority 5, 6 or 7 instead of last | Best arm confirmed at +$1,247 +/- $2,045, dropped |
| Cap melon tiles at 8, 12 or 16 | Best arm confirmed at -$149 +/- $1,435, dropped |
| Plant sooner (priority 6 or 4) or free tiles by shrinking the herd | Best arm confirmed at -$178 +/- $2,251, dropped |

Nothing shipped. All four knobs were removed again and the default reproduces byte for byte.

The read: the knob-level tending ideas are exhausted. Watering earlier, digging earlier, planting earlier and planting less all fail because they move work between tiles without creating any, and the day is already full, with 57% of unit-turns spent on movement. The next real gain has to come from the structural change the 1.0.x plan has carried since the start: a unit's day planned as a route over a cluster, which creates tending capacity rather than reshuffling it.

# Round 12: three textbook mechanisms, none of them news to the planner

The question behind this round: the farm sells melon, strawberry and milk before anything else, and round 9's replay read already said that is not the mistake — the field sells the same three. But is "premium first" actually optimal, or just what a greedy per-tile pricing model happens to produce? Three ideas came from named results in resource-allocation and market-microstructure theory, each implemented as its own `KAGG_*` flag and swept with a floor of 40 paired seeds, survivor confirmed on a fresh block, same discipline as round 10 and 11.

| Idea | Mechanism | Result |
| :--- | :--- | :--- |
| `KAGG_HERD_WATERFILL` | Let livestock bid for a tile against every crop by the same $/tile-day the planner already prices crops with, instead of reserving the first N empty tiles for the fixed herd list | Round 1 arm led at +$29,238 vs +$25,840 (91% vs 90%), confirmed at **-$1,003 +/- $1,935**, dropped |
| `KAGG_COURNOT_PLANT` | Price a planting at the inventory both farms' standing tiles will have pushed it to by harvest, not just the town's drain, so a crop the rival is already growing heavily prices lower before it actually gluts | Round 1 arm led at +$26,137 vs +$25,840 (88% vs 90%), confirmed at **-$2,641 +/- $2,110**, dropped |
| `KAGG_AC_LIQUIDATION` | Replace the uniform end-game sell-down (`kept_total / days_left`) with a front-loaded hyperbolic schedule, `frac = 1 - sinh(kappa*(d-1))/sinh(kappa*d)`, on the theory that the risk being hedged is the rival dumping first, not price volatility | Default won round 1 outright, confirmed at **+$0 +/- $0**, dropped |

All three flags were removed again; the default reproduces byte for byte.

**Water-filling and the Cournot term chase noise the model already resolves.** Both ideas assumed the planner is leaving money on the table by not accounting for something — the herd's own diminishing marginal value, the rival's standing supply. But `_crop_value` already quotes each tile at the inventory its own prior tiles this turn pushed it to, which is a one-farm water-fill by construction, and the herd reservation is capped at ten animals precisely because the animal-value curve saturates fast. Neither addition moved the *outcome* mix enough to clear noise at 100 seeds; both pointed the wrong way on the confirmation block, which is what an idea correcting a real but small mispricing looks like next to an idea correcting nothing.

**The liquidation curve is rarely the binding constraint.** At kappa 0.3 the front-loaded schedule does ask for meaningfully more than a sixth of the shed on the first day of the six-day window — the CI being exactly $0 wide says the two agents played identical actions on most of the confirmation block. `_hold_quota`'s cash-needed and shed-capacity forced sales, plus the opponent-dump threshold from round 10, already clear most held stock before the linear or the hyperbolic ramp is ever consulted. A schedule only matters when something is actually being held back, and by day 24 little is.

**The standing answer holds.** Round 9's replay read said the gap to the top of the ladder is acreage and tending, not crop selection, and this round is the same conclusion from the opposite direction: three mechanisms built to make crop and herd selection smarter than "premium first, land permitting" found nothing to correct. The planner's greedy per-tile pricing is already close enough to the theoretical water-fill and Cournot-adjusted solutions that the gap doesn't clear measurement noise.

# Round 12: the day plan that finally pays, and a benchmark that was lying

The ladder had said the same thing four times: in every loss the opponent held 75 tiles and we held 50, while our own utilisation was the better of the two, 84 to 96 per cent against their 56 to 91. Copying their composition failed once more first. A wheat rotation reserve, which is what the two 120,000-dollar opponents ran, scored +$1,223 +/- $2,116 on its own and lost monotonically beside a second quadrant: 72% of match points at twelve wheat tiles, 51% at twenty, 34% at thirty. A herd of 22 or 28 animals on two quadrants, which is what Zubatch ran with 29, scored 36% and 16%.

## The day plan

`ROUTE_CLUSTERS` gives each unit a strip of the working board for the whole day. Three details decide whether it pays:

- Split the tiles that carry work, not the acreage. Splitting the board evenly leaves a unit standing in bare ground while the next strip drowns.
- Fix the assignment for the day. Recomputing it per turn is what made the quadrant experiment in round 9 thrash at 32% of match points.
- Make the strip a preference, not a fence. A hard restriction leaves a unit fiddling with a low-priority job while a plant dies two strips away; a one-tile distance penalty keeps priority global and still holds units in their neighbourhood.

Confirmed at **+$7,140 +/- $2,085** against the pool, 98% of match points against 92%. Against the frozen 1.2.0 it takes 75% of match points and +$4,476 +/- $834 over 200 held-out paired seeds, and it is positive against all nine pool opponents at 97%. Frozen as `agents_1.0.x/v1_3_0_clusters.py`, 1.3.0.

## The benchmark was measuring against `starter`

Twice in this session a run reported a four-figure win rate: 400 games to nil, +$77,553, and later 200 to nil at +$78,642. The first was recorded as an unreproducible artifact. It was not an artifact. `tools/bench.py` defaults its opponent when none is named, and the copy that came back through a merge defaults it to `starter` rather than `champion`. Every bench call without an explicit opponent was scoring against the tutorial agent, whose mean is about 3,500 — exactly the opponent mean those runs reported.

Nothing that shipped rests on those numbers: every version gate in rounds 8 to 12 was either a `bandit.py` confirmation against the pool or a bench call with the opponent named. The default is now `champion` again.

The lesson for the log: a benchmark that cannot lose is not reporting a strong agent, it is reporting a weak opponent. The header line names the opponent on every run, and it should be read.

## One more repair

Editing `main.py` while a sweep runs in the background makes the worker processes import a half-written file. It produced a round of results where every arm, including the unmodified default, scored 1% of match points. Those results were discarded and the sweep re-run on a stable tree.

# Round 13: the herd the day plan can now afford, and why feed is bought

The three losses under 1.3.0 all showed the same two columns: they held 75 or 100 tiles against our 50, and they sold 194 to 298 fertilizer against our 95. Fertilizer is free — an animal makes one a day and nothing else in the game consumes it — so the second column is a headcount, not a policy. They ran 13 to 15 animals; we ran 10.

A herd of seven cows and five sheep confirmed at **+$4,106 +/- $2,307**, 97% of match points against 92%, and holds at 67% and +$3,718 +/- $1,019 against 1.3.0 over 200 held-out paired seeds. The same size lost in round 10 under 1.1.0. What changed is the day plan: twelve animals need feeding and collecting every day, and that is only affordable once a unit works a neighbourhood instead of crossing the farm.

Collection itself is not the gap. Measured over one season: 206 animal-days, 162 collections, 59 of those spent fertilizing crops, 102 sold. Promoting `COLLECT_FERTILIZER` above harvesting was swept and lost.

## Why the feed is bought rather than grown

The agent buys 168 wheat a season, about $7,158, at a price that climbs from $33 to $53 because both farms buy feed while the town drains it. Growing it looks obvious and it is not:

| Variant | Points |
| :--- | ---: |
| Eight tiles of wheat | 74% |
| Eight tiles of wheat, six days of feed reserve | 50% |
| Six days of feed reserve alone | 46% |
| A second quadrant with eight tiles of wheat | 40% |
| A second quadrant, twelve tiles of wheat, six days of reserve | 20% |

Eight wheat tiles do cut the feed bill, from 168 units to 132, about $1,600. They cost more than that in premium tiles displaced.

The reserve result has a harder cause, and it is the shed. Capacity is 100 items and **everything above it is discarded at the end-of-day drop**. Peak shed occupancy per three days, one season:

```
default, two days of feed     3   9  12  17  33  38  43  82  77  59
six days of feed              3  21  21  28  55  66  96 100 100 100
six days plus own wheat       5  16  47  60  68  97 100 100 100 100
```

A longer feed reserve pins the shed at the cap for the last third of the season, so every harvest after that is thrown away, and purchases are refused for three times as many turns. The two-day reserve is not an oversight; it is what the shed can hold.

Frozen as `agents_1.0.x/v1_4_0_herd.py`, 1.4.0.

## Strategies from the ladder that still do not transfer

A wheat-first farm, which two of the 120,000-dollar opponents run, was played head to head against the champion over three seeds:

```
all wheat, fixed planner        12,325  vs  90,547
wheat 3 : strawberry 1          18,838  vs  77,534
dynamic planner, melon banned   43,329  vs  68,204
default                         53,393  vs  54,606
```

The volume crops only pay on a board we cannot yet keep alive.

# Round 14: the farm was laid out backwards

Read off the replays, at day 20, mean walking distance from the shed:

```
player                money  animals  animals@   crops@
Jeff Marc E. Cadet  156,992       18       1.3      4.4
Rohan Jain          154,165       16       1.0      3.6
YoungCheol Son      145,122       14       1.2      4.7
ning gu             145,025       14       1.2      4.6
Toni Blanco         125,048       11       1.8      4.0
Ashutosh Ghodasara  123,188       10       1.2      4.2
us (1.4.0)           53,432       11       5.9      3.3
```

Every strong player keeps the herd against the shed and farms the far tiles. We did the exact opposite: animals at 5.9, crops at 3.3.

The mechanism is in the rules rather than in the prices. An animal wants three or four actions a day, and **every feeding starts with a PICKUP at the shed**, so a distant animal costs a round trip per feed. A crop wants one or two actions and carries nothing. Distance is cheap for a plant and expensive for an animal, and we had it the wrong way round.

`KAGG_NEAR_SHED_HERD` already existed, off by default, from an early round that tested it before there was land, a day plan or a twelve-animal herd. Turned on now it moves the herd to 2.3 from the shed and the crops out to 4.6, and against 1.4.0 it takes **82% of match points, CI 78 to 87, at +$4,925 +/- $712** over 200 held-out paired seeds. On the pool it is positive against all eleven opponents.

Frozen as `agents_1.0.x/v1_5_0_layout.py`, 1.5.0.

## The sweep nearly threw it away

`bandit.py` ranks arms on the paired money difference, and on that statistic the default beat this change in both rounds: +$28,073 against +$26,802, then +$26,974 against +$24,749. Match points said the opposite in both rounds, 94% against 88% and 92% against 84%, and the head-to-head against the champion settled it at 82%.

The pool is nine opponents, most of them superseded versions that lose badly. Money against a weak field is dominated by how large the blowouts are, and the layout change trades a little of that for winning more games against a strong one. The competition scores wins.

Ranking on money was adopted in round 10 for a good reason — it is the lower-variance statistic and the sign test throws information away. It is still right for tuning a knob. When money and points disagree across rounds, the head-to-head against the champion is the tiebreak, because it is the only one of the three that matches how the ladder scores.

# Round 15: the second quadrant stops being a labour problem and becomes a market one

With the day plan and the herd beside the shed, two quadrants were retested from the 1.5.0 baseline. One seed, side by side:

```
              day 20                     final
50 tiles      37 plants, 0 weeds, 32,771     93,000
75 tiles      57 plants, 5 weeds, 25,978     70,498
```

The farm now works the bigger board: fifty-seven plants standing and almost no weeds, where round 9 measured forty-eight plants and thirteen to twenty weeds. The money went the other way, and the crop counts say why. The extra tiles went to strawberry, thirty-six against twenty-three, and strawberry carries `above_target 1.60`. We stopped losing the tiles and started drowning the price.

Five attempts to price that better, all against the pool with a floor of forty paired seeds:

| Attempt | Points |
| :--- | ---: |
| Two quadrants, unchanged | 55 to 66% |
| Charge fertilized output to the glut curve again | 60% |
| Price the whole harvest down the curve, not the marginal unit | 57 to 60% |
| Believe half the town drain instead of a quarter | 50% |
| Ten to twenty-four tiles of wheat on the far quadrant | 45 to 57% |
| Three quadrants | 32% |

## Pricing a tile against our own standing harvest

`_dynamic_plan` quotes each tile at the market it will sell into and walks the quote down the curve for every tile it allocates in the same pass, which is what keeps a mix mixed. It had one blind spot: the quote starts from today's market inventory and ignores the harvest already growing on our own tiles. Planting the thirty-first strawberry was priced as if the thirty already in the ground did not exist.

Closing that — seeding the projection with `_farm_supply` over our own tiles — is more correct and does not pay: +$1,529 +/- $1,621 at best, interval across zero, and 59% of match points with a second quadrant. Reverted, and recorded because the reasoning is sound and the next person will think of it again.

## Where this leaves the acreage question

The ladder gap is real and unchanged: every strong opponent holds 75 or 100 tiles and we hold 50. What changed this round is the reason we cannot follow them. It is no longer that the far tiles rot. It is that our product mix has nowhere to put the volume, and the volume crops that would absorb it — wheat above all — are worth less per tile than the premium crops they displace, at every share tried.

Two ways out, neither tested yet. Sell into more products at once, so no single curve takes the whole harvest, which means a genuinely wider mix rather than a wheat quota bolted onto the same planner. Or find the execution the ladder leaders have that lets a hundred tiles of strawberry and milk clear at a price we cannot reach.

# Round 16: measuring the loss instead of counting weeds

Weeds are a symptom and a poor one: a tile that dies empty costs nothing, and most of the season-peak weed count comes from the last three days when both farms stop tending. `tools/losses.py` counts units instead — yield that died with a plant, yield still standing when the season closes, produce discarded by the shed, and animals that starved and left.

One seed, one quadrant against two:

```
                                  50 tiles   75 tiles
units lost with dead plants             14         37
units left standing at close            27         42
units discarded by the shed              6          0
animals starved and left                 0          0
```

About 32 units of extra loss, call it $8,000. The gap on that seed is $22,000, so the losses are real and are not the story.

The story is in what never got produced. With the same twelve animals on both boards we sold 185 milk and 129 fertilizer on 50 tiles, and 151 milk and 102 fertilizer on 75. Prices were within a few percent of each other, so this is not the market saturating, which is what round 15 concluded and got wrong. The extra crops take unit-turns from the herd, and an animal that misses its `CARE` loses a unit on its next production.

Promoting animal work directly does not recover it: with two quadrants, collecting before harvesting scored 60% of match points, caring before watering 57%, both together 48%, against 91% for the one-quadrant default.

## Two angles closed

The ten-order cap never binds. Across a full season the agent places 0.78 orders a turn and reaches ten on zero turns of 719, so nothing is being truncated.

The strongest opponent on the ladder is not selling cleverly. Reading episode 95178049 day by day, Rohan Jain and this agent both hold strawberry until day 20 to 22 while the price climbs from 128 to 268, then unwind into it. He sells 18, 42, 40, 50, 37, 26 on the even days; we sell 23, 24, 29, 29, 17. Same timing, same curve, twice the volume, because he farms twice the board. There is no sell-side trick to copy.

## Leftovers swept

Against the 1.5.0 baseline: the melon race scored 79% at either threshold, selling in lots of twelve 78 to 85%, and holding everything until liquidation 12%, all against 90 to 94% for the default. The melon race, unresolved since round 6, is now resolved: it loses.

# Round 17: an equal-acreage loss, and why we cannot copy the herd that caused it

1.5.0 rates 744.5, the best so far, ahead of 1.3.0 at 719.1 and 0.22.0 at 648.4, and takes 15 wins in 28 ladder games with a mean of 75,235 against 71,372.

Most losses still come from opponents holding 75 or 100 tiles. Episode 95267217 does not, and that makes it the useful one: Thái Phạm Công won 119,496 to 82,996 on **fifty tiles each**. The difference was the split between crops and animals.

```
day 16          us      them
plants          36        34
animals         12        16
day 24 plants   37        26
day 24 animals  12        17
sold fertilizer 103       256
sold milk       136       209
sold wool        67       168
```

They gave tiles to animals as the season went on; we kept planting. Fertilizer is free and nothing drains it, so a bigger herd is a larger free income, and milk and wool sit on curves our volume never reaches.

## Copying the herd size fails, and the reason is delivery

Head to head against 1.5.0 over 60 paired seeds:

```
nine cows, seven sheep              -8,087 +/- 1,857
nine cows, seven sheep, two geese  -19,906 +/- 2,323
eleven cows, nine sheep            -12,888 +/- 1,884
```

The day-by-day trace says why. With sixteen animals the wheat store runs to 2, 3 and then 0 from day 24, and nine or ten animals go unfed with eleven to sixteen missing their `CARE`. None starve — they simply stop producing for the rest of the season.

The feed logic is what starves them. `_feed_orders` targets `herd * FEED_DAYS` and `CARRIED_FEED` counts wheat already in unit inventories toward that target. With twelve units each holding two or three wheat, the accounting reads about thirty units in stock against a target of thirty-two, so the agent buys two at a time while the wheat never reaches the animals. The stock is real; the delivery is not.

Three fixes, all measured head to head:

| Fix, with sixteen animals | Result |
| :--- | ---: |
| Stop counting carried wheat as stock | -$14,000 area, worse |
| Four days of feed reserve instead of two | worse still |
| Four dedicated feeder units | -$91 +/- $2,799, parity |

Dedicated feeders close almost the whole eight-thousand-dollar gap, which confirms the diagnosis, and still do not make the bigger herd worth having.

On the standing twelve-animal herd, four feeder units scored +$1,668 +/- $943 on one hundred seeds and +$1,065 +/- $1,069 on a fresh block. The interval crosses zero on the confirmation, so under the acceptance rule it is dropped rather than kept.

## Two more angles closed

The shed target does not block feed buying. Raising the cap for feed purchases from 70 to the full 100 produced a byte-identical episode.

`replays_kaggle/summarize.py` now tolerates a null entry in a market order list. Some ladder agents emit one, and it crashed the summariser on the forty-four episodes pulled this round.

# Round 19: the melon thesis, priced properly and measured

Melon looks like the worst-valued crop we grow. It appears in **no shop**, so the only drain is the town centre at one unit a day, thirty for the season. Its glut curve is `sq` at `above_target 3.60`, the steepest in the game, over a depth of three hundred shared with the opponent. Round 7 traced it from 256 to 13 by day 15; we sell ninety to a hundred and thirty a season at an average of forty-two against a peak of two hundred and seventy-two. The seed costs eighty and locks a tile for ten days while we hold under six hundred dollars through day eight.

Two independent attacks, both measured, both dropped.

## Replacing a crop a successor would out-earn

`DIG` removes a live plant in one action, so a crashed melon can be cleared and the tile reused mid-season, when labour is not yet the binding constraint. The rule compares the standing crop's remaining earnings per day against the best alternative that fits the days it would free.

Two versions were needed before the measurement meant anything:

- The first compared the standing crop at **today's** price against a replacement priced at the market it would sell into, and excluded nothing. It dug freshly sown strawberries to plant strawberries — a hundred and fifty of them — and scored 23,815 against 58,390 on a single seed.
- The second quotes both sides the same way and only counts a **different** crop whose lifespan fits the freed days.

The corrected rule still fires on young strawberries rather than crashed melons, because it weighs a marginal standing tile against the *first* tile's rate for the alternative, while the planner walks that rate down the curve for every tile it allocates. Swept at thresholds 1.0, 1.2 and 1.4 against 1.6.0, the best arm confirms at **+$265 +/- $1,005**. Dropped.

## A finance-shaped valuation: horizon, discount and certainty equivalent

`_crop_value` is `(units * price - seed) / LIFESPAN`, which is an equivalent annual annuity at a zero discount rate — the standard way to compare projects of unequal lives, and the right family. Three things it omits, each added as its own knob:

- **Finite horizon.** Over the days that remain a tile is worth the whole cycles that fit, not a rate carried on for ever. At day 14 melon fits once and leaves five idle days; carrot fits five times and leaves none.
- **Discount rate.** A dollar on day ten buys the next animal; the same dollar on day twenty-six does not.
- **Certainty equivalent.** Quote the sale with the rival's standing crop already on the market. Their tiles are public and `_farm_supply` returns them exactly. Melon takes the deepest cut.

Against 1.6.0, first round of forty paired seeds each:

| Arm | Points |
| :--- | ---: |
| Default | 91% |
| Rival risk 0.5 | 90%, then 95% |
| Horizon value | 96% in round two |
| Discount 0.03 | 82% |
| Rival risk 1.0 | 86% |
| Rival risk 1.0 with discount 0.03 | 82% |
| Discount 0.08 | 75% |

The survivor, a half-weight certainty equivalent, confirms at **+$550 +/- $727**. Dropped.

The pattern across both attacks is the same one round 15 found when seeding the projection with our own standing harvest: the planner's marginal pricing already does most of this work, and every more-correct valuation bolted on top lands inside the noise. The melon diagnosis is right about the crop and wrong about the lever — the loss is realised at the point of **sale**, not at the point of planting, and `_sell_orders` already holds or dumps per product on the forward supply forecast.

All four knobs were removed and `main.py` reproduces 1.6.0 byte for byte.

# Round 20: does livestock land compete with crop land

A rules audit against the upstream source (`kaggle_environments/envs/kaggriculture/kaggriculture.py`, not just `RULES.md`) turned up one documentation bug and no agent gap: `RULES.md`'s shop table is missing `WHEAT` on the Ice Cream Shop, but both the real source and `main.py`'s own `SHOPS` dict already have it. Everything else cross-checked — wheat-for-feed, fertilizer-from-animals, the CARE payout rule, the single-product-shop 2x multiplier — was already handled correctly.

The one open question the audit raised: `_dynamic_plan` reserves the herd's tiles by a fixed count from day 0 (`NEAR_SHED_HERD`), never bidding them against crops the way `_crop_value` prices crop tiles. Three angles, all measured with `tools/bandit.py` against the pool.

## Herd size: the reservation is undersized, not oversized

Sweeping `KAGG_HERD_SPEC` down from the standing `COW:7,SHEEP:5` (40 paired seeds, round one):

| Herd | Diff vs pool | Points |
| :--- | ---: | ---: |
| `COW:7,SHEEP:5` (default) | +26,772 | 91% |
| `COW:5,SHEEP:4` | +26,062 | 84% |
| `COW:3,SHEEP:2` | +17,801 | 78% |
| no herd | -9,693 | 15% |

Shrinking the herd loses monotonically, so livestock is not crowding out crop land today. Sweeping up found the opposite: `COW:8,SHEEP:7` (15 animals) beat the default in round one and **confirmed on a fresh 100-seed block at +$3,959 +/- $2,406, 92% vs 86% points**. Cheap, real, not yet applied to `main.py`'s default.

## Delaying the reservation (`HERD_START_DAY`) loses, but for the wrong reason

`HERD_START_DAY=2/4/6` all scored **identically** — 60% points, +14,529 diff, byte-for-byte the same across all three — against the default's 91%. The knob does not do what it sounds like: `_animal_orders`'s `wanted` is read from the current tile plan, so before the threshold day no tile is animal-designated and **no animal is bought either**, not just unplaced. The three settings tie because whatever day the first quick crop is actually harvested is the real gate, not the knob. Delaying purchase by 2-6 days of a season where animals produce "forever while fed" costs more than the idle early tiles were worth. Dropped as tested; the buy-timing and tile-timing decisions need to be separated to test the real hypothesis.

## Decoupling buy timing from tile timing (`KAGG_EAGER_HERD`), built and dropped

Built in worktree branch `worktree-eager-herd` (not merged): `_animal_orders` requests the full herd deficit (`_herd_deficit`) from day 0 regardless of the tile plan, and `_dynamic_plan` only converts a tile to a structure once an animal is actually sitting bought-and-unhoused in the shed, claiming the nearest currently-empty tile to the shed rather than a tile reserved in advance. Land fills with fast crops first; animals move in as land and cash allow.

Two iterations, both against the pool, both losing:

| Variant | Points | Diff vs pool |
| :--- | ---: | ---: |
| v1 — first empty tile in board order | 57% | -14,000-ish |
| v2 — nearest-to-shed empty tile (matches `NEAR_SHED_HERD` geometry) | 64% | -13,317 |

`tools/losses.py` on seed 1 vs champion explains it: dead-plant tiles rose from 48 to 65 and shed overflow appeared (8 units discarded, was 0) under the eager variant. The tile a unit is allowed to work is fixed for the whole day by 1.3.0's day-plan/routing system; letting `_dynamic_plan` flip empty tiles between crop-eligible and animal-eligible on every call reshuffles that working set mid-day, the same thrashing round 9 already measured at 32% for a different mid-day-replan idea. The idea needs a routing fix — freeze the working-tile geometry once a day, same as everything else does — before it can be measured fairly. Not attempted this round.

**Kept: nothing applied yet.** `COW:8,SHEEP:7` is a confirmed, low-risk win sitting unshipped. The eager-buy idea is real but blocked on the day-plan system, not on the herd-vs-crop economics.

# Round 20: what a tile actually costs

`_crop_value` charges one thing: the seed. Two real costs never appear in it.

**Fertilizer.** For the ongoing crops the valuation doubles `units`, which is the benefit of fertilizing, and never charges the price. Fertilizer is free from the herd, but it is also a good we sell — ninety-five to a hundred and three units a season — so every application is a sale forgone. Strawberry needs about two applications to take four units to eight, roughly $120 at the traded price against a seed of $100. The cost basis of a strawberry tile is more than double what the planner believes.

**Labour.** `tools/labour.py` measured work per tile-day per crop in round 8: wheat 1.34, tomato 1.29, strawberry 1.26, melon 1.19, carrot 1.11. Multiplied by occupancy that is twenty unit-turns for a strawberry against three for a carrot, a seven-fold spread the valuation ignores entirely. Round 7c built a labour *budget*, a cap on the total, and reverted it at +$576 +/- $1,282; charging labour as a *cost* changes the ranking between crops instead of capping the sum, which is a different thing and had not been tried.

Both were added and swept against 1.6.0. On a single seed all three arms beat the default handsomely — 86,165 and 96,603 against 62,825 — which is exactly the kind of result the confirmation step exists to catch.

| Arm | Points |
| :--- | ---: |
| Fertilizer charged | 94% in round two |
| Wage 5 per unit-turn | 92% |
| Fertilizer plus wage 10 | 88% |
| Default | 91% |
| Wage 10 | 91% |
| Wage 20 | 92% |

The survivor, charging fertilizer, confirms at **-$395 +/- $2,013**. Dropped.

This is the fourth valuation refinement in three rounds to land inside the noise, after our own standing supply in round 15 and the horizon, discount and certainty-equivalent terms in round 19. The planner's marginal pricing — walking the quote down the glut curve for every tile it allocates in the same pass — appears to dominate whatever these terms add. The remaining lever on crop choice is not a better price for a tile; it is what happens to the harvest afterwards.

# Round 21: the farmer worked the last day alone

Two observations from the replays, one worth $1,356 a match.

## Nobody was hired on day 29

The hiring gate reads `hour < HIRE_HOURS and day < LAST_DAY`. The last day was excluded because hands are hired for a single day and that day looked spent. It is not: it is the richest harvest of the season, and it was being worked by the farmer alone.

Tracking standing yield through the close, on one seed:

```
day 27 hour  0   55 units standing      hour 22   14
day 28 hour  0   42 units standing      hour 22    8
day 29 hour  0   29 units standing      hour 22   29
```

Days 27 and 28 are cleared. Day 29 does not move at all, because one unit cannot reach twenty-nine units of yield spread over fifty tiles. Twelve of those were strawberry at about $200 and eight were milk and wool.

Hiring on the last day as on any other costs $376 for twelve hands and takes the standing yield from twenty-nine units to five. It confirms at **+$1,356 +/- $166**, 97% of match points against 93%, and holds at +$1,142 +/- $117 against 1.6.0 over 200 held-out paired seeds — the tightest interval in the log. On the pool it is positive against all thirteen opponents.

Frozen as `agents_1.0.x/v1_7_0_lastday.py`, 1.7.0.

## Tiles held for animals we cannot afford

Through day 8 the farm holds five bare tiles and two to five empty structures — seven to ten of twenty-five doing nothing — on a balance of $150 to $550. The strong ladder players have nineteen crops standing at day 2 where we have thirteen.

`NEAR_SHED_HERD` reserves all twelve herd positions on the first turn, whatever the balance. Releasing the ones the money cannot reach for another few days, and lending them to a crop short enough to be gone before the animal arrives, does exactly what it promises: crops standing at day 2 go from 13 to 19, bare tiles from 5 to 1, and the herd completes one day later.

It still loses. Swept at lead times of 2, 3, 4 and 6 days against 1.6.0, the default won its own sweep outright. A first version without the short-crop restriction was far worse — it lent the tiles to strawberry, which occupies them for sixteen days and strands the animal.

The board looks better and earns less. What the extra early crops return does not cover the herd arriving late, and the herd is where the compounding is: an animal bought on day 6 produces for twenty-three days.

# Round 22: the idle opening, diagnosed properly

The replays keep showing the same opening: through day 8 the farm holds five bare tiles and two to five empty structures, seven to ten of twenty-five doing nothing, while the strong ladder players have nineteen crops standing at day 2 against our thirteen. Measured over days 0 to 12 that is **131 idle tile-days**, which at thirty to a hundred dollars a tile-day is worth more than any single change shipped this week.

Three explanations were tested. The first two were wrong about the cause.

## It is not the reservation, and it is not the order

Round 21 released the herd tiles the balance could not reach. It lifted day-2 crops from 13 to 19 and lost anyway, because the herd completed a day later.

Filling the herd cheapest-first changes nothing: `COW:7,SHEEP:5` is already in cost order, and reversing it to dearest-first loses outright.

Ordering animals for *planned* tiles rather than built structures — cows and sheep share the pasture, so cows filling every built pasture could in principle starve the sheep of orders — produces a byte-identical episode.

## What the trace actually says

Instrumenting `_animal_orders` day by day:

```
day  0  wanted SHEEP 5, COW 7   money 1,560   buys COW 3
day  4  wanted COW 4, SHEEP 5   money   154   buys nothing
day  9  wanted COW 1, SHEEP 5   money  -207   buys nothing
day 12  wanted SHEEP 2          money 6,973   buys nothing
day 16  wanted nothing          money 18,434
```

The day-12 line looks like the bug — seven thousand dollars in hand and nothing bought — and it is not. Those two sheep were bought earlier and are sitting in the shed waiting to be placed, so `need - shed` is correctly zero. The herd is complete by day 16.

The real picture is simpler and harder: the opening float sits between **-$207 and +$154 for nine consecutive days**. The farm is not failing to spend; it has nothing to spend. Every animal is bought the moment the money exists, one at a time, and the tiles wait because a cow costs $400 against a balance that hovers at zero.

## Cheap animals to fill the gap

If the gap is cash, the cheapest animal should close it: a goose is $300 against a cow's $400 and yields from day 4 rather than day 8. Swept against 1.7.0 with two geese added to the herd in three configurations, plus a goose-free control at eight cows and four sheep:

The survivor was the goose-free `COW:8,SHEEP:4`, confirming at **+$474 +/- $2,259**. Every configuration containing geese lost the first round.

## Where that leaves it

The 131 idle tile-days are real and remain unrecovered. What the round rules out is that they are caused by the reservation policy, the fill order, the purchase logic, or the choice of animal. They are caused by the opening cash curve: melon, our best crop, pays nothing until day 10, and until then the farm is genuinely broke.

That points at the opening mix rather than the herd, and round 18 already measured the obvious version of that — sowing cheap seed to plant more tiles — as a loss. The lever, if there is one, is a crop that pays *before* day 10 without displacing the melon that pays after it.

# Round 23: what the actual leaderboard top does

Until now "the field" meant the opponents our own submissions had been paired against, rated around 700 to 800. `replays_kaggle/fetch.py` could not pull anyone else's episodes: other teams report a submission under `id` where our own report it under `ref`, so `_team_submissions` raised a `KeyError`. Fixed, and thirteen episodes pulled from the top five on the leaderboard — Ryo Hasegawa at 3159, Crop Dusta, tetsuya, Arman Tuganbaev, カワシギ.

They do not play like the opponents we had been studying.

```
                        top five        us
tiles                         75        45
hands                      12-15        12
wheat, share of sales      26.0%      4.9%
melon, share of sales       6.8%     20.5%
strawberry                 16.3%     21.4%
fertilizer                 20.0%     17.5%
```

Every one of the five holds exactly 75 tiles. Every one sells 194 to 422 wheat and only 66 to 149 melon. We do the reverse.

## The opening they all share

Tracing Arman Tuganbaev's 129,296 turn by turn, and then checking the pattern across all five:

```
player            first animal purchases              animals by day 6   first sale
Arman Tuganbaev   d0 sheep4, d4 cow1, d6 cow1, cow1                  5   d1 fertilizer
tetsuya           d0 cow2, d0 sheep3, d3 cow1, d4 cow2               8   d1 fertilizer
Crop Dusta        d0 cow1, cow1, sheep1, sheep1                      5   d2 fertilizer
Ryo Hasegawa      d0 sheep2, cow2, d7 cow3, d8 cow1                  4   d2 fertilizer
カワシギ            d0 cow2, sheep2, d3 cow1, d5 cow1                   6   d1 fertilizer
```

Three to five animals on **day zero**, and the first income is **fertilizer on day one or two**. Arman spends $2,000 on four sheep and $130 on thirteen wheat. We spend $1,040 on thirteen melon and have $1,560 left, which buys three cows, and our first real income is melon on day 10.

Fertilizer is one unit per animal per day and nothing else in the game consumes it, so their opening cash comes from a stream that costs no tiles at all. Ours comes from a crop that pays nothing for ten days. That is the whole difference in the opening float, which round 22 measured sitting between -$207 and +$154 for nine days.

Two other structural differences: Arman's movement is **48.5% of unit-turns against our 56.7%**, and he hires across the whole day rather than in the first four hours, ramping 2, 3, 6, 9, 13 as the money arrives. He buys his second quadrant on day 6 and his third on day 10; we buy one on day 11.

## Measured, and none of it transfers

Every arm below was swept against 1.7.0 with a floor of forty paired seeds.

| Arm | Points |
| :--- | ---: |
| Default | 96% |
| Ten wheat tiles and a melon cap of six, 50 tiles | 95% |
| Their whole package: 75 tiles, 20 wheat, melon cap | 55% |
| Their package with 14 wheat | 49% |
| 75 tiles, melon cap alone | 40% |
| Carrot bridge, 5 tiles to day 8 | 76% |
| Wheat bridge, 8 tiles to day 12 | 68% |

Buying animals before seed on the opening turns took three attempts to even take effect — the first reserved cash the seed order spent anyway, the second deadlocked because structures are only built once the animal is in the shed, the third asked `_herd_deficit` for a number the plan had already zeroed. Once it worked, it scored 86,829 against 59,272 on one seed, then confirmed at **+$2,194 +/- $2,290** and settled at **+$600 +/- $977** over 200 held-out paired seeds against the champion. Not significant, dropped.

## What this round establishes

The description of the target is now firm and comes from the real top of the ladder rather than from our own rating neighbourhood: 75 tiles, wheat as the volume crop, melon marginal, animals on day zero, fertilizer as the opening income.

The gap is not knowledge of the target. Their configuration scores half our match points when we adopt it, which means the constraint is still whatever makes our 75-tile farm earn less than our 50-tile farm — measured in round 15, unexplained since. Everything in this round was an attempt to buy that ceiling with a better opening, and the ceiling did not move.

# Round 25: throughput is unit-turns, and we were carrying air

Round 24 ended on capacity: wheat needs a tile turned over seven times and we cannot spare the turns. So where do the turns go? Measured on 1.7.0 over two seasons:

```
movement   56.2%
work       29.7%
idle        8.0%
```

The leaderboard top runs movement at 48.5%. Eight points of 6,000 unit-turns is about 480 actions a season.

## Carrying air

The op counts showed 352 `PICKUP` calls delivering 254 `FEED` and 38 `FERTILIZE`, and units holding wheat for **8,687 unit-turns** across the season. `_pickup_op` gave every unit that passed the shed its `ceil(hungry / n_units)` share of the feed and `ceil(needs_fertilizer / n_units)` of the fertilizer, whether or not that unit had anything to feed or fertilize. The load then rode around all day and was dropped back into the shed at nightfall.

Loading only what the unit's own strip will consume — the day plan already assigns each unit a set of tiles, so the count is available — takes pickups from 352 to 257 and wheat-carrying turns from 8,687 to 6,731. Work rises from 29.7% to 31.2% of unit-turns.

Confirmed twice on independent blocks: **+$1,788 +/- $1,388** and **+$1,755 +/- $1,467**. Against 1.7.0 it holds at +$1,782 +/- $794 over 200 held-out paired seeds, and it is positive against all fourteen pool opponents at 95% of match points.

Frozen as `agents_1.0.x/v1_8_0_loads.py`, 1.8.0.

## Working the tile underfoot instead of walking

A unit that picks a task two tiles away spends the turn walking. If the tile it stands on has work of its own, that turn could buy an action instead and the walk resume next turn. Measured, it raises the score on a single seed and loses in the sweep, because interrupting a walk means restarting it: mean walk length goes from 1.87 to 2.30 tiles and total movement *rises*. Both sweeps that included it preferred the pickup change alone. Removed.

## What the walk profile says

Distances between actions, one season:

```
walk length   1     2    3   4   5   6+
count       930   325  142  60  27  71
```

Median one tile, mean 1.87. The trip routing from 1.3.0 and the strip plan are already doing their work; there is no long-haul waste left to cut. The remaining 56% is the irreducible cost of a farm where every plant wants water daily and every animal wants feed carried from the shed.

# Round 26: finish work before the simulation stops

The 1.7.0 last-day hire removed most standing yield, but it did not realize all of the value. On seed 42 the final shed still held eight strawberry and four fertilizer. Their sell order was emitted on the state after the last processed turn. Across seeds 0 through 4, the final shed held 9.4 units worth about $918 at the final quoted prices. The final-day trace also spent turns on feeding, watering, digging and passing while saleable goods were still outside the shed.

Fourteen changes were first measured independently against frozen 1.7.0 on sixty fresh paired seeds each:

| Independent change | Seat-pair result | Points | Decision after screen |
| :--- | ---: | ---: | :--- |
| Protect an executable underfoot task for a later unit | +$5,296 +/- $1,515 | 82% | confirm |
| Stable daily work zones | +$1,629 +/- $1,409 | 56% | confirm |
| Fifteen animals | +$3,019 +/- $1,704 | 63% | confirm |
| Feed only production that can still finish | +$1,292 +/- $290 | 78% | confirm |
| Return to the shed one turn earlier on day 29 | +$1,110 +/- $202 | 83% | confirm |
| Prune final-day work with no terminal value | +$476 +/- $289 | 64% | confirm |
| Care only production that can still finish | +$436 +/- $354 | 62% | confirm |
| Reject final tasks that cannot fit before the deadline | +$202 +/- $107 | 64% | confirm |
| Count owned seeds as sunk choices in the crop planner | +$126 +/- $1,350 | 49% | drop |
| Choose the nearest shed dynamically | -$12 +/- $153 | 44% | drop |
| Double animal weight when assigning work zones | -$1,581 +/- $1,483 | 38% | drop |
| Ignore zone penalties for raw underfoot work | -$2,677 +/- $1,718 | 38% | drop |
| Four real feeder units | -$2,924 +/- $1,482 | 30% | drop standalone |
| Freeze empty-tile crop intent for a day | -$3,323 +/- $1,627 | 35% | drop |

The positive screens were then repeated on one hundred new paired seeds each:

| Change | Fresh confirmation | Points | Decision |
| :--- | ---: | ---: | :--- |
| Protect underfoot work | +$7,495 +/- $998 | 92% | keep |
| Stable daily work zones | +$1,488 +/- $1,179 | 64% | keep |
| Feed production deadline | +$1,555 +/- $228 | 83% | keep |
| Earlier final return | +$1,094 +/- $163 | 80% | keep |
| Care production deadline | +$432 +/- $229 | 57% | keep |
| Final task deadline | +$249 +/- $95 | 58% | keep |
| Final task pruning | +$227 +/- $167 | 60% | keep |
| Fifteen animals | +$483 +/- $1,319 | 50% | drop standalone |

The underfoot result is the main finding. A unit that stands on useful work currently consumes that task even when its zone score sends it elsewhere. Reserving one executable task for a later unit removes this coordination loss and reproduces strongly on a fresh block. The terminal and production-deadline changes are smaller, but their intervals stay above zero. The larger herd does not reproduce against 1.7.0, so the round 20 result is not sufficient to change the default.

## Mixing the confirmed changes

Eight combinations and the default entered sequential halving. The first forty-seed round ranked the full seven-change package first at +$8,867, the underfoot/return/feed package second at +$8,454, underfoot/feed third at +$7,626 and underfoot/return fourth at +$7,022. Those four advanced. On the next block the full package scored +$8,790 and the three-change package +$8,532. On the third block they scored +$8,648 and +$8,403. The full package then confirmed against 1.7.0 at **+$8,351 +/- $1,013 and 94% points** on one hundred new seeds.

The rank did not prove that all seven changes were useful. A direct one-hundred-seed ablation of the full package against the three-change package gave **+$88 +/- $872**. The four extra mechanisms were therefore removed as a group.

Each plausible addition was also screened directly against the three-change package on the same forty new seeds:

| Addition to underfoot, return and feed deadline | Result |
| :--- | ---: |
| Stable work zones | +$2,334 +/- $1,582 |
| Fifteen animals | +$286 +/- $1,624 |
| Care deadline | +$144 +/- $171 |
| Final task deadline | +$18 +/- $13 |
| Final task pruning | -$69 +/- $101 |
| Fifteen animals and three feeder units | -$3,155 +/- $1,846 |
| Fifteen animals and four feeder units | -$3,709 +/- $2,231 |

Only stable zones cleared the screen. It failed on the fresh one-hundred-seed confirmation at **-$418 +/- $1,086** and was removed. The feeder interaction is decisively negative, not a hidden route to the larger herd.

The cleaned three-change agent then beat frozen 1.7.0 on two hundred untouched paired seeds at **+$8,884 +/- $768 and 96% points**, with 383 wins in 400 games and no failures.

The regression-pool gate used forty more paired seeds per opponent. The agent was positive against all fourteen opponents, won 1,114 of 1,120 games for 99% points, and had no failures. Against 1.7.0 inside that gate it scored +$9,692 +/- $1,581.

**Kept:** protect one executable underfoot task for a later unit, return to the shed one turn earlier on day 29, and stop feeding when no production can complete before the simulation ends.

The release gate also compared this agent directly with the independently shipped 1.8.0 load-on-demand agent. On two hundred paired seeds it won 343 of 400 games at **+$6,084 +/- $780 and 86% points**. Against the common fourteen-agent pool, ten seeds per opponent, this agent scored +$35,814 and 96% points against 1.8.0's +$29,038 and 92%. The endgame agent won both tests, so it replaces rather than combines with the unconfirmed load-on-demand mechanism.

Frozen as `agents_1.0.x/v1_9_0_endgame.py`, 1.9.0.

# Round 27: the two agents compose

1.9.0 arrived from a parallel line of work and replaced 1.8.0's load-on-demand pickup rather than combining with it. Its release note gives the reason: measured independently against 1.7.0, four dedicated feeder units scored -$2,924, and the endgame agent beat 1.8.0 head to head at +$6,084 +/- $780 over 200 paired seeds.

Reproduced here on a fresh block of 150 paired seeds: **1.9.0 beats 1.8.0 at +$5,606 +/- $800, 86% of match points**. The replacement decision was correct on the evidence available.

But 1.8.0's mechanism was never measured *on top of* 1.9.0, only against the shared 1.7.0 ancestor. Restored as a knob on the 1.9.0 baseline:

```
+$3,224 +/- $1,068   100 fresh paired seeds
+$3,704 +/-   $890   150 held-out paired seeds
```

The two changes do not overlap. 1.9.0's `_protected_underfoot_tasks` fixes which unit *takes* a task; on-demand pickup fixes what a unit *carries* on the way. One is task assignment, the other is load sizing, and the round 25 diagnosis still holds: without it every unit passing the shed draws a share of feed it may have nowhere to deliver, and wheat rides in hand for thousands of unit-turns.

The combination is positive against all fifteen pool opponents at 97% of match points, 725 wins in 750 games.

Frozen as `agents_1.0.x/v1_10_0_endgame_loads.py`, 1.10.0.

The general lesson is the one the log keeps relearning from the other direction: a change measured against an old baseline says nothing certain about the current one. Round 14's near-shed herd had lost under 1.1.0 and won under 1.4.0; round 21's twelve-animal herd had lost under 1.1.0 and won under 1.3.0. This is the same pattern with the sign reversed — a mechanism dropped as redundant against one ancestor, still paying against another.

# Round 28: keep urgent work local and spend owned seeds

The baseline changed to frozen 1.10.0 before the release gate. Every result below is against `agents_1.0.x/v1_10_0_endgame_loads.py` unless another opponent is named. Screens use seat-swapped paired seeds.

## Independent task and logistics changes

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Disable on-demand feed pickup | -$3,978 +/- $1,924 | 26% | drop |
| Disable on-demand fertilizer pickup | -$87 +/- $923 | 51% | drop |
| Protect urgent underfoot work | +$3,253 +/- $2,008 | 71% | confirm |
| Reserve radius 1, regret 1 | -$126 +/- $1,214 | 50% | drop |
| Reserve radius 1, regret 2 | -$713 +/- $1,102 | 42% | drop |
| Reserve radius 2, regret 1 | -$1,328 +/- $1,430 | 38% | drop |
| Reserve radius 2, regret 2 | -$1,057 +/- $1,076 | 39% | drop |
| Resume an interrupted route | +$367 +/- $1,094 | 56% | drop |

The urgent protection changes one existing rule. A non-urgent task under a later unit was already reserved for that unit. Priority-zero work was excluded, so another unit could claim a dying plant from across the board while the unit on that plant walked elsewhere. Removing the exclusion confirmed at **+$1,979 +/- $1,077 and 64% points** on one hundred new paired seeds.

## Return and hiring sweeps

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Final return lead 1 | -$1,036 +/- $270 | 16% | drop |
| Final return lead 3 | -$35 +/- $73 | 61% | drop |
| Final return lead 4 | -$119 +/- $90 | — | drop |
| Hire window 8 hours | $0 +/- $0 | 50% | drop |
| Hire window 12 hours | $0 +/- $0 | 50% | drop |
| Hire window 24 hours | $0 +/- $0 | 50% | drop |
| Dynamic hiring, rate 0.1 | -$1,545 +/- $1,995 | 36% | drop |
| Dynamic hiring, rate 0.2 | -$5,732 +/- $1,321 | 12% | drop |
| Dynamic hiring, rate 0.3 | -$3,372 +/- $1,358 | 22% | drop |

The existing two-turn final return lead remains best. Extending the hiring window does not change the paired season result. Backlog-based hiring underhires and loses.

## Owned seed planning

The planner subtracted seed cost from its cash budget even when that seed was already in the shed. Four variants were measured independently:

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Owned seeds cost zero in the cash budget | +$1,705 +/- $1,429 | 62% | confirm |
| Owned seeds are sunk cost in crop value | +$357 +/- $1,717 | 56% | drop |
| Budget and value together | +$1,104 +/- $1,399 | 56% | drop |
| Freeze crop intent for the day | -$8,880 +/- $1,821 | 6% | drop |

The budget change did not stand alone on one hundred fresh paired seeds: **-$367 +/- $873 and 45% points**. It was retained only for an interaction test with urgent protection.

## Seventy-five-tile packages

Every package bought a second extra quadrant and raised the hand cap to fourteen. Each used forty paired seeds.

| Package | Without urgent protection | With urgent protection |
| :--- | ---: | ---: |
| Current crop and herd plan | -$20,912 +/- $2,863 | -$5,512 +/- $2,536 |
| Melon cap of ten | -$22,264 +/- $2,851 | -$7,128 +/- $2,339 |
| Fifteen animals | -$23,378 +/- $2,002 | -$5,336 +/- $2,388 |

Urgent protection recovers about $15,000 to $18,000 at this scale, but all six packages remain significant losses. The 75-tile ceiling is still task throughput, not crop mix or herd size.

## Interactions

Sixty paired seeds compared four combinations with the baseline:

| Combination | Result | Points |
| :--- | ---: | ---: |
| Urgent protection | +$2,345 +/- $1,549 | 62% |
| Protection and owned-seed budget | +$4,235 +/- $1,382 | 81% |
| Protection and route resume | +$2,059 +/- $1,512 | 63% |
| Protection, seed budget and route resume | +$3,836 +/- $1,452 | 77% |

Route resume reduces the result. The seed budget has a positive interaction with protection despite failing alone. Directly against urgent protection, the two-change package confirmed at **+$1,116 +/- $937 and 62% points** on one hundred new paired seeds.

## Release gate

The cleaned two-change agent beat frozen 1.10.0 on two hundred untouched paired seeds at **+$5,142 +/- $958 and 80% points**, with 319 wins in 400 games and no failures.

The regression-pool gate used forty more paired seeds per opponent. The agent was positive against all seventeen opponents, won 1,335 of 1,360 games for 98% points, and had no failures. Against the current champion inside that gate it scored +$5,826 +/- $1,736.

**Kept:** reserve urgent executable work for the unit already on its tile, and count owned seeds as zero-cost items in the crop planner's cash budget.

Frozen as `agents_1.0.x/v1_11_0_urgent_seed_budget.py`, 1.11.0.

# Round 29: buy seeds at the pace they can be planted

The 1.11.0 loss profile still showed 30 to 35 plants turning to weeds per season, up to four animals escaping, occasional shed overflow, and 13% to 14% idle unit-turns. The crop deaths lost only 3 to 10 units on the sampled seeds, but they identified a mismatch between buying seeds and completing the work they create.

Every screen below used forty seat-swapped paired seeds against frozen 1.11.0.

## Task and accounting changes

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Reserve every underfoot task for the unit on the tile | -$133 +/- $1,125 | 57% | drop |
| Put `FEED!` before `WATER!` | +$230 +/- $295 | 50% | drop |
| Let any shed unit pick up wheat for urgent feed | -$112 +/- $757 | 51% | drop |
| Reserve only the seed bill that the current balance can buy | +$346 +/- $605 | 50% | drop |

Protecting all work on one tile overcommits the local unit. Animal escape is not caused by the ordering of the two emergency classes or by a shed unit ignoring urgent feed outside its strip. The desired seed bill is also a useful reserve even when the current turn cannot buy it all.

## Stop planting late

| First blocked hour | Result | Points |
| ---: | ---: | ---: |
| 18 | -$394 +/- $1,299 | 42% |
| 19 | +$798 +/- $1,140 | 55% |
| 20 | +$1,800 +/- $1,473 | 66% |
| 21 | +$676 +/- $1,135 | 68% |
| 22 | +$170 +/- $961 | 46% |
| 23 | +$127 +/- $766 | 64% |

Hour 20 confirmed on one hundred fresh paired seeds at **+$1,757 +/- $851 and 64% points**. It does not compose with the stronger seed-purchase change below and was removed from the final package.

## Buy seeds in small batches

The existing order bought the full planned deficit of each crop. The dynamic plan can change before those seeds are planted, leaving paid inventory behind and creating work faster than the day can finish it.

Initial screens found +$1,888 +/- $1,405 for a batch of four and +$360 +/- $1,054 for eight. A second block found +$2,642 +/- $991 for two and +$852 +/- $936 for six. A common fresh block then selected the batch size:

| Maximum seeds per market turn | Result | Points |
| ---: | ---: | ---: |
| 1 | +$2,981 +/- $1,296 | 70% |
| 2 | +$1,698 +/- $1,181 | 64% |
| 3 | +$1,260 +/- $1,148 | 59% |
| 4 | +$1,751 +/- $1,323 | 68% |

One seed per turn confirmed on one hundred new paired seeds at **+$3,570 +/- $811 and 84% points**.

## Shed and labour controls

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Shed target 50 | +$382 +/- $662 | 48% | drop |
| Shed target 60 | +$289 +/- $621 | 50% | drop |
| Shed target 65 | +$308 +/- $618 | 50% | drop |
| Hand cap 10 | $0 +/- $0 | 50% | drop |
| Hand cap 11 | $0 +/- $0 | 50% | drop |
| Hand cap 8 | -$9,441 +/- $1,969 | 2% | drop |
| Hand cap 9 | -$1,178 +/- $1,231 | 41% | drop |

Fifty tiles already calculate a target of ten hired hands, so caps ten and eleven are inert. The idle turns are necessary peak capacity, not excess labour. Lower shed targets sell slightly earlier but do not resolve a material loss.

## Combination and mechanism check

Adding the confirmed hour-20 planting stop to the one-seed batch scored **+$23 +/- $865 and 41% points** directly against the batch alone on one hundred new paired seeds. The two mechanisms overlap, so only the batch remains.

On seed 42 the final seed inventory fell from three units to one. Yield lost with dead plants fell from ten units to one, although the number of tiles that became weeds rose from 33 to 37. The gain is not cosmetic weed reduction. Buying at planting pace prevents mature-value loss and avoids filling the shed with seeds for a plan that changes before execution.

## Release gate

The cleaned one-change agent beat frozen 1.11.0 on two hundred untouched paired seeds at **+$3,447 +/- $655 and 78% points**, with 314 wins in 400 games and no failures.

The regression-pool gate used forty more paired seeds per opponent. The agent was positive against all eighteen opponents, won 1,394 of 1,440 games for 97% points, and had no failures. Against 1.11.0 inside that gate it scored +$3,525 +/- $1,396.

**Kept:** buy at most one seed per market turn.

Frozen as `agents_1.0.x/v1_12_0_seed_pacing.py`, 1.12.0.

# Round 30: use the one-seed budget better

The baseline is frozen 1.12.0. The one-seed limit reduced abandoned inventory, but the surrounding cash reserves and the crop selected for that single purchase still assume bulk buying.

The following hypotheses were registered before testing:

1. Buy the cheapest, largest-deficit, or highest-value missing crop instead of the dearest crop.
2. Reserve only the cost of the next seed purchase for other market decisions.
3. Reduce or increase the per-tile seed reserve used by the land gate.
4. Re-tune the minimum cash reserve after seed purchases became incremental.
5. Buy two seeds during the first few hours, then return to one.
6. Stop buying seeds late in the day when a new purchase is unlikely to be planted.
7. Keep a short-lived purchase intent until its seed is planted, so replanning cannot change the next crop between turns.

Every change will first run alone against frozen 1.12.0. Only independently positive changes will enter combination tests.

## Purchase priority and seed bill

Forty paired seeds used one common block.

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Cheapest missing seed first | -$4,461 +/- $1,741 | 24% | drop |
| Largest crop deficit first | -$4,371 +/- $1,634 | 22% | drop |
| Highest projected crop value first | -$4,777 +/- $1,854 | 22% | drop |
| Reserve only the next seed purchase | -$10,314 +/- $3,729 | 22% | drop |

The dearest-first order is not an arbitrary tie-break. It preserves the scarce slow crops selected by the planner. The full desired seed bill also prevents other purchases from consuming cash needed by that plan.

## Cash gates

The first common block produced these results:

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Seed reserve 40 per empty tile | -$65,671 +/- $6,653 | 0% | drop |
| Seed reserve 60 per empty tile | $0 +/- $0 | 50% | inert |
| Seed reserve 100 per empty tile | -$1 +/- $3 | 50% | inert |
| Minimum cash 200 | -$3,501 +/- $2,466 | 45% | drop |

A seed reserve of 40 admits the land purchase before the farm can operate the extra quadrant. Values 60 to 100 rarely alter the purchase turn. Lowering the general cash floor spends working capital too early.

The remaining minimum-cash arms were also non-positive on forty paired seeds: 300 scored -$1,997 +/- $2,385, 500 scored -$372 +/- $952, and 600 scored -$185 +/- $1,262. The existing value of 400 remains.

## Adaptive morning batch

Buying two seeds only at the start of each day gave:

| Two-seed hours | Result | Points |
| ---: | ---: | ---: |
| 0 through 1 | +$466 +/- $864 | 54% |
| 0 through 3 | +$1,180 +/- $1,665 | 54% |
| 0 through 7 | +$435 +/- $1,051 | 54% |

All three screens used forty paired seeds. The four-hour window has the largest mean but does not clear its uncertainty interval, so it requires confirmation before any combination.

## Late purchase limit and planting acknowledgement

| Change | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Stop seed buying at hour 18 | -$576 +/- $607 | 45% | drop |
| Stop seed buying at hour 20 | -$394 +/- $613 | 39% | drop |
| Stop seed buying at hour 22 | +$1,322 +/- $627 | 71% | confirm |
| Wait until the previous seed is planted | -$35,756 +/- $3,185 | 0% | drop |

Stopping only for the last market-clearing hour removes purchases with little execution time. Earlier limits suppress productive work. Waiting for each seed to be acknowledged is too restrictive because several hands can plant in parallel.

The hour-22 limit confirmed on one hundred fresh paired seeds at **+$562 +/- $549 and 56% points**, with no failures. The four-hour morning batch failed its confirmation at -$865 +/- $959 and 48% points.

No combination was valid: the hour-22 limit was the only independently positive change. The cleaned candidate contains only that limit.

## Release gate

The cleaned one-change candidate beat frozen 1.12.0 on two hundred untouched paired seeds at **+$943 +/- $299 and 63% points**, with 239 wins, 23 ties, and no failures in 400 games.

The regression-pool gate used forty more paired seeds per opponent. The candidate was positive against all nineteen opponents, won 1,473 of 1,520 games for 97% points, and had no failures. Against 1.12.0 inside that gate it scored +$882 +/- $692 and 66% points.

Across ten diagnostic episodes, 1.12.0 bought 1.2 seeds per episode at hour 22. The candidate bought none. Both ended with zero seeds on average, so the gain comes from rejecting marginal final-hour work rather than removing visible closing inventory.

**Kept:** do not buy seeds during the final market-clearing hour of each day.

# Round 31: reinforcement-learned task routing

The baseline is the confirmed round-30 candidate. Earlier task-centric routing reduced movement from 56% to 48% and still lost, so movement itself cannot be the reward.

The design was registered before implementation:

1. Keep the economy, task generation, urgent-task class, underfoot protection, carrying constraints, and final return as hard rules.
2. Let a linear softmax policy rank only tasks inside the best safe class available to a unit.
3. Use final seat-normalized money difference as the reward, without a direct movement bonus.
4. Train with policy gradient against the frozen baseline on both player seats.
5. Train three models separately: basic task features, task features with the daily work zone, and task features with the previous route target.
6. Embed the winning weights for dependency-free inference and test every trained model against the frozen baseline on untouched seeds.

Only a model that beats the baseline on fresh paired seeds and passes the regression pool may remain.

## Training

The policy uses nineteen features: task priority, raw and zone-adjusted distance, continuation distance, local task density, zone membership, previous-target membership, and one flag for each task kind. A hard safe class still places emergencies before underfoot work, nearby work, and distant work.

Each model trained for eight policy-gradient iterations. Every iteration used ten new seeds in both player seats. Training used a softmax temperature of 0.2; deployed inference uses the highest-scoring allowed task.

The last checkpoints screened on forty fresh paired seeds as follows:

| Model | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Basic features | -$150 +/- $1,621 | 46% | inspect checkpoints |
| Daily zone | -$393 +/- $978 | 35% | inspect checkpoints |
| Zone and previous target | -$1,033 +/- $962 | 31% | drop last checkpoint |

The final checkpoint was not always the best training point. A separate twenty-seed validation block compared selected earlier checkpoints. Basic iterations four and six scored -$748 +/- $2,013 and -$440 +/- $1,644. Zone iteration four scored +$1,387 +/- $1,791. Memory iteration two scored +$773 +/- $1,670.

## Checkpoint confirmation

The two positive validation checkpoints received a common forty-seed screen that was not used for training or selection:

| Checkpoint | Result | Points | Decision |
| :--- | ---: | ---: | :--- |
| Zone iteration four | +$1,220 +/- $1,453 | 60% | confirm |
| Memory iteration two | +$166 +/- $921 | 52% | drop |

The zone checkpoint confirmed on one hundred more fresh paired seeds at **+$1,177 +/- $884 and 57% points**, with 114 wins in 200 games and no failures.

## Movement profile

Ten diagnostic episodes compared the learned policy with the frozen round-30 baseline:

| Unit turns | Baseline | Learned policy |
| :--- | ---: | ---: |
| Movement | 49.5% | 48.3% |
| Work | 31.8% | 31.7% |
| Idle | 14.9% | 16.2% |

The policy removes 1.2 percentage points of walking without reducing completed work. The reward contained no movement term, so this is an outcome rather than a trained proxy target.

## Release gate

The embedded deterministic policy beat the frozen round-30 baseline on two hundred untouched paired seeds at **+$1,065 +/- $504 and 60% points**, with 239 wins in 400 games and no failures.

The regression-pool gate used forty more paired seeds per opponent. The agent was positive against all nineteen opponents, won 1,462 of 1,520 games for 96% points, and had no failures. Against frozen 1.12.0 inside that gate it scored +$1,375 +/- $1,401 and 65% points.

**Kept:** a terminal-reward policy-gradient task ranker with daily-zone features, using the iteration-four checkpoint.

Frozen as `agents_1.0.x/v1_13_0_rl_routing.py`, 1.13.0.

# Round 28: why the second quadrant loses, traced to the end

Thirty-one ladder games under 1.11.0 gave a clean split: **4W-1L against opponents holding 25 to 50 tiles, 10W-16L against 75 or more**, and all sixteen losses were to a 75-tile farm. Across 285 recorded player-episodes the money by acreage is 35k at 25 tiles, 65k at 50, **75k at 75** and 69k at 100 — so 75 is the field's optimum, not the whole board, and twenty-four of the top thirty results hold exactly 75.

Reproducing seed 135888982 from a real loss, ours at 50 tiles against ours at 75:

```
day 15        50 tiles   75 tiles
plants              38         62
weeds                0          0
animals             12         12
final money    121,726     92,769
```

More plants, no weeds, same herd, and **$29,000 less money**. The farm is not failing to work the bigger board.

## The money is lost on the animals

```
                   50 tiles   75 tiles
milk sold               207        149
wool sold                99         57
strawberry sold         230        235
animal-days unfed      9.6%      32.4%
animal-days uncared   12.1%      38.2%
```

Crops are unchanged; the herd collapses. `CARE` banks a unit on every later production, so a third of days missed is a third of the milk and wool.

## The cause is a queue, not a shortage

Of 88 unfed animal-days, **81 had wheat already in a unit's hands** — the feed was carried, nobody arrived. Wheat carriers spend 60% of their turns walking and only 9.3% feeding, against 12.3% at 50 tiles.

The task counts explain it. Tasks emitted per season, 50 tiles against 75:

```
WATER!    162  ->  2,539
FEED      2,386 -> 3,155
CARE        831 ->   780
```

`WATER!` is emitted for a plant that will die tonight and carries priority 0, the same as `FEED!`. At 50 tiles two plants a day wake up in that state; at 75 tiles it is **26 of 62 from day 21 onward**. The herd waits behind a fifteen-to-one queue of dying plants.

## Four attempted reconciliations, all measured

| Attempt | Result |
| :--- | :--- |
| Weight the day-plan strips by work rather than tile count | Neglect 38.2% to 37.4%. The split was by tiles although an animal is three ops a day and a crop one, so this was a real defect — and not the binding one |
| Animal emergencies ahead of the plant queue | Neglect 32.4% to 8.1%, money **down** 85k to 78k: the plants die instead |
| More hands: 14 at 0.22 hands per tile, with animal priority | 103,597 on the seed, neglect 8.5%, and 69% of match points in the sweep |
| Fewer melons, capped at eight tiles | 115,695 on the seed, neglect unchanged at 35% |

Hiring is not the constraint people assume: the cost is `fib(n)`, so 13 hands cost $609 a day and 14 cost $986 against a $29,000 gap. Raising `MAX_HANDS` alone does nothing, because `want_hands` is bound by `HANDS_PER_TILE`; at 0.22 the farm does hire fourteen and the herd is saved. It still loses.

The default won its own sweep at 94% of match points against every reconciled configuration.

## What this establishes

The second quadrant does not fail on acreage, on weeds, on the crop mix or on hiring. It fails because at 62 plants the daily watering demand exceeds what the day can deliver, plants start each dawn one dry day from death, and their emergencies outrank the herd that earns most of our money. Feeding the animals first only moves the loss to the plants.

Every knob in this round trades one for the other. What would actually reconcile them is fewer watering-days per unit of yield — which is the crop mix, and every mix experiment in this log has lost — or more usable turns, and movement is already down to 56% with walks averaging 1.87 tiles.

All knobs from this round were removed; `main.py` reproduces 1.12.0 byte for byte.

# Round 30: the tended-plant ceiling

Round 28 traced the second quadrant's loss to a queue: at 62 plants, 26 wake each dawn one dry day from death, each emits a `WATER!` at priority zero, and the herd waits behind them. Two ways out were named — fewer watering-days per unit of yield, or more usable turns. Both were tried.

## Alternate-day watering does not work

`RULES.md` says a plant survives one dry day, and that water adds yield only inside the bonus window of a one-time crop or on a production day of an ongoing one. Outside those, skipping is free and the tile is watered on alternate days instead.

Measured at 75 tiles on the seed from a real ladder loss: money 92,769 to 86,633, animal neglect **worse**, 38.2% to 41.3%. A skipped safe watering becomes tomorrow's emergency, which is the priority-zero traffic that was starving the herd. This reproduces the round 11 result at the board size where it should have had every advantage.

## Capping the plant count does, almost

`KAGG_PLANT_CAP` stops the planner allocating past a fixed number of standing plants, leaving the rest of the bought quadrant bare. Same seed:

```
plants   animal-days uncared   money
   62               38.2%     92,769
   55               23.6%    104,789
   48               11.8%    118,686
   42               10.0%    120,361
   38                8.9%    109,962
```

At 42 plants the farm earns **120,361 against 92,769** uncapped, and the neglect round 28 identified is gone.

Across forty paired seeds the capped two-quadrant farm scores **90 to 91% of match points against the default's 91%**, where round 28 measured the same farm at 40 to 66%. The cap closes almost the whole gap without clearing it: on the reference seed 120,361 against 121,726 for the 50-tile default, a tie.

Scaling hands does not break the tie. The best arm, 45 plants with thirteen hands at 0.2 per tile, took 88% in the sweep and confirmed at **-$1,610 +/- $2,671** on a hundred fresh seeds. A larger herd on the freed tiles is worse: ten cows and eight sheep pay 101,319, twelve and ten pay 83,421, against 120,361 for the unchanged herd.

## What this settles

The binding constraint is neither acreage nor hiring. The farm tends about **forty plants and twelve animals**, and that number barely moves with the board or the payroll: 38 and 12 at fifty tiles, 42 and 12 at seventy-five capped, the same money to within noise.

So the second quadrant is no longer a loss, it is a break-even — buying it and leaving a third of it bare costs nothing and gains nothing. The next gain has to raise the tended-plant ceiling itself, not find more ground to put plants on.

All knobs from this round were removed.

# Round 32: the ceiling is unit-turns, and it is priced

Round 30 left the second quadrant at break-even and named the open question: raise the tended-plant ceiling itself. This round measures what that ceiling is made of.

## The day, turn by turn

At 75 tiles, per day around day 18:

```
              50 tiles   75 tiles
unit-turns         242        282
movement           55%        56%
idle             0-20%         0%
WATER ops           38          63
everything else     59          53
```

Idle is **zero** from day 12 onward at 75 tiles. Every extra plant is watered — 63 waterings for 63 plants — and the turns come out of the 36 a day the herd needs for feed, care and fertilizer collection. The farm is not neglecting the animals by choice; it has nothing left.

## Hiring cannot buy the turns

`HIRE_HOURS = 4` and `HIRES_PER_TURN = 3` cap hiring at **twelve hands a day** whatever `MAX_HANDS` says. That is why raising `MAX_HANDS` to 15 in round 28 produced a byte-identical episode.

Lifting the window to seven hours does hire more, and it loses. On the reference seed, fifteen hands cut animal neglect from 21.8% to 15.5% and cut money from 104,874 to 94,145; fourteen hands gave 98,734. The hire cost is `fib(n)` — twelve hands cost $376 a day, fifteen cost $1,596 — and over the eighteen days that matter the extra payroll is about $22,000, which is the whole gain.

## What a unit-turn is worth

Value per work-op at the prices that actually occur, market inventory 300 below neutral:

```
COW          $156 per op-day
MELON        $151
SHEEP        $111
STRAWBERRY   $105
TOMATO        $81
CARROT        $53
GOOSE         $45
WHEAT         $31
```

A cow is the best thing a unit-turn can be spent on, ahead of melon, and wheat is the worst by a factor of five. This is the arithmetic behind every failed wheat experiment in this log, and it says the herd — not the crop mix — is where an extra turn should go.

## Which makes the herd result surprising

On the reference seed, sixteen animals on **fifty** tiles pay 110,412 against 104,225 for the standing twelve, with neglect at 13.6%. The same sixteen on seventy-five tiles pay 89,153 at 28.6% neglect, and twenty on seventy-five pay 62,690.

Swept over forty paired seeds against 1.13.0, every larger herd still loses: 90% of match points at fourteen animals, 85% at sixteen, 76% at eighteen, 70% at eighteen with more sheep, against 96% for the default.

So the single seed was not representative, and the $156 an op is not collectable at scale. An animal's three ops a day do not include the walk to it or the wheat carried to it, and those are what the extra animals actually consume.

## Where this leaves the board

Full utilisation of seventy-five tiles is not blocked by ground, hiring, crop choice or herd size. It is blocked by unit-turns, the farm already spends every one of them from day 12, and the two ways to buy more — payroll and walking — are priced above what they return. The quadrant is worth buying and leaving partly bare; it is not yet worth filling.

# Round 33: four more ways to buy a unit-turn, and what a turn actually earns

Round 32 established the ceiling is unit-turns and that payroll cannot buy them. This round tried to free turns instead of buying them, and measured what each turn returns.

## Realized value per work-op

Attributing every work action to the tile the unit stands on, and every sale to its source, over one season on the reference seed:

```
source        ops   units   revenue   $/op
STRAWBERRY    849     239    57,631     68
COW           565     211    45,147     80
SHEEP         263      94    17,650     67
MELON         168      84    21,654    129
CARROT         10       5       327     33
```

Strawberry consumes **45% of all work actions and returns the least per action** of the three big earners. Melon returns nearly twice as much per action and takes an eighth of the work. The theoretical table in round 32 put a cow first at $156 an op; realised, it is $80, because the three ops a day exclude the walk and the wheat carried.

## Ranking crops by work rather than by time

`_crop_value` divides profit by `LIFESPAN` — value per tile-day. That is the right metric when ground is scarce. Ours is not: turns are. Dividing by `OPS_PER_TILE_DAY * LIFESPAN` instead ranks a tile by what it returns per action.

This is not round 20's labour charge, which subtracted a wage; a ratio and a subtraction pick different crops when the constraint binds.

On the reference seed it pays **125,215 against 104,225**, the largest single-seed gain in many rounds. Over sixty paired seeds it takes 93% of match points against the default's 92%, and head to head over 200 held-out seeds it settles at **-$438 +/- $339**. Significant, and negative. Dropped.

The single seed was not representative. The planner already walks each crop's quote down its own glut curve as it allocates, so shifting the ranking toward melon mostly moves the farm further down the one curve that has no shop demand behind it.

## Three ways to free turns, all measured

| Change | Result |
| :--- | :--- |
| Collect fertilizer only up to what the fertilize jobs will spread | 97,833 on the seed against 104,225; the collection is worth more than the turn |
| Batch animal harvests against `max_held` rather than every production | 109,663 on the seed, 92% of match points against 90%, then **-$1,277 +/- $482** head to head |
| Batch crop harvests | 98,504 on the seed |

Batched animal harvest is the interesting failure: a cow holds six and makes 1.5 a day, so harvesting every fourth day instead of every second saves 35 actions a season. It reads as a win on money-ranked sweeps and loses the head-to-head, which is the third time this round that the three measures disagreed.

## Method note

Money-ranked sweeps, match points and the head-to-head disagreed on both surviving candidates. Round 14 set the rule for that case — the head-to-head against the champion decides, because it is the only one of the three that scores the way the ladder does — and it rejected both. Without that rule this round would have shipped two regressions.
# Round 34: place future livestock near the centre

Frozen 1.13.0 placed every animal in the northwest quadrant. Literal relocation is unavailable: occupied animal structures cannot be dug, and placed animals cannot be picked up or sold. The only safe lever is the position of animals placed after land unlocks.

Central future placement reduced mean distance from 2.249 to 1.857 and used the northeast quadrant, but it was neutral at **+$232 +/- $721** over 100 paired seeds. Rebuilding empty outer structures was also neutral at **+$100 +/- $614**. Holding four or six herd slots until land unlock lost $9,000 to $11,000.

The trace showed why. Central placement puts the final six animals down on day 9 instead of spreading placement over days 9 to 11. The existing feed reserve still sees the old six-animal herd, causing a transient feed shock. Two- and one-day incoming-animal feed reserves lost **-$3,141 +/- $1,203** and **-$2,209 +/- $1,087**. No central-only arm qualified for release.

# Round 35: pace the herd across the land boundary

The baseline is frozen 1.13.0. Round 34 showed that central placement is mechanically effective but turns the final herd expansion into one six-animal burst. Earlier broad timing changes were too expensive: delaying four or six slots lost about $10,000, and reserving feed for every incoming animal lost $2,000 to $3,000.

The following narrower hypotheses were registered before implementation:

1. Keep the opening unchanged, then limit post-land livestock additions to one, two, or three animals per day.
2. Hold only the final one, two, or three sheep slots for northeast land instead of the rejected four- and six-slot delays.
3. When first land and livestock compete for the same cash, reserve and order land first so the next livestock batch can use the central ring.
4. Gate only a post-land purchase burst larger than two animals when available wheat cannot feed the expanded herd for one day.

Each mechanism will run alone on the same seat-swapped seed block. Central placement will be combined only with a mechanism that first improves frozen 1.13.0 independently.

Initial screen against frozen 1.13.0 used 20 paired seeds `743100..743119` and 40 games per arm:

| Arm | Mean paired delta | Points | Result |
|---|---:|---:|---|
| Post-land limit 1 per day | -$133 +/- $261 | 50% | neutral-negative |
| Post-land limit 2 per day | $0 +/- $0 | 50% | inert |
| Post-land limit 3 per day | $0 +/- $0 | 50% | inert |
| Hold one sheep for northeast land | -$3,254 +/- $2,288 | 32% | reject |
| Hold two sheep for northeast land | -$123 +/- $3,082 | 55% | neutral |
| Hold three sheep for northeast land | -$5,128 +/- $3,914 | 32% | reject |
| Reserve and order land before livestock | +$1,452 +/- $1,170 | 68% | advance |
| Gate a post-land burst on one-day feed | $0 +/- $0 | 50% | inert |

The active post-land purchase burst is normally no larger than two, so limits two and three and the feed gate do not fire. Holding even one slot damages production. Land-first is the only arm eligible for fresh-seed confirmation and later combination with central placement.

Land-first confirmed on 100 fresh paired seeds `743200..743299`: **+$1,413 +/- $784**, 64% points, 111 wins and 32 ties over 200 games, with no failures. It qualifies for combination with Round 34's neutral central-placement arm.

The combination screen used 40 paired seeds `743400..743439`. Land-first plus central placement scored **+$2,224 +/- $1,499**, 69% points, against frozen 1.13.0. Against land-first alone, however, central placement added only **+$332 +/- $1,272**, 59% points, which is neutral. The central increment requires a larger direct confirmation before it can be selected.

Central placement then confirmed directly against land-first alone on 100 fresh paired seeds `743500..743599`: **+$1,052 +/- $784**, 58% points, 116 wins over 200 games, with no failures. Both components now have independent positive confirmation.

The combined candidate confirmed against frozen 1.13.0 on 200 fresh paired seeds `743800..743999`: **+$2,068 +/- $668**, 67% points, 268 wins over 400 games, with no failures.

Geometry over 32 fresh episodes `744100..744131`:

| Agent | Northeast placements | Mean central distance | First-land day |
|---|---:|---:|---:|
| Frozen 1.13.0 | 0 of 384 | 2.333 | mean 9.25, range 9-11 |
| Combined candidate | 164 of 424 | 1.514 | day 9 in all episodes |

The extra 40 placements are early replacements after the known day-9 feed shock, not late uneconomic purchases. A traced 15-placement episode bought three replacements on day 12, restored the herd by day 13, and made no later livestock purchase. Existing general feed reserves and standalone pacing arms were already rejected, so this round does not combine them post hoc.

Regression pool over 10 paired seeds per opponent, 400 games total: 390 wins, 98% points, all 20 opponents positive, and no failures. The candidate beats frozen 1.13.0 in this pool by +$2,758 +/- $2,691 and is positive against every earlier release and specialist.

Selected candidate: land-first ordering and central future-herd placement default on. All rejected Round 35 timing limits and feed gates were removed. The cleaned default is score-identical to the tested two-flag candidate over a final five-seed equivalence check. The suite passes 140 tests and Ruff.

Frozen as `agents_1.0.x/v1_14_0_central_herd.py`, 1.14.0.

# Round 36: pricing a task instead of ranking it

The task list has always been ordered by a fixed table — `WATER!` and `FEED!` at zero, `FEED` at one, `WATER` at two, down to `DIG` at nine. It cannot tell a dying strawberry from a dying carrot, and round 28 measured 26 of 62 plants waking one dry day from death at 75 tiles, all raising priority-zero work that is then served in distance order.

Three ways to price the work instead, measured against 1.14.0.

## What a task is worth

`_task_worth` returns dollars: a feed is the animal's daily rate times its product price times the feed reserve, a care is one unit of that product, a `WATER!` is the standing crop that dies tonight, a harvest is the yield held on the tile.

**Collapsing rank into value** — subtracting value buckets from the priority number — pays 125,215 against 104,225 on the reference seed and takes 68 to 84% of match points against the default's 98%. Flattening everything valuable into priority zero destroys the ordering that already worked.

**Value as a tiebreaker inside a priority** changes nothing at 50 tiles, where emergencies are rare enough that there are no ties to break, and loses at 75.

**Value as a feature of the learned router** is the version that nearly worked. The 1.13.0 policy scores candidates on priority, raw distance, walking distance, continuation, density, zone membership, target continuity and a one-hot of the task type — nineteen features, no value among them. Adding a twentieth and sweeping its weight alone, the other nineteen frozen:

```
weight 0.05    107,849
weight 0.15    128,605
weight 0.40    126,396
weight 1.00    110,999
```

At 0.15 it takes **98% of match points** over sixty paired seeds and confirms at **+$418 +/- $964** on a hundred and fifty fresh ones. The interval crosses zero, so it is dropped.

## What this says about the question

Dynamic task valuation is not wrong: the best weight beats the default on two of three measures and the third is positive but not significant. What it is not is a large effect, and the reason is that the fixed table already encodes most of the same ordering. An emergency really is worth more than a harvest, the table says so, and the value function agrees. The part the table gets wrong — which of two emergencies to serve first — is worth a few hundred dollars, not a few thousand.

The right next step is a full retrain of all twenty weights rather than a one-dimensional sweep around weights fitted without the feature. `tools/train_routing.py` supports it.

All three knobs were removed and `main.py` reproduces 1.14.0 byte for byte.

# Round 37: Agent 2.0.0 plans work before it walks

Status: architecture and experiment plan only. No Agent 2.0.0 policy has been implemented or measured.

The fixed baseline for every score comparison is `agents_1.0.x/v1_14_0_central_herd.py`. The current `main.py` is byte-identical to that file. The later Round 36 commit changed only this experiment log.

## Hypotheses registered before implementation

1. A stable ordered route for each unit will reduce target changes and repeated walks.
2. A task graph will keep pickup, feed, care, build, place, plant, water, harvest, drop and sale dependencies valid.
3. Local plan repair will preserve useful work after a small state change better than full replanning every turn.
4. A layout scored by expected service flow will need fewer unit-turns than a layout scored only by crop value and central distance.
5. An investment is profitable only when the available units can execute its work. The economy planner must ask the route planner for this cost.
6. Reinforcement learning will be more useful for choosing whole plans or search operators than for choosing one next tile.

Round 37 is an architecture roadmap, not one executable implementation plan. Every stage needs a smaller reviewed subplan before code starts.

The behavior-equivalent foundation is created from 1.14.0. Later mechanisms branch in separate worktrees from their accepted predecessor because routing, layout and economy need the new typed infrastructure. Every score run still compares directly with frozen 1.14.0 and also measures marginal change from its immediate predecessor. A mechanism can enter a combination only after both comparisons pass its registered gate.

Before each experiment campaign, record and verify the `kaggle-environments` version and configuration against a recent live replay. Local 1.32.7 and replay 96047508 both use `townCenterSellInterval=24`, while current upstream prose says 12 and the upstream configuration file says 24. A benchmark with configuration drift is invalid.

## Critical reading of 1.14.0

The current agent is a successful policy, but it is not the target architecture:

- `agent()` owns market belief, portfolio, layout, buying, task creation, safety, pickup, unit assignment and action formatting.
- `_dynamic_plan()` mixes economic value, budget, owned seeds, crop deadlines, herd composition and tile position.
- `_tile_task()` and `_animal_tasks()` create valid work, but raw tuples connect generation, priority, pickup, routing, action conversion and tests.
- `_cluster_plan()` freezes a spatial zone for one day. It does not freeze an ordered route.
- `_route_targets()` remembers only one destination per unit.
- `_route_rl_choice()` ranks one next task inside a hard safety class. It has no route, inventory schedule or dependency model.
- `_pickup_op()` runs outside routing and can consume a turn before the unit has selected its work.
- The market order helpers estimate separate budgets, while the simulator enforces one cash balance and a ten-order queue.
- Module globals hold episode state and infer reset from the step number.

Round 32 found zero idle time after day 12 on 75 tiles and about 56% movement. Round 33 found that theoretical value per action did not include travel and supply pickup. Round 36 found only a neutral `+$418 +/- $964` from adding task value to the old one-step ranker. The next change must plan sequences, not add another scalar to the same selector.

## What Agent 2.0.0 keeps

| 1.14.0 component | Decision |
|:---|:---|
| Rule tables and exact market curve | Keep and test for exact equivalence |
| Town demand and public supply forecast | Keep behind a `Forecast` interface |
| Opponent stock lower bound | Keep as one market scenario input |
| Per-product sell or hold and liquidation | Keep as the first market policy |
| Crop and animal task rules | Keep as the source of task preconditions and effects |
| Emergency masks and final return | Keep in a hard `SafetyKernel` |
| Central future-herd placement | Keep as the layout fallback |
| Daily zones and deterministic task key | Keep as the routing fallback |
| Frozen 19-feature routing model | Keep for comparison and fallback only |
| Current control loop | Replace |
| Raw task tuples | Replace with typed task nodes |
| Independent cash reservations | Replace with one budget ledger |
| Per-turn next-task selection | Replace with persistent route queues |
| Implicit module state | Replace with explicit episode and day plans |

This is a strangler change, not a blank rewrite. Agent 2.0.0 starts beside `BaselinePolicy`. Each new component replaces one boundary. The baseline stays executable until the new component passes its gate.

Development uses a small multi-file `agent_2` package. The release entrypoint owns one policy instance. Helper modules cannot own mutable episode state. Kaggle accepts a tar archive with `main.py` and helper files, so the architecture does not need to return to one monolithic source file.

Each release is one immutable directory and tar archive. The loader must give every artifact an isolated import root and module cache. Tests run the exact packed archive after extraction in a clean directory. A runtime fallback is selected at episode start. A mid-episode fallback is allowed only if the 1.14.0 policy has processed every observation in shadow mode with separate state.

## Target flow

```text
observation
  -> normalized world state and episode state
  -> market forecast scenarios
  -> investment candidates
  -> persistent layout candidates
  -> projected task graphs and route-cost estimates
  -> revised investment and layout choice
  -> current-day task graph
  -> global unit routes
  -> persistent plan executor
  -> event detector and local plan repair
  -> Kaggle action adapter
```

Market orders run beside unit routes. An ordinary price change updates market orders. A price change that moves an optional task across its keep-or-drop threshold triggers revaluation of affected route suffixes.

The dependency direction is fixed before files are created:

```text
domain <- state and forecast <- economy, layout and tasks
domain and tasks <- safety <- scheduler
domain, tasks and safety <- executor
all decisions -> policy -> adapter
```

`scheduler` does not import `executor`. Domain types import only the standard library. Stage subplans must preserve this direction.

## Problem formulation

The daily routing problem is closest to a team orienteering problem with time windows:

- units are vehicles;
- a tile action is a visit with one turn of service time;
- Manhattan distance is travel time;
- `WATER!`, `FEED!`, production and the last sale create deadlines;
- task loss or terminal revenue is the visit prize;
- wheat, fertilizer and animals create pickup and delivery dependencies;
- each unit has a release turn and at most 24 turns are available;
- optional work can be dropped when it costs more than it returns.

This is not a multi-agent path-finding problem. Units can share a tile and have no collision constraints. Manhattan paths are exact, so the hard part is assignment, order, deadlines and inventory.

A general HTN planner is also unnecessary. The domain has a small fixed set of task chains. A directed acyclic task graph is enough and is easier to validate.

An exact solver is not the first implementation. Routing with optional visits and time windows is NP-hard, and the Kaggle runtime must be predictable. The first solver will use deterministic insertion and local-search operators in pure Python. OR-Tools supplies the useful formulation, not a submission dependency.

## Stage 37.0: create an equivalent shell

Create these boundaries:

- `model`: normalized observation and rule tables;
- `state`: episode context, beliefs and persistent plans;
- `economy`: portfolio, budget and market intents;
- `layout`: occupancy commitments and spatial cost;
- `tasks`: task graph creation;
- `safety`: legal actions, deadlines and reachability;
- `scheduler`: task assignment and route order;
- `executor`: route validation and progress;
- `policy`: heuristic and learned scorers;
- `adapter`: Kaggle action dictionary.

Implement this as five sub-stages: isolated package and entrypoint, observation normalization, explicit policy state, baseline adapters, then submission archive verification. First route every call through the 1.14.0 policy.

The gate is identical returned actions for identical observation streams in both seats, identical observable transitions, identical final scores, normalized-world equivalence, repeated-episode reset isolation and duplicate-observation handling over unit tests, saved replays and at least 100 paired local episodes. Internal state does not need byte equivalence after normalization. This stage can change structure, not behavior.

The local loader must prove that two artifact versions and two seats cannot share `agent_2` modules or mutable state through `sys.modules`. The packed tar must pass import and full-episode tests after extraction in a clean directory.

## Stage 37.1: build the task graph in shadow mode

Each task node contains:

- stable identity and tile;
- primitive operation and service time;
- earliest turn and deadline;
- hard or optional class;
- a value-model key and state needed for contextual marginal valuation;
- inventory consumed and produced;
- preconditions and predicted effects;
- predecessor and successor nodes;
- validity check against the next observation.

The graph has separate current executable nodes and predicted successor nodes. Initial dependency patterns are:

- shed pickup -> feed -> care;
- shed pickup -> fertilize;
- shed pickup animal and build -> place, with pickup and build allowed in either order;
- plant -> same-day water;
- dig -> plant or build;
- fertilize -> water when the same-day bonus pays;
- water -> harvest when the last watering changes yield;
- market purchase clears -> later pickup, plant or new-land work;
- final harvest -> return -> drop, with a linked market sale no later than hour 22.

Tasks on the same tile can form one service bundle. For example, one animal visit can execute feed, care, harvest and fertilizer collection in a valid order. The planner still counts every primitive action as one turn. A bundle preserves effect order. It cannot treat `FERTILIZE -> WATER` as equivalent to `WATER -> FERTILIZE`.

The graph first runs in shadow mode. Its current executable view must reproduce the work and safety decisions of the old generators without controlling a unit. Its successor view predicts deterministic work that activates later in the day. Tests cover preconditions, effects, inventory conservation, atomic seed planting, latest start, purchase latency, sequential unit effects, per-turn decay, end-of-day refresh and final sale timing.

## Stage 37.2: persist a full daily route

At the first observation of a day, plan ordered queues for the farmer and expected hands. Each unit has a release turn and end turn. A hire clears after unit actions, so that hand can work only from the next observation. A failed hire removes that future route and triggers one global rebuild.

Store goals, not every movement step. The executor emits the next exact Manhattan move and keeps the same goal until completion or invalidation. Equal-length paths use one deterministic rule. Work underfoot remains protected.

The route simulator tracks:

- unit position and remaining turns;
- carried wheat, fertilizer, animals and harvested goods;
- shed stock reserved by other routes;
- task effects and dependencies;
- deadlines and latest start times;
- final-day shed return and market clearance.

The route simulator reproduces the complete turn order: farmer action, hands in index order, market clearing, town demand, plant decay and end-of-day refresh. It tracks pending purchases separately because wheat, fertilizer, animals, seeds, hires and land bought this turn are unavailable to unit actions from that turn. It also reserves shed space for ordinary end-of-day auto-drops.

Per-turn task and resource locks prevent conflicting same-tile actions, duplicate pickup and seed oversubscription. Planting is accepted only when the same-day water chain fits. Crop-wide atomic planting never emits more requests than available seeds.

The control arm freezes routes built with the current 1.14.0 priority, zone and safety rules. This isolates the value of persistence from the value of a new route algorithm. Stage 37.2 includes a simple global rebuild for invalid routes and a hard legal-action fallback. Stage 37.4 later tests local repair as an optimization.

## Stage 37.3: test route construction methods separately

All arms start from the same typed task graph:

| Arm | Mechanism |
|:---|:---|
| A | Frozen 1.14.0 priority and zone queues |
| B | Cheapest feasible insertion |
| C | Regret-2 feasible insertion |
| D | C plus within-route 2-opt |
| E | C plus cross-route relocate and swap |
| F | C plus removal and repair of the worst route segment |

C is tested against A and 1.14.0. D, E and F are separate operator experiments built on C; each is tested against C and 1.14.0.

Hard tasks are `WATER!`, `FEED!`, reachable final return and sale realization. `CARE` and ordinary production work are optional even when valuable. Hard tasks are inserted first by slack and contextual loss. Optional tasks are inserted by positive contextual marginal terminal gain after travel and service cost. Every insertion simulates time, inventory and dependencies. A task that makes a hard deadline unreachable is rejected.

The main objective is final win or tie against 1.14.0. Route diagnostics explain the result but do not select a release:

- movement share;
- productive actions;
- task switches before completion;
- repeated tile visits;
- missed hard deadlines;
- feed, care and water neglect;
- carried goods lost or sold too late;
- planner time per turn and per day.

## Stage 37.4: repair plans only on material events

The executor predicts the next observable state field by field. Only a difference from the predicted transition creates an event. Expected task successors activate inside the graph and are not events.

| Event | Repair scope |
|:---|:---|
| Target already complete or invalid | Remove or replace that node in one route |
| Pickup or inventory reservation failed | Repair routes that require that item |
| New urgent task | Insert it into the route with the smallest feasible delay |
| Expected hire or land purchase cleared | Activate its planned capacity |
| Expected hire or land purchase failed | Rebuild all routes once |
| Price crosses an optional-work threshold | Revalue affected route suffixes |
| Other market forecast change | Rebuild market orders only |
| Day boundary | Build the next full day plan |
| No difference | Continue the stored route |

Random weeds spawn during end-of-day refresh and belong in the next daily plan. A decaying plant can also become a weed during per-turn decay. This transition is predicted from `max_lifespan_step`; an unpredicted one creates a local event.

Plan repair has a stability penalty for changing unaffected route suffixes. Every repair validates global stock reservations and every later hard deadline. One failed repair triggers a global rebuild; a second failure uses the legal-action fallback for the turn. The experiment compares local repair with full replanning after the same injected events. It measures final score, repaired nodes, abandoned walking and planner time.

## Stage 37.5: make layout pay for its service flow

Occupied animals cannot move, so layout decisions apply only to empty tiles and future replacements. The 1.14.0 central herd remains the fallback.

These experiments use the unchanged 1.14.0 investment output. They change only where its future assets go. Portfolio enumeration remains in Stage 37.6.

For each candidate item and tile, estimate:

- expected visits over its remaining life;
- shed pickup and drop flow;
- synchronized visits with nearby tasks;
- marginal insertion cost in projected daily routes;
- risk that required work does not fit in available unit-turns;
- terminal revenue after market impact.

Test these arms separately:

| Arm | Layout score |
|:---|:---|
| A | Service-frequency weighted shed distance |
| B | Cluster crops with the same daily service pattern |
| C | Marginal route insertion cost |
| D | Local tile swaps starting from the 1.14.0 layout |

High-flow animals should usually stay near shed access. Low-frequency one-time crops can use outer tiles. The planner must prove this from route cost instead of using a fixed centre rule.

## Stage 37.6: make investments route-feasible

The first economy implementation keeps the proven 1.14.0 market forecast and selling policy. It replaces only the decision about what new capacity to buy.

At each day boundary, enumerate a small set of portfolio candidates around the 1.14.0 plan:

- buy or defer the next land quadrant;
- add no animal or one small herd batch;
- choose crop counts, not a crop independently for every tile;
- choose hands, seeds, wheat and fertilizer together;
- keep or sell product stock needed to fund the candidate.

One `BudgetLedger` tracks separate balances for shed stock, seeds, carried stock, pending market stock and route reservations. It reserves cash, shed capacity and all ten market order slots before orders are emitted. Each portfolio receives a projected task graph and route-cost estimate. Reject candidates that cannot meet hard survival work or fit projected end-of-day drops. Score the remaining candidates by projected terminal money difference, not gross production or shortest route.

Test in order:

| Arm | Change from 1.14.0 |
|:---|:---|
| A | One cash, inventory, capacity and order-slot ledger only |
| B | Reject portfolios above the unit-turn capacity |
| C | Charge marginal route insertion cost |
| D | Receding-horizon search over two to four days |
| E | Multiple future-shop and opponent-supply scenarios |

Arm A first has a shadow mode that must emit the exact 1.14.0 queue. Any accounting correction is a policy change and runs behind its own flag. The planner executes only the first day's investment decisions, observes the result, and solves the next horizon at the next day boundary. This is economic model-predictive control at a daily macro-action level.

Multi-day arms use the projected-state and future-task API created in Stage 37.1. They do not extrapolate the current executable task list.

## Stage 37.7: couple economy, layout and routes

Use a bounded coordination loop:

1. Economy creates the top portfolio candidates.
2. Layout assigns their new assets to legal tiles.
3. The route planner returns feasible work, dropped work and unit-turn cost.
4. Economy rescales terminal value with those results.
5. Repeat once, then select one plan.

The loop has a fixed candidate count, two passes and a fixed compute budget. It cannot search raw movement actions across the 720-turn season.

Only independently positive components enter this stack. The final ablation removes one component at a time and compares both with 1.14.0 and with the complete stack.

## Stage 37.8: add learning at the correct level

Do not train an end-to-end movement policy first. The dynamics are mostly known, hard failures are expensive, and the reward arrives after 720 turns.

After the deterministic scheduler wins, learning can choose among safe macro decisions:

- portfolio candidate;
- layout swap;
- insertion position;
- relocate, swap or repair operator;
- local repair versus global rebuild.

The safety kernel masks invalid choices. Training uses terminal money difference and a varied opponent pool. Checkpoints, features, training history and seed splits are saved as JSON, as in the 1.13.0 routing experiment. Inference stays deterministic and dependency-free.

The existing 19-feature model is not an initialization for this policy. Its action is one next task under sequential unit assignment. Agent 2.0.0 learns over whole route or plan alternatives, which is a different action space.

## Replay use

Top-player replays are evidence for hypotheses, not labels to copy. Extract:

- route length and repeated visits;
- completed task bundles per visit;
- target-change rate;
- service load by tile and asset type;
- animal distance from the four shed-access points by day;
- investment, land and hire timing.

Compare these distributions with 1.14.0 and each Agent 2.0 arm. Do not replay a fixed trajectory. Shop draws, weeds, opponent production and market orders still require state-based control.

## Evaluation and release gate

- Fixed comparator: frozen 1.14.0 from `main`.
- Environment gate: pinned package version and configuration equal a recent live replay.
- Every seed runs in both seats.
- Debug seeds never select a policy.
- Screens use fresh paired blocks.
- Confirmation uses fresh paired blocks registered before execution.
- Release uses at least 400 fresh paired seeds after all selection.
- The final gate uses a new untouched block, the local lineage pool, replay-derived opponent specialists and one Kaggle validation submission.
- Primary metric: win and tie points, because Kaggle scores the match result.
- Secondary metric: paired terminal money difference with uncertainty.
- A confirmed arm needs the lower 95% confidence bound for clustered match points above 50%, a positive mean paired-money delta and no failure.
- Multi-arm screens use registered seed blocks and an untouched confirmation, so the selected arm does not reuse its selection data.
- Hard gates: no crashes, predicted invalid action, missed final sale, inventory loss, safety regression or configuration drift.
- Runtime gates: new plan or repair budget at most 100 ms, p99 full agent call below 250 ms, worst call below 750 ms and zero one-second action timeouts.
- Artifact gate: build the tar, extract it in a clean directory, import its `main.py`, run the full paired gate and pass Kaggle validation.
- Every result, including neutral and negative arms, is appended here before combination.

Instrumentation compares predicted and observed position, inventory, tile effect, market result and deadline state. It detects silent no-ops. Differential tests apply predicted primitive transitions to the real simulator. Property tests cover conservation, shed capacity, task uniqueness, precedence, reachability, atomic planting and repair feasibility.

Required end-to-end cases include late hires, failed orders, new land, purchase latency, same-tile sequential actions, day-end overflow, mid-day decay to weed, animal escape, fresh planting, day-29 harvest and hour-22 drop plus sale.

Before each stage starts, its subplan records the accepted predecessor commit, exact files and interfaces, dependency direction, experiment flag, episode-start fallback, direct and marginal comparators, seed blocks, runtime budget, pass and reject gates, rollback, frozen artifact format and resolved stage questions.

`2.0.0` is the architecture candidate name, not yet a release. It becomes a release only when the complete candidate beats 1.14.0 on the confirmation, final and regression gates. Until then `main.py` remains 1.14.0.

## Research basis

- [Kaggle submission guide](https://www.kaggle.com/competitions/kaggriculture/overview/getting-started-test-locally-submit): a multi-file agent can be submitted as a tar archive.
- [Current environment configuration](https://github.com/Kaggle/kaggle-environments/blob/master/kaggle_environments/envs/kaggriculture/kaggriculture.json): action timeout and simulator defaults, checked again against a live replay before testing.
- [Vehicle routing with time windows](https://developers.google.com/optimization/routing/vrptw), [pickup and delivery](https://developers.google.com/optimization/routing/pickup_delivery) and [optional visits](https://developers.google.com/optimization/routing/penalties): the routing constraints that match daily farm work.
- [Multi-Robot Allocation of Tasks with Temporal and Ordering Constraints](https://doi.org/10.1609/aaai.v31i1.11145): assignment with deadlines and precedence.
- [A constraint programming approach for the team orienteering problem with time windows](https://doi.org/10.1016/j.cie.2017.03.017): optional profitable work with service times and time windows.
- [An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows](https://doi.org/10.1287/trsc.1050.0135): competing insertion, removal and repair operators.
- [Plan Stability: Replanning Versus Plan Repair](https://cdn.aaai.org/ICAPS/2006/ICAPS06-022.pdf): local repair and plan-stability measurement.
- [Minimizing Work-in-Process and Material Handling in the Facilities Layout Problem](http://hdl.handle.net/1903/5629): layout scored by movement flow and distance.
- [Improved Switching among Temporally Abstract Actions](https://proceedings.neurips.cc/paper_files/paper/1998/hash/9597353e41e6957b5e7aa79214fcb256-Abstract.html): learning and planning over existing high-level controllers.

## Unresolved questions

- Best initial planning horizon: one day or several days with a committed current day.
- Minimum optional-task value change that justifies route-suffix revaluation.

## Stage 37.0 execution plan: equivalent shell

Status: registered before implementation. This stage changes structure only.

Accepted predecessor: `c8429be`, which adds the reviewed Round 37 roadmap on top of the byte-identical 1.14.0 policy. The fixed behavior comparator remains `b74a3ea:agents_1.0.x/v1_14_0_central_herd.py`.

The candidate is developed in `agents_2.0.x/round37_0_shell/`. It becomes immutable only after the gate, commit, manifest and archive digest are recorded. Root `main.py` stays on 1.14.0. The archive contains root `main.py`, `agent_2/*.py`, `frozen/v1_14_0_central_herd.py` and `MANIFEST.json`.

Every arrow in the import graph means "imports":

```text
main -> adapter -> policy
policy -> model, state, baseline
model -> domain
state -> domain
baseline -> domain
```

`domain` imports no internal module. All package imports are eager. Stage 37.0 does not create `economy`, `layout`, `tasks`, `safety`, `scheduler` or `executor`; their interfaces need evidence from later stages.

Exact interfaces:

- `domain.py`: frozen `World(step, player, identity, data, overage_present, overage_value)`;
- `model.py`: `normalize_observation(obs) -> World` and `thaw(world) -> dict`, with lossless unknown-field round trip and no input mutation;
- `state.py`: `EpisodeState.observe(world) -> ObservationEvent` and `EpisodeState.record(action) -> None`; the policy owns this state;
- `baseline.py`: `BaselinePolicy(path)`, `BaselinePolicy.reset() -> None` and `BaselinePolicy.act(obs) -> dict`; each reset executes the exact frozen source in a new private module object that is never added to `sys.modules`;
- `policy.py`: `Agent2Policy(baseline_path)`, `Agent2Policy.act(obs) -> dict`; it owns `EpisodeState` and `BaselinePolicy` and delegates every new observation to 1.14.0;
- `adapter.py`: `create_agent(baseline_path) -> Callable`; every new action is fresh and the duplicate path returns a deep copy of the cache;
- candidate `main.py`: import the adapter module, create one private policy callable, then define top-level `agent(obs)` as the last callable and define no callable after it;
- `tools/artifact.py`: `load_artifact(path) -> LoadedAgent` and safe extraction shared by the runner and tests;
- `tools/runner.py`: keep callable, builtin, `champion`, specialist, current specialist, variant, relative `.py` and absolute `.py` behavior; delegate directories and `.tar.gz` files to `tools/artifact.py`;
- `tools/package_agent.py`: deterministic `build_archive(source, output, source_commit=None) -> Manifest`;
- `tools/equivalence.py`: both-seat shadow comparison before each candidate action is applied;
- external tests: normalization, duplicate calls, reset, import isolation, loader compatibility, safe extraction and exact packed-artifact execution.

Artifact loading has one exact lifecycle. Save and remove every existing `agent_2` and `agent_2.*` entry from `sys.modules`, prepend the artifact root, load `main.py` under a unique generated module name, retain the new package module objects and extraction directory in `LoadedAgent`, remove the new public package entries, restore the saved entries and restore `sys.path` in `finally`. All runtime package imports must complete during load. A failed load performs the same restoration. Two same-stem files never reuse a root module name.

Implementation order:

1. Freeze the baseline hash and add the minimal executable wrapper.
2. Add isolated directory loading and run action differential tests.
3. Add lossless immutable normalization in shadow mode and rerun differential tests.
4. Add policy-owned episode state and rerun differential tests.
5. Add duplicate-call and rollback handling and rerun differential tests.
6. Add the manifest, safe `.tar.gz` creation and loading.
7. Test the packed artifact through both the custom runner and the installed Kaggle loader.

Observation identity is the recursive typed value of private state, public state, optional fields and unknown fields. It preserves list order and integer versus float values. It excludes only `remainingOverageTime`, which is runtime budget metadata rather than simulator state; lossless normalized data still preserves it. An identical repeated observation returns a deep copy of the cached action without advancing baseline state. A changed observation at a non-increasing step resets both `EpisodeState` and the private baseline module, then processes the observation. A forward step, including a skipped step, continues the episode. This rule handles aborted matches and same-step conflicts without raising. An identical step-zero retry is idempotent; after later progress, step zero resets. Each loader call creates a fresh root module, package graph and policy instance. Mid-episode fallback and action repair are not used.

Registered equivalence seed block: `3,700,000..3,700,099`. The opponent is `agents_1.0.x/v1_13_0_rl_routing.py`, SHA-256 `48ab8827d0e1e342f5b4f670a615b8eff7be9af9434789022778b6349180dc15`. Each seed runs one complete episode with the candidate in each seat. Before applying every candidate action, `tools/equivalence.py` passes the same untouched observation to a separately loaded frozen 1.14.0 policy and requires the same action. The first mismatch saves seed, seat, step, observation, both actions and module identities. Saved replay observations and a market-parameter override form separate differential tests. Selection does not use this stage because behavior must be exactly equal.

Pass gates:

- zero returned-action, observation, reward or status mismatches across the registered block;
- identical final scores in every corresponding episode;
- zero crashes and no input observation mutation;
- repeated and sequential episodes do not share state;
- two seats, two same-stem paths, two extracted copies and two package versions do not share modules or policy objects during interleaved calls;
- all old loader forms and representative runner callers remain compatible;
- deterministic archive bytes and SHA-256 across two builds;
- safe extraction rejects absolute paths, `..`, links, devices, duplicate members, more than 100 members and more than 2 MB extracted data;
- an external test suite loads only declared archive files from a clean directory absent from `sys.path` and runs complete episodes through the custom and installed Kaggle loaders;
- installed `kaggle-environments` is exactly 1.32.7 and its configuration matches replay 96047508, including `townCenterSellInterval=24`;
- cold import, first call, warm call, day-boundary call and full-episode timing are recorded on the same machine for candidate and baseline;
- warm-call p99 overhead is at most 2 ms, summed agent CPU time is at most 1.25 times baseline, worst call stays below 750 ms and there are zero one-second timeouts;
- the existing 140 tests and all new candidate tests pass;
- `README.md` and `CLAUDE.md` describe both the current one-file 1.x agent and the Agent 2 archive workflow.

Any mismatch rejects the shell. Rollback is branch deletion because root `main.py` and frozen 1.14.0 remain unchanged. Existing tests and historical tools keep importing root 1.14.0; candidate-specific tests load the nested or packed entrypoint directly.

The frozen artifact is a deterministic gzip-compressed POSIX tar with sorted paths, fixed mode `0644`, UID and GID zero, empty owner names, tar timestamps zero and gzip timestamp zero. It excludes caches, bytecode, links and unrelated files. `MANIFEST.json` schema 1 records stage, candidate version, source commit, baseline commit and hash, Python version, exact environment version, simulator configuration and for each non-manifest member its path, size, mode and SHA-256. It contains no absolute path. Manifest verification occurs before import.

The artifact becomes accepted only after a signed conventional commit and a Kaggle validation submission. The validation is an external release gate and does not permit merging this candidate into root `main.py`.

Stage-specific unresolved questions: none after these contracts are implemented.

## Stage 37.0 result: equivalent shell accepted locally

Source commit: `215fa5a64d87ef4dc29b0d54924cab8bb6d2239c`.

Frozen archive: `agents_2.0.x/round37_0_shell.tar.gz`, SHA-256 `d9563beb7f12c9116f200f350aad142abd07a7ff3b80ecde7d0af9d22dcb2ed2`. Two independent builds produced identical bytes. Its manifest records baseline commit `b74a3ea`, baseline SHA-256 `86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`, Python 3.12.12, `kaggle-environments==1.32.7` and `townCenterSellInterval=24`.

The registered run used the exact archive:

```bash
uv run --offline python tools/equivalence.py agents_2.0.x/round37_0_shell.tar.gz --seed-start 3700000 --seeds 100 --workers 8 --output research/round37_0_equivalence.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 200 |
| Compared calls | 143,800 |
| Action mismatches | 0 |
| Failures | 0 |
| Candidate mean money | $83,822 |
| Frozen 1.13.0 opponent mean money | $81,616 |
| Candidate mean call | 0.866 ms |
| Baseline mean call | 0.747 ms |
| p99 overhead | 0.179 ms |
| Candidate worst call | 33.923 ms |
| Summed agent CPU ratio | 1.159x |
| Candidate cold archive import mean | 14.611 ms |

All 168 tests pass. They include both saved replay seats, market-parameter overrides, duplicate calls, non-increasing-step reset, sequential policies, two package versions, same-stem paths, failed import cleanup, all loader forms, manifest verification, archive traversal and link rejection, deterministic builds from different paths, and a complete episode through the installed Kaggle loader after extraction.

An initial run was invalid because `LoadedAgent` accepted only the observation while the local Kaggle runner passed observation and configuration to callable objects. It made the opponent return default actions. The run was discarded, the callable contract was fixed in `215fa5a`, and a regression test now requires two loaded file agents to finish with active policies. The full registered block above was rerun after that fix.

Decision: accept Stage 37.0 as the behavior-equivalent local foundation. It changes no game decision and earns no score claim over 1.14.0. Root `main.py` remains byte-identical to frozen 1.14.0. Stage 37.1 can branch from the final result commit. Kaggle validation and any root release remain external gates; neither was performed in this stage.

## Stage 37.0 direct mirror smoke test

The packed shell played frozen 1.14.0 directly on ten new paired seeds:

```bash
uv run --offline python tools/bench.py agents_2.0.x/round37_0_shell.tar.gz champion --seed-start 3710000 --seeds 10 --workers 8
```

Across 20 games it recorded three wins, three losses and fourteen ties: exactly 50% points. The paired money difference was `$0 +/- $0`, candidate mean money was `$71,380`, and both agents completed every game. This directly confirms that seat order and the wrapper do not change the 1.14.0 policy result.

## Stage 37.1 experiment: shadow task graph

Status: accepted locally. The plan was registered before implementation in `/tmp/agent2-stage37-1-plan.md` and reviewed by `plan-critic`. The review is archived as `2026-08-21-204942-agent2-shadow-task-graph.md`.

Hypothesis: stable task identity can be added without changing any 1.14.0 action. This is infrastructure for isolated route experiments, not a score claim.

Candidate: `agents_2.0.x/round37_1_task_graph/`. Frozen comparator: `agents_1.0.x/v1_14_0_central_herd.py`. Root `main.py` and the comparator remain byte-identical with SHA-256 `86951703eac27253938500eac664650c1e927d1b86b26ed84be008f24739d699`.

The private frozen module exposes its exact sorted task list through a wrapper around `_protected_underfoot_tasks`. The wrapper first delegates to frozen behavior and then copies the task tuples. `BaselinePolicy.decide` converts them after the action returns. Disabled capture produces an empty graph and never reuses prior tasks.

`TaskId(day, x, y, operation, item, ordinal)` stays stable while the same task exists. `TaskNode` preserves priority, position and frozen source order. `TaskGraph` uses immutable tuple storage. `EpisodeState` records the action and matching graph together. Duplicate observations preserve both; episode reset replaces the private baseline module and graph.

This is smaller than the original Stage 37.1 roadmap. Deadlines, resources, effects and dependency edges remain separate experiments. Internal experiment stages do not produce Kaggle archives. This avoids incorrect Stage 37.0 manifest metadata. The final combined candidate will repeat the deterministic archive and real Kaggle loader gates.

Exact differential command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_1_task_graph --seed-start 3730000 --seeds 100 --workers 8 --output research/round37_1_equivalence.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 200 |
| Compared calls | 143,800 |
| Action mismatches | 0 |
| Failures | 0 |
| Candidate mean money | $81,048 |
| Frozen 1.13.0 opponent mean money | $79,047 |
| Candidate mean call | 0.909 ms |
| Baseline mean call | 0.757 ms |
| p99 overhead | 0.251 ms |
| Candidate worst call | 38.317 ms |
| Summed agent CPU ratio | 1.200x |
| Candidate cold directory import mean | 10.538 ms |

All 174 tests pass. New tests cover stable IDs, duplicate ordinals, immutable graph storage, exact action preservation, observation immutability, duplicate calls, episode reset and disabled capture.

Decision: accept Stage 37.1. It meets zero-difference and runtime gates. Start 37.2A from this commit in a new worktree. Do not merge it into root `main.py`.

## Stage 37.2A experiment: rebuild route queue every turn

Status: rejected on runtime. The plan was reviewed before implementation and is archived as `2026-08-21-210705-agent2-rebuild-route-queue.md`.

Hypothesis: a complete queue can be constructed from the current frozen task list on every observation while the exact 1.14.0 selector remains the queue head. This is the no-persistence control for Stage 37.2B.

Candidate: `agents_2.0.x/round37_2a_rebuild_queue/`. Accepted predecessor: signed Stage 37.1 commit `933bff0`. Frozen comparator: `agents_1.0.x/v1_14_0_central_herd.py`.

The route wrapper calls the original selector exactly once, records immutable inputs and returns its exact result. After the frozen action returns, the scheduler builds provisional suffixes only for units that reached the selector. Pickup, cashout, pass and disabled-selector units do not get a route. Current resources are not depleted through a suffix, so these queues are diagnostic and not claimed to be executable.

Exact differential command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_2a_rebuild_queue --seed-start 3731000 --seeds 100 --workers 8 --output research/round37_2a_equivalence.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 200 |
| Compared calls | 143,800 |
| Action mismatches | 0 |
| Failures | 0 |
| Candidate mean money | $78,610 |
| Frozen 1.13.0 opponent mean money | $75,404 |
| Candidate mean call | 1.707 ms |
| Baseline mean call | 0.770 ms |
| p99 overhead | 4.916 ms |
| Candidate worst call | 37.525 ms |
| Summed agent CPU ratio | 2.218x |

All 182 tests pass. They cover immutable queue accounting, exact action preservation, duplicate calls, reset, disabled hooks, training-selector call count, exception abort, route-tail distance and stable ties. A seed-42 diagnostic rebuilt 719 plans, with a maximum measured suffix build of 5.603 ms.

Decision: reject rebuilding complete queues every turn. It violates the 1.25x CPU and 2 ms p99-overhead gates despite exact actions and no timeout risk. Keep this branch as the direct control. Stage 37.2B may reuse the builder only if persistence reduces rebuild frequency and total CPU below the gate.

## Stage 37.D0 tooling: timing intentional policy changes

Status: accepted. This stage changes no agent. The approved reduced plan is archived as `2026-08-21-213056-agent2-timing-only-runner.md`. A broader safety-runner plan was rejected because existing loss probes observe some terminal values before the final action.

`tools/equivalence.py --timing-only` calls candidate and frozen baseline once on independent copies of each candidate-trajectory observation. It returns only the candidate action. It reports `actions_compared=false`, `mismatches=null` and `first_mismatch=null`, while keeping all wall-time and failure fields. Exact comparison remains the default and keeps its mismatch exit gate.

Timing smoke:

```bash
uv run python tools/equivalence.py agents_1.0.x/v1_13_0_rl_routing.py --baseline agents_1.0.x/v1_14_0_central_herd.py --opponent pass --seed-start 3731900 --seeds 2 --workers 2 --timing-only --output research/round37_d0_timing_smoke.json
```

The intentionally different policies completed four episodes with zero failures. Timing-only reported no action-comparison claim. Candidate and baseline received 2,876 timed calls each. A separate exact smoke on Stage 37.2A reported `actions_compared=true`, zero mismatches and zero failures.

All 186 tests pass. New tests protect exact-mode mismatch behavior, timing-only nullable mismatch fields, failure exit decisions and real paired call counts. Timing fields remain wall-clock measurements despite the historical `agent_cpu_ratio` field name. The shadow baseline timing follows the candidate trajectory.

## Stage 37.2B experiment: strict persistent route queue

Status: rejected on runtime before score selection. The revised plan was reviewed before implementation and is archived as `2026-08-21-214050-agent2-priority-safe-persistence.md`.

Hypothesis: keep a route queue between observations, but use its head only when the frozen 1.14.0 choice has the same nonzero priority and safety class. Priority zero, training, priority changes and safety changes always use the frozen choice. A day change, unit-count change, missing route or unavailable goal invalidates the complete plan.

Candidate: `agents_2.0.x/round37_2b_persistent_queue/`. Accepted infrastructure predecessor: signed Stage 37.D0 commit `c5fdf1e`. Frozen comparator: `agents_1.0.x/v1_14_0_central_herd.py`.

Timing command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_2b_persistent_queue --baseline agents_1.0.x/v1_14_0_central_herd.py --seed-start 3739000 --seeds 20 --workers 8 --timing-only --output research/round37_2b_timing.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 40 |
| Failures | 0 |
| Candidate mean call | 1.500 ms |
| Baseline mean call | 0.699 ms |
| p99 overhead | 4.843 ms |
| Candidate worst call | 36.137 ms |
| Summed wall-time ratio | 2.145x |

All 197 tests pass. A seed-42 live diagnostic recorded 165 persisted selections on 135 turns, but rebuilt the plan 478 times. Its invalidations were 235 unavailable goals, 106 missing routes, 102 unit-count changes, 29 day changes and 5 empty route sets. The maximum queue build took 5.546 ms.

Decision: reject strict global invalidation. It exceeds the 1.25x ratio and 2 ms p99-overhead gates. Do not run score selection because runtime already rejects the arm. Test a separate local-fallback arm: an unavailable goal, a new unit or a unit without a route must use the frozen choice without deleting valid routes of other units.

## Stage 37.2B1 experiment: local frozen fallback

Status: rejected on runtime before score selection.

Hypothesis: preserve valid routes when one route cannot run. An unavailable goal or an unplanned unit uses the exact frozen 1.14.0 choice for that selector call. Added units do not invalidate the plan. Removed units, day changes and an empty route set still rebuild it.

Candidate: `agents_2.0.x/round37_2b1_local_fallback/`. Direct control: Stage 37.2B commit `e329f18`. Frozen comparator: `agents_1.0.x/v1_14_0_central_herd.py`.

Timing command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_2b1_local_fallback --baseline agents_1.0.x/v1_14_0_central_herd.py --seed-start 3739200 --seeds 20 --workers 8 --timing-only --output research/round37_2b1_timing.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 40 |
| Failures | 0 |
| Candidate mean call | 1.174 ms |
| Baseline mean call | 0.734 ms |
| p99 overhead | 2.646 ms |
| Candidate worst call | 31.892 ms |
| Summed wall-time ratio | 1.598x |

All 208 tests pass. A seed-42 diagnostic reduced complete rebuilds from 478 to 80. It recorded 63 persisted selections, 297 unavailable-goal fallbacks and 3,713 unrouted-unit fallbacks. Fifty empty-route invalidations show that full queue construction still has short lifetime.

Decision: reject the local fallback arm. It improves runtime over strict invalidation but still exceeds both runtime gates and leaves new hands without routes. Do not run score selection. Test local route enrollment without complete queue rebuilding as a separate arm.

## Stage 37.2B2 experiment: sticky single goal

Status: rejected on total runtime before score selection.

Hypothesis: a worker needs only one stable current goal to stop cell-by-cell route changes. Enroll the exact frozen 1.14.0 selection when a worker first reaches the selector. Keep it while it remains available and has the same nonzero priority and safety class as the current frozen choice. Enroll a new frozen goal only after the old goal disappears. Never build a complete suffix queue.

Candidate: `agents_2.0.x/round37_2b2_sticky_goal/`. Direct control: Stage 37.2B1 commit `8f14caf`. Frozen comparator: `agents_1.0.x/v1_14_0_central_herd.py`.

Timing command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_2b2_sticky_goal --baseline agents_1.0.x/v1_14_0_central_herd.py --seed-start 3739400 --seeds 20 --workers 8 --timing-only --output research/round37_2b2_timing.json
```

| Gate | Result |
|:---|---:|
| Complete episodes | 40 |
| Failures | 0 |
| Candidate mean call | 0.948 ms |
| Baseline mean call | 0.693 ms |
| p99 overhead | 0.544 ms |
| Candidate worst call | 37.786 ms |
| Summed wall-time ratio | 1.368x |

All 219 tests pass. A seed-42 diagnostic recorded zero complete queue rebuilds, 1,965 local goal enrollments and 33 persisted selections on 29 turns. Priority and safety guards paused persistence 710 times.

Decision: reject the unindexed sticky-goal implementation. Its p99 overhead passes, but total runtime exceeds 1.25x. Repeated task lookup is linear in both route count and graph size. Test an action-equivalent indexed implementation as a separate performance arm before score selection.

## Stage 37.2B3 experiment: indexed sticky goal

Status: rejected on score after passing runtime.

Hypothesis: preserve the exact Stage 37.2B2 behavior while removing repeated linear task lookup and unused diagnostic copies. This isolates the score effect of a stable current goal from implementation cost.

Candidate: `agents_2.0.x/round37_2b3_indexed_sticky/`. Behavior control: Stage 37.2B2 commit `cace998`. Frozen score comparator: `agents_1.0.x/v1_14_0_central_herd.py`.

The final implementation indexes tasks by stable identifier and frozen source order. It stores only selector-call count, unit count and selected goals. It does not copy candidate lists, protected tasks, inventories or unused unassigned-task diagnostics.

Exact behavior checks against Stage 37.2B2 covered 240 complete episodes and 172,560 calls across seed blocks `3,739,700..3,739,799` and `3,739,900..3,739,919`. They recorded zero action mismatches and zero failures.

Final timing command:

```bash
uv run python tools/equivalence.py agents_2.0.x/round37_2b3_indexed_sticky --baseline agents_1.0.x/v1_14_0_central_herd.py --seed-start 3739920 --seeds 20 --workers 8 --timing-only --output research/round37_2b3_timing.json
```

| Runtime gate | Result |
|:---|---:|
| Complete episodes | 40 |
| Failures | 0 |
| Candidate mean call | 0.933 ms |
| Baseline mean call | 0.755 ms |
| p99 overhead | 0.316 ms |
| Candidate worst call | 23.949 ms |
| Summed wall-time ratio | 1.235x |

The first indexed timing pass was 1.283x. Removing unused selector and inventory copies reduced the final ratio below 1.25x. Both timing files remain in `research/`.

Score screen:

```bash
uv run python tools/bench.py agents_2.0.x/round37_2b3_indexed_sticky agents_1.0.x/v1_14_0_central_herd.py --seed-start 3740000 --seeds 40 --workers 8
```

| Score gate | Result |
|:---|---:|
| Games | 80 |
| Wins / ties | 27 / 0 |
| Points | 33.75% |
| Seed-clustered 95% point interval | 21%-47% |
| Mean paired money delta | -$742 +/- $1,459 |
| Candidate mean money | $72,244 |
| Failures | 0 |

All 230 tests pass.

Decision: reject sticky goals. The implementation meets runtime limits, but it loses the registered score screen. The frozen selector's cell-by-cell changes are often useful reactions, not only route thrash. Do not confirm or combine this arm. Resource chains and operation bundles must be tested separately from frozen 1.14.0 rather than stacked on this negative arm.

## Round 37 full-field scaling experiments

Status: complete, with no score-accepted 75-tile policy.

The fixed comparator for 75 tiles was `variant:KAGG_LAND=2;KAGG_MAX_HANDS=14;KAGG_HANDS_PER_TILE=0.2`. The economic comparator was `agents_1.0.x/v1_14_0_central_herd.py` on 50 tiles. Every screen used paired, seat-swapped seeds. Candidates started from accepted Stage 37.1, not rejected Stage 37.2 routing arms.

Fresh baseline screens confirmed the scale break.

| Field request | Seeds | Points | Paired money delta vs 50 | Candidate mean |
|:---|---:|---:|---:|---:|
| 75 tiles | 40 | 0% | -$15,739 +/- $1,497 | $67,435 |
| 100 tiles | 40 | 0% | -$31,239 +/- $2,095 | $57,719 |

`tools/scaling.py` adds paired mechanism measurements for productive occupancy, movement, work, idle time, end-of-day neglect and carried wheat. Its probes wrap plain functions so Kaggle calls them correctly. Unit tests cover the rates and pairing.

### Global assignment

Candidate: `agents_2.0.x/round37_3_global_assignment/`.

A min-cost one-turn assignment preserved market behavior, pickups, cashout and underfoot protection. It resolved a synthetic greedy trap and assigned feed only to a wheat carrier. The 40-seed 75-tile screen scored 12% points and -$5,483 +/- $1,430. Mean money was $67,077 with no failures.

The three-seed mechanism probe reported 55.3% movement, 29.2% work, 12.8% idle, 21.4% missed water, 23.2% missed feed and 31.7% missed care. It did not reach the movement or neglect gates.

Decision: reject. One-turn matching moved work between units but did not create useful routes.

### Daily tours

Candidate: `agents_2.0.x/round37_4_daily_tour/`.

Workers followed fixed boustrophedon tours and replanned only through the frozen emergency path. The 40-seed screen scored 0% points and -$66,476 +/- $3,902. Mean money was $26,241 with no failures.

Decision: reject. A fixed geographic tour ignored changing resource and task chains.

### Staggered watering

Candidate: `agents_2.0.x/round37_5_water_cohorts/`.

The policy never filtered `WATER!`. It preserved watering before a yield and divided only safe watering into stable spatial cohorts.

| Period | Seeds | Points | Paired money delta | Candidate mean |
|:---|---:|---:|---:|---:|
| 2 | 40 | 48% | -$924 +/- $2,085 | $74,210 |
| 3 | 40 | 35% | -$2,149 +/- $2,135 | $71,296 |
| 4 | 40 | 28% | -$4,381 +/- $1,734 | $65,836 |

The period-2 mechanism probe reported 82.9% productive occupancy, 59.6% movement, 36.4% missed water, 27.1% missed feed and 37.2% missed care.

Decision: reject all periods. Period 2 was close in money but failed the registered mechanism and score gates.

### Scale-specific routing RL

Candidate: `agents_2.0.x/round37_6_scale_rl/`.

The feature vector grew from 19 to 26 values. Added values cover task worth, deadline priority, hour interaction, board-distance interaction, urgent backlog interaction, workload pressure and carried-resource compatibility. The selector admitted tasks within two priority levels of the best candidate, so training could compare urgent plant and herd work. `tools/train_routing.py` now loads Agent 2 artifacts, accepts initial weights and supports a land curriculum.

The 75-only run trained eight batches of ten paired seeds. Checkpoints 4, 7 and 8 were screened separately. Checkpoint 7 was best, but its fresh 40-seed confirmation scored 48% points and +$1,070 +/- $2,516. The mixed 50/75 curriculum trained six batches. Its best held-out 75-tile checkpoint scored 30% points and -$8,284 +/- $4,136.

Decision: reject both training programs. Neither produced a positive lower confidence bound.

### Seasonal capacity plan

Candidate: `agents_2.0.x/round37_7_capacity_plan/`.

The planner reduces the herd as requested land grows, so productive crop tiles replace high-work animal tiles. The screen tested 12, 11, 10, 8 and 6 animals. Ten animals, `COW:6,SHEEP:4`, was best. Its initial 20-seed screen scored 78% points and +$3,901 +/- $3,527. A fresh 40-seed screen fell to 52% points and +$1,040 +/- $2,337. A 200-seed confirmation scored 57% points and +$166 +/- $1,003, with mean money $67,621 and no failures.

The three-seed mechanism probe for ten animals reported 85.5% productive occupancy, 54.1% movement, 32.1% work, 11.2% idle, 8.4% missed water, 24.8% missed feed and 29.7% missed care.

Decision: reject the herd reduction as a 75-tile score change. It improved win frequency but not expected money or the mechanism gates.

### Workload zones and surge hires

Candidates: `agents_2.0.x/round37_8_workload_zones/` and `agents_2.0.x/round37_9_surge_hires/`.

Workload zones weighted an animal tile as three daily operations instead of one active tile. Its 40-seed result was 52% points and -$565 +/- $2,571. Surge hiring added two hands only on a day after at least five neglected plants or animals. Its 40-seed result was 52% points and +$146 +/- $1,606.

Decision: reject both arms. Neither result was significant.

### Adaptive land gate

The capacity candidate estimates mandatory daily work before it accepts another quadrant. It accepts 50 and 75 tiles but rejects the fourth quadrant when the forecast exceeds 7.7 mandatory operations per available unit. Every accepted tile remains available to the normal productive planner.

Forcing 100 tiles with eight animals and 16 hands lost -$27,522 +/- $4,287 against the existing 100-tile policy. Keeping 12 hands still lost -$4,338 +/- $1,959. The adaptive gate stopped at 75 and beat forced 100 in 80 of 80 games, by +$16,919 +/- $2,244.

Final validation:

| Request | Actual stop | Comparator | Seeds | Points | Paired money delta |
|:---|---:|:---|---:|---:|---:|
| 50 | 50 | 50-tile 1.14.0 | 40 | 50% | $0 +/- $0 |
| 75 | 75 | 50-tile 1.14.0 | 40 | 1% | -$16,622 +/- $2,213 |
| 100 | 75 | forced 100 | 40 | 100% | +$16,919 +/- $2,244 |

Overall decision: do not change root `main.py`. Full physical expansion does not have positive marginal value with the current execution model. The safe result is a capacity gate that stops at 75 when 100 is requested, but 75 still fails the economic acceptance gate against 50. Do not tune 100 again until a 75-tile policy clears movement below 50%, animal neglect below 12% and productive occupancy above 90%.

## Round 38 full-field routing follow-up

Status: one stable improvement to the 75-tile policy, but no policy that makes 75 tiles beat the 50-tile champion.

The candidate is `agents_2.0.x/round38_2_hire_batch/`. Root `main.py` remains unchanged. Every score test used paired, seat-swapped seeds.

### Replay diagnosis

Two strong ladder replays use all 75 tiles and finish with $145,025 and $125,048. Their policies hire earlier and complete more work at one tile before moving.

| Policy | Movement | Work | Consecutive work on same tile | Mean gap between work |
|:---|---:|---:|---:|---:|
| Ning Gu replay | 48.1% | 37.6% | 39.8% | 0.83 tiles |
| Toni Blanco replay | 64.2% | 29.9% | 20.4% | 1.56 tiles |
| 75-tile 1.14.0 | 55.9% | 30.2% | 19.0% | 1.30 tiles |

Ning Gu also completes 314 `FEED` and 322 `CARE` actions. A representative improved local episode completes 209 and 204. The main remaining loss is animal output.

### Hiring timing

The old settings claim a 14-hand cap but can hire only three hands in each of four hours. They realize 12 hands and 282 unit-turns on a full day. A larger order reaches the same 12 hands earlier without more payroll.

| Maximum hands | Hire batch | Seeds | Paired delta vs old 75 | Decision |
|---:|---:|---:|---:|:---|
| 12 | 5 | 20 | +$3,582 +/- $4,479 | neutral |
| 12 | 10 | 20 | +$5,110 +/- $3,068 | screen pass |
| 12 | 10 | 40 fresh | +$1,908 +/- $2,521 | neutral-positive |
| 14 | 5 | 20 | +$363 +/- $3,326 | reject |
| 14 | 10 | 20 | +$1,961 +/- $4,105 | reject |

Fourteen hands do more work but their Fibonacci payroll does not pay back. Moving hires before land on expansion turns was inert: +$7,729 versus +$7,746 for the same control block.

### Water and low-input acreage

A contiguous snake split improved locality over checkerboard water cohorts but lost -$3,451 +/- $1,861 on 40 seeds. It reported 58.0% movement, 38.6% missed water, 28.8% missed feed and 37.6% missed care.

The low-input outer-crop hypothesis also failed. These arms changed only ongoing strawberries and tomatoes at distance three or more from a shed port.

| Outer policy | Seeds | Paired delta vs old 75 |
|:---|---:|---:|
| No fertilizer | 20 | -$20,976 +/- $3,736 |
| Water only for survival | 20 | -$6,407 +/- $3,100 |
| Harvest only at capacity | 20 | -$9,574 +/- $2,031 |

The saved operations are worth less than the lost production.

### Tile bundles and local radius

The selected route keeps a unit on a tile for the next legal operation if it worked there on the previous turn. Emergencies can still interrupt the bundle. Selecting every underfoot task without this guard lost -$1,549 +/- $2,786.

The guarded bundle scored +$3,645 +/- $3,576 on 20 seeds and +$1,574 +/- $1,687 on 40 fresh seeds. Combining it with a 10-order hire batch scored +$4,699 +/- $2,940 and confirmed at +$3,390 +/- $2,166.

Reducing the local trip radius from two tiles to one produced the largest extra gain. The screen scored +$8,838 +/- $2,416 against old 75. A fresh 40-seed confirmation scored +$6,752 +/- $2,359. The final 200-seed confirmation scored 77% points and **+$6,454 +/- $1,111**, with 308 wins in 400 games and no failures.

The mechanism probe changed as follows.

| Metric | Old 75 | Selected 75 |
|:---|---:|---:|
| Movement | 55.9% | 51.1% |
| Work | 30.2% | 31.6% |
| Same-tile work | 19.0% | 33.5% |
| Mean work gap | 1.30 | 1.12 |
| Missed water | 16.7% | 14.3% |
| Missed feed | 29.1% | 19.4% |
| Missed care | 34.5% | 22.4% |

Productive occupancy is 85.7%. The policy improves every mechanism metric but does not clear the registered 90% occupancy, 50% movement or 12% neglect gates.

### Closed follow-up arms

The following changes did not improve the selected route:

- a continuation weight of 0.5 or 1.0;
- distance weights of 1.0 or 1.5;
- no routing RL;
- zone penalties of zero, two or three;
- one to three animal specialists, including feed-only specialists;
- four feeder units, which were inert with pickup-on-demand;
- `CARE` before safe `WATER`;
- 14 or 16 animals;
- 14 hands;
- strawberry caps of 36 or 42;
- a strawberry-free outer regime.

The fixed plant-count screen buys 75 tiles but leaves excess tiles bare. It establishes the economic ceiling after the routing gain.

| Plant cap | Seeds | Paired delta vs 50 champion |
|---:|---:|---:|
| 42 | 20 | -$3,065 +/- $2,218 |
| 48 | 20 | -$3,450 +/- $2,753 |
| 55 | 20 | -$3,465 +/- $3,602 |

Adding 14 or 16 animals to the 42-plant arm lost -$6,850 +/- $1,984 and -$7,043 +/- $3,035. Filling the spare tiles with more animals is not economic.

### Final decision

The selected 75-tile policy still loses to the 50-tile champion: -$12,081 +/- $2,631 on 40 fresh paired seeds. On 50 tiles the full route package is neutral at -$97 +/- $1,706. The scale improvement therefore passes the 50-tile regression gate and strongly beats old 75, but it fails the economic land gate.

Keep the three selected mechanisms in the experimental Agent 2 candidate: hire batch 10, guarded tile bundles and trip radius one. Do not change root `main.py`. Do not test 100 tiles until a 75-tile policy beats the 50-tile champion and clears the mechanism gates.

## Round 39 staged 75-tile utilization

Status: accepted. The 75-tile candidate beats the frozen 50-tile champion.

All experiments used `agents_2.0.x/round38_2_hire_batch` in the isolated worktree. Root `main.py` stayed unchanged. Screens were paired and seat-swapped.

### Cash and animal diagnosis

The fast hire batch exposed a market-order timing error. On expansion mornings, workers spawned at the shed before bought wheat arrived and then left empty-handed. On seed 3762600, three animals escaped the next morning. Moving an urgent wheat purchase after same-turn sales and before hires reduced that episode's gap from -$26.8k to -$5.0k.

The environment also permits `CARE` before `FEED`. The frozen task generator hid `CARE` until the animal was fed. Full pre-care overloaded the queue. Pre-care restricted to animals with one unfed day improved the combined policy.

| Arm | Seeds | Delta vs 50 champion | Decision |
|:---|---:|---:|:---|
| Sale-funded feed, urgency 1, two feed-days | 20 | -$4,394 +/- $2,870 | keep |
| Full pre-care | 20 | -$6,762 +/- $3,061 | reject |
| Urgent pre-care plus sale-funded feed | 20 | -$3,495 +/- $2,381 | keep |
| One feed specialist | 20 | -$6,719 +/- $3,643 | reject |
| Two feed specialists | 20 | -$7,079 +/- $2,483 | reject |
| Expansion-only 14 hands | 20 | -$5,352 +/- $2,221 | reject |

### Closed cash and routing arms

Same-turn sale funding did not generalize beyond urgent feed. Funding seeds, prioritizing a carried-wheat emergency, and changing the selected feed target all lost after the feed fix was present.

| Arm | Seeds | Delta vs 50 champion |
|:---|---:|---:|
| Sale-funded seeds | 20 | -$3,735 +/- $3,003 |
| Production-night feed tiebreak | 20 | -$4,357 +/- $2,702 |
| Both | 20 | -$7,502 +/- $3,028 |
| Expansion seed batch 4 for two days | 20 | -$4,483 +/- $2,084 |
| Carried-wheat crisis routing | 20 | -$4,453 +/- $2,566 |
| Both seed batch and crisis routing | 20 | -$6,287 +/- $2,712 |
| Thirteen hands all season | 20 | -$5,374 +/- $2,427 |
| Fourteen hands, batch 10 | 20 | -$11,556 +/- $3,525 |

Strawberry caps of 42 and 48 lost -$11,210 and -$7,140. The issue was total concurrent work, not crop identity.

### Staged utilization

A fixed cap of 42 plants first crossed the old 50-tile score on the screen at +$2,061 +/- $1,993, but fell to +$520 +/- $1,962 on a fresh 40-seed block. Releasing capacity after the expansion shock was stronger.

| Schedule | Seeds | Delta vs 50 champion | Decision |
|:---|---:|---:|:---|
| 42 plants, then 48 on day 18 | 40 fresh | +$2,544 +/- $2,000 | pass |
| 42 plants, then 55 on day 22 | 40 fresh | +$1,942 +/- $1,728 | pass |
| 42, then 48, then 63 on day 24 | 40 fresh | +$2,449 +/- $2,408 | screen pass |
| 42, then 48 on day 18 | 200 fresh | **+$3,581 +/- $944** | accept |
| 42, then 48, then 63 on day 24 | 200 fresh | +$842 +/- $987 | reject |

The accepted 200-seed confirmation scored 74% points, won 296 of 400 games, averaged $82,732 and had no failures. Its lower 95% confidence bound is +$2,637.

The full 63-plant release would combine with 12 animals to occupy all 75 tiles, but its 200-seed lower confidence bound was -$145. Full physical occupancy therefore remains rejected. The accepted policy buys 75 tiles and uses only the positive-marginal part of the field during the measured season.

### Mechanism and regression gates

The ten-seed probe for the accepted default reported 45.3% movement, 30.7% work, 35.1% same-tile work, a 1.01-tile mean work gap, 2.7% missed water, 8.7% missed feed and 9.5% missed care. Movement and animal-neglect gates now pass. Mean productive occupancy is 69.7% because capacity is intentionally held at 42 and then 48 plants.

On 50 tiles, the same routing, feed and urgent pre-care package scored 100% points and +$7,015 +/- $772 over 40 fresh seeds against the frozen champion. There is no 50-tile regression.

### Final decision

Keep land 2, 12 hands, hire batch 10, guarded tile bundles, radius 1, sale-funded urgent feed, urgent pre-care, a 42-plant expansion cap and release to 48 plants on day 18 as the Agent 2 default. Do not enable the day-24 release to 63. Root `main.py` remains unchanged.

## Round 40 marginal field follow-up

Status: no further change accepted. The Round 39 default remains the 75-tile champion.

All direct tests used a configured loader that gives each agent an isolated environment. This permits low-variance comparisons between one changed setting and the default in the same process. Root `main.py` remained unchanged.

### Plant admission and endgame

The default 42-plant cap and day-18 release to 48 is a local optimum. Direct paired tests against that default rejected lower and higher initial caps, later releases, gradual ramps and a larger release.

| Arm | Seeds | Direct delta vs default |
|:---|---:|---:|
| Initial cap 38 | 40 | -$1,816 +/- $808 |
| Initial cap 40 | 20 | -$834 +/- $859 |
| Initial cap 44 | 20 | -$453 +/- $1,340 |
| Release cap 45 | 20 | -$262 +/- $876 |
| Release cap 51 | 20 | -$2,428 +/- $1,543 |
| Release day 17 | 20 | -$899 +/- $1,455 |
| Release day 19 | 20 | -$1,223 +/- $1,059 |
| Release day 20 | 20 | -$437 +/- $905 |

Linear cap growth of two, three or four plants per day lost $5.3k, $7.4k and $6.3k on the first three-seed mechanism screen. Late caps of 52 and 56 gave small same-block gains against the frozen 50 champion, but both lost on a fresh block and did not survive direct comparison.

The full-field loss is not only a terminal cashout error. Suppressing terminal tasks, harvesting before terminal water, forcing the extra cohort to carrot or wheat, and fertilizing only the terminal cohort did not beat the 48-plant schedule. A short wheat cohort from day 19 also failed directly.

| Short wheat cap | Seeds | Direct delta vs default |
|---:|---:|---:|
| 52 | 20 | -$1,797 +/- $1,028 |
| 56 | 20 | -$3,278 +/- $1,174 |
| 63 | 20 | -$5,635 +/- $1,623 |

Reassigning the same crop counts by distance also failed. Putting short-cycle crops near the shed lowered own money by about $2.7k on four seeds. The reverse order lowered it by about $4.0k. Geometry alone does not repair admission of too much work.

### Feed, care and market state

Accounting for wheat consumed by actions before the market executes was correct but action-neutral at this scale: +$19 +/- $197 over 40 direct seeds. The existing sale-funded feed rule remains important. Disabling it lost $2,696 +/- $1,309 over 20 direct seeds.

The current two-day feed target and 50% sale-proceeds allowance remain the best tested settings. A one-day target scored +$99 +/- $215. A three-day target scored -$392 +/- $653. Sale shares of 25%, 75% and 100% all scored below the default on the same block.

Restricting all care to one species caused large losses. Restricting only pre-care to sheep gave an initial +$345 signal, then failed the 80-seed confirmation at -$33 +/- $443 and 49% points. Feeding or caring for production-night animals before safe crop work also failed.

### Routing retest

The staged plant cap did not expose a new local routing optimum. Distance weights 0.3 and 0.8, continuation weights 0 and 0.25, and the earlier service-flow remap all failed. Continuation weight zero screened at +$668 +/- $1,023, then confirmed at -$273 +/- $521 over 80 fresh direct seeds and 43% points.

### Final decision

Keep the Round 39 default unchanged. It beats the frozen 50-tile champion by $3,581 +/- $944 over 200 fresh paired seeds. Every tested attempt to fill the last 15 crop slots displaced higher-value animal or crop work. Full physical occupancy remains an invalid target for the present 30-day economy. The next material experiment requires a joint crop-and-route admission solver that prices the work displaced by each added plant, not another static cap or task-priority rule.

## Round 41 release 1.15.0

Status: released locally as the new champion.

The accepted Round 39 policy was frozen without a behavior change as `agents_1.0.x/v1_15_0_staged_field` and `agents_1.0.x/v1_15_0_staged_field.tar.gz`. The release keeps land 2, 12 hands, hire batch 10, guarded tile bundles, trip radius 1, sale-funded urgent feed, urgent pre-care and the 42-to-48 staged plant cap.

The final version gate used 400 fresh paired seeds `3772000..3772399` against frozen 1.14.0. Version 1.15.0 scored 77% points, won 614 of 800 games and finished at **+$3,447 +/- $720**, with no failures.

The held-out regression pool used 10 paired seeds per opponent. The release scored 96% points, won 403 of 420 games, was positive against all 21 opponents and had no failures.

Two independent archive builds were byte-identical. The archive SHA-256 is `daaaea0121ac370efe4da1a37b6b0fd620df10c090613fadb7671360d1bf1067`. Its manifest records candidate `1.15.0`, stage `39`, source commit `f2dd7895c05003c1ee0a90f2b96eda56dcbfd05b`, `kaggle-environments==1.32.7` and the frozen 1.14.0 baseline hash.

`tools/runner.py` now resolves `champion` to the immutable 1.15.0 source directory. Root `main.py` remains the historical one-file 1.14.0 submission. Kaggle submission uses the 1.15.0 tar archive.

## Round 42 demand-driven herd and field scaling

Status: dynamic herd mix accepted and released locally as 1.16.0. All work used the isolated `kaggriculture-fourth-quadrant-round42` worktree.

### Latest 1.15.0 ladder games

The pull contains the nine newest public games and one validation game. Version 1.15.0 won seven of nine public games, averaged $92,814 and averaged a +$28,801 margin. All three opponents that bought 100 tiles lost. At day 21 our farm averaged 47.1 plants, 12 animals and 15.7 empty owned tiles.

The empty tiles are not caused by a large seed stock. Mean seed stock was 1.65 and the per-game maximum averaged 9.33. The first extra quadrant was bought on day 9 in six games and day 11 in three. The second extra quadrant was bought on day 11 in all nine games. A representative land failure had $3,149 against a $3,400 land-and-seed gate and bought animals before the next sale restored the missing cash.

Late animal service remained the visible execution loss. At hour 23 the farm averaged 1.46 unfed animals, 1.66 uncared animals, 12.89 wheat carried by units and 10.03 wheat in the shed. This is delivery failure, not wheat scarcity.

### Dynamic herd mix

The planner recalculates the value of each animal from visible shops and market state. It projects product revenue and fertilizer revenue, then subtracts animal cost, wheat cost and primitive service work. Existing and carried animals remain part of the target. A goose is admitted only when its full margin is positive.

Direct confirmation against frozen 1.15.0 used 200 paired seeds and both seats.

| Games | Wins | Ties | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|---:|
| 400 | 249 | 10 | 64% | **+$2,268 +/- $752** | 0 |

The target changed from the fixed seven cows and five sheep in seven of nine ladder states on day 3 and five of nine on day 9. No measured market made geese profitable after purchase, feed and work costs.

The 50-tile regression used 40 paired seeds. Dynamic mix scored 70% points and **+$2,200 +/- $1,368**, with no failures.

### Dynamic herd count

The mix can vary, but the service limit fixes the accepted total at 12. Lower and higher bounds were tested directly against the accepted planner.

| Count policy | Paired delta | FEED backlog | CARE backlog |
|:---|---:|---:|---:|
| Minimum 9 | -$3,404 +/- $4,264 | 9.3% | 10.0% |
| No minimum | -$5,940 +/- $3,266 | 8.2% | 8.8% |
| Dynamic limit 14 | -$4,858 +/- $2,820 | 12.2% | 13.3% |
| Dynamic limit 16 | -$4,170 +/- $3,076 | 13.7% | 15.2% |

Less service failure did not pay for lost milk and wool. More margin-positive animals created enough service failure to erase their projected value. Twelve is the measured execution boundary, not an untested constant.

### Land timing and blocked cash

Three direct changes all failed on ten paired seeds.

| Arm | Paired delta | Wins |
|:---|---:|---:|
| Same-turn sale-funded land | -$17,823 +/- $5,609 | 2/20 |
| One-day seed reserve | -$75,524 +/- $11,078 | 0/20 |
| Post-land hiring to 20 | -$67,947 +/- $14,117 | 0/20 |

Holding one animal purchase when the land gate was less than $600 away was action-neutral on ten fresh pairs and on the ladder replay seed. The current wait preserves the valuable opening crop. Earlier land without enough seeds or workers destroys more value than the idle cash costs.

### The last 15 tiles and the fourth quadrant

Route-priced marginal admission, fixed full admission, more hands and a bounded late crop calendar all failed.

| Arm | Paired delta |
|:---|---:|
| Marginal field, work price 30 | -$2,501 +/- $3,316 |
| 63 plants, 12 animals, 14 hands | -$9,714 +/- $12,107 |
| 63 plants, 7 animals, 14 hands | -$29,975 +/- $6,337 |
| Day 20 one-shot crop cohort 3 | -$1,179 +/- $2,035 |
| Day 18 one-shot crop cohort 6 | -$2,311 +/- $2,894 |
| Day 18 one-shot crop cohort 13 | -$5,136 +/- $4,732 |

The calendar stopped refill and removed most standing terminal yield. Large cohorts still discarded 31 to 56 units at the shed. The limit is the complete production, transport and sale chain, not the planting decision alone.

Forcing 100 tiles also failed on 20 paired seeds. Default fourth-quadrant expansion lost $4,438 +/- $2,175. Plant caps 63, 72 and 88 lost $9,488, $15,469 and $19,006. The fourth quadrant remains closed until extra assets on the existing 75 tiles have positive marginal value.

### Feed delivery

A broad late FEED selector lost $371 +/- $659 on 20 pairs. Limiting pickup to selected carriers lost $2.7k to $4.0k. Disabling pickup-on-demand and using four feeder units first screened at +$1,187, then failed the 40-pair confirmation at **-$1,035 +/- $2,295**. It reduced movement and service misses but did not improve score reliably.

`tools/scaling.py` now reports carrier calls, multi-carrier calls, wheat per carrier, end-of-day carriers and end-of-day carried wheat.

### Release 1.16.0

The release is `agents_1.0.x/v1_16_0_dynamic_herd` and `agents_1.0.x/v1_16_0_dynamic_herd.tar.gz`. It changes only the herd planner from 1.15.0. The 75-tile, 12-hand, route, feed, care and 42-to-48 plant policy remains unchanged.

The regression pool used ten paired seeds per opponent. Version 1.16.0 scored 97% points, won 407 of 420 games and was positive against all 21 opponents, with no failures.

Archive equivalence used 100 seeds and both seats. It compared 143,800 actions over 200 complete episodes and found zero mismatches and zero failures. Archive decision p99 was 7.00 ms against the one-second action limit.

The archive SHA-256 is `623859249435332fc4099f66f5e1c7ebdf82627a6be25450d068c34324078833`. Its manifest records candidate `1.16.0`, stage `42`, source commit `b80184f6020d125b837ae0682956c814f1b1e596`, `kaggle-environments==1.32.7` and the frozen 1.14.0 baseline hash. Root `main.py` remains the historical one-file 1.14.0 submission.

The post-release review identified two model inaccuracies. The current marginal inventory term treats every placed, shed and carried animal as a new animal with the full horizon. It also omits known MILK, WOOL and EGG already held privately. Nine ladder replays showed that an age-aware estimate changes the next-animal choice in eight of 36 sampled states, including three states before the herd cap.

The corrected model counts each placed animal's remaining phase-aligned production through day 29, keeps already harvested tile yield exact and models held or planned animals from their future placement. Direct testing used 20 paired seeds per arm.

| Arm | Paired delta | Decision |
|:---|---:|:---|
| Age-aware existing animals | -$1,647 +/- $1,574 | reject |
| Private product stock | $0 +/- $0 | inert |
| Both corrections | -$1,647 +/- $1,574 | reject |

The first supply correction changed the mix in the wrong economic direction. It also exposed a second error: the margin model added harvested stock and all future production to one terminal inventory value. That made product available for sale today depress the price of product from a new animal several days later.

### Release 1.17.0

The corrected policy keeps the age and phase count but applies price saturation only to pending and future product. It excludes harvested product that can be sold before the new animal starts production. A stricter overlap-only model lost $2,302 +/- $1,653 on 40 paired seeds and was rejected. Species realization and existing-supply calibration also reversed on confirmation and were rejected.

The selected stockless policy was neutral against 1.16.0.

| Board | Paired seeds | Delta | Points | Failures |
|:---|---:|---:|---:|---:|
| 75 tiles | 40 | -$36 +/- $1,198 | 46% | 0 |
| 50 tiles | 40 | -$721 +/- $971 | 42% | 0 |

The source is `agents_1.0.x/v1_17_0_age_aware_herd`. Exact archive validation compared 143,800 actions over 200 episodes and found zero mismatches and zero failures. Decision p99 was 33.11 ms against the one-second limit. The full suite passed 325 tests. The archive SHA-256 is `fb7cc7b122fe36994f27974a0c92785307061afe02c0ad0d98b0ec4f0703595e`. It is a local release only and has not been sent to Kaggle. Future wheat still uses one current quote; test the buy curve independently.

## Round 43 bounded reinvestment and release 1.18.0

Status: accepted and released locally as 1.18.0. All work used the isolated `kaggriculture-compounding-round43` worktree.

Static early plant caps and a permanent thirteenth hand failed. A hand cap of 13 lost $1,444 +/- $2,861. Early caps from 46 through 54 lost between $3,932 and $12,522. Permanent assets spent cash before their complete production and service chain could repay it.

A tracked cohort changed the result. The planner opens a temporary cap only on days 11 through 13, forces the extra positions to one short crop and then returns to the normal cap. The harvested positions are not refilled by this rule.

Strawberry cohorts did not confirm. A four-plant cohort first scored +$1,507, then scored -$412 +/- $1,553 on a fresh block. It increased movement and displaced tomato, milk and later crop revenue. Wheat used the free field and also supplied the herd.

| Wheat cohort | Paired seeds | Delta | Points |
|---:|---:|---:|---:|
| 6 | 40 | +$857 +/- $1,008 | 66% |
| 10 | 20 | +$339 +/- $1,325 | 55% |
| 12 | 40 | +$736 +/- $1,227 | 70% |
| 15 | 40 | +$691 +/- $1,380 | 64% |
| 18 | 20 | +$1,052 +/- $1,509 | 57% |
| 21, full 63-plant cap | 20 | +$151 +/- $795 | 60% |

The selected 12-plant cohort raised productive occupancy from 69.6% to 72.0% in the mechanism probe. It planted 11.7 wheat tiles on average, raised work from 30.4% to 31.3% and lowered idle time from 21.5% to 19.8%. Feed misses stayed at 10.0% and care misses improved from 10.9% to 10.7%. Full physical occupancy was neutral because the last tasks displaced higher-value work.

The first cash gate reserved the most expensive crop seed while the margin omitted the selected crop's seed cost. The corrected gate uses 12 wheat seeds, keeps $400 cash and subtracts $120 from projected margin. The final direct confirmation used 200 fresh paired seeds `4301550..4301749`.

| Games | Wins | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|
| 400 | 276 | 69% | **+$1,517 +/- $435** | 0 |

The 50-tile regression was action-identical at $0 +/- $0 over 40 paired seeds. The held-out regression pool used ten paired seeds per opponent. Version 1.18.0 scored 97% points, won 409 of 420 games and was positive against all 21 opponents.

Fertilizer was already active in the policy. Across ten recent ladder games it executed 1,009 of 1,012 requested fertilizer actions: 944 on strawberry and 65 on tomato. State transitions showed 1,294 doubled production increments. Wheat was not fertilized. Fertilizing only the new wheat cohort scored -$86 +/- $678. Fertilizing every wheat crop with owned fertilizer scored -$950 +/- $1,298. Both variants were rejected because their extra work displaced more valuable tasks.

The release source is `agents_1.0.x/v1_18_0_compounding_wheat`. Exact archive validation compared 143,800 actions over 200 episodes and found zero mismatches and zero failures. Decision p99 was 7.57 ms. The full suite passed 336 tests. The archive SHA-256 is `faa8c73a9d5276d2487ef70940f7a38c36e436b66a95a6a2fd2b1c3e88802e13`. It is a local release and has not been sent to Kaggle.

## Round 44 daily routes and release 1.19.0

The game scorecard found 46.2% movement, 10.1% missed feed service and 10.8% missed care service in 1.18.0. It also found 1,428 idle unit-turns per game, but only 9 to 21 idle turns per day during the day 21 to 26 peak. Cash was not the limiting resource after day 11. Peak transport and service work was the limit.

The selected scheduler builds one open route per unit after the daily workforce changes. It may select another task only within the safety class selected by 1.18.0. The route accepts a maximum six-tile immediate detour. Feed pickup uses six-unit loads with pickup-on-demand disabled.

Isolated broad animal harvest lost $1,160 +/- $1,935. A late planting guard scored -$120 +/- $891. A product-cap harvest priority was inert. Six-unit feed pickup alone first scored +$1,453 +/- $2,252 but was not significant. The complete route and feed policy passed each confirmation.

| Paired seeds | Games | Wins | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|---:|
| 20 | 40 | 31 | 78% | +$2,241 +/- $1,050 | 0 |
| 40 | 80 | 57 | 71% | +$1,781 +/- $1,212 | 0 |
| 100 | 200 | 136 | 68% | **+$2,320 +/- $1,228** | 0 |

On a separate ten-pair scorecard, the candidate scored +$4,195. Movement fell from 46.2% to 42.8%. Missed water fell from 3.3% to 2.6%, missed feed from 10.1% to 8.6%, and missed care from 10.8% to 9.4%.

Higher crop caps still failed. Against the route candidate, five extra plants lost $565, ten lost $5,454 and fifteen lost $9,288 in the screen. Two extra plants first scored +$125, then reversed to -$1,284 +/- $1,853 on 20 fresh pairs. The selected candidate keeps the 1.18.0 crop cap and herd policy.

The release source is `agents_1.0.x/v1_19_0_daily_routes`. It is the local champion and has not been sent to Kaggle. Archive and single-file equivalence each compared 28,760 actions over 40 games and found zero mismatches and zero failures. Decision p99 was 7.55 ms. The full suite passed 373 tests. The archive SHA-256 is `555584a55a70ecf87a8a5c508293715ee27e48ee768631a479a93a304b98c4dc`.

## Round 45 immediate sales and release 1.20.0

The game scorecard showed storage overflow while the farm held saleable products. The accepted arm sells every market surplus immediately. It keeps the existing wheat and fertilizer reserves. It changes no crop, herd, route or labour decision.

The first screen used 20 fresh paired seeds and scored +$1,638 +/- $1,546. The next 40-pair block scored +$786 +/- $658. The final direct confirmation used 100 fresh paired seeds `4403100..4403199`.

| Paired seeds | Games | Wins | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|---:|
| 100 | 200 | 128 | 64% | **+$1,734 +/- $798** | 0 |

On a separate ten-pair scorecard, shed overflow fell from 15.6 to 10.3 units per game. Mean cash increased by $665. Quoted strawberry revenue increased by $1,338, milk by $608 and wheat by $389. Movement and work were unchanged.

The 50-tile regression used 40 paired seeds and scored **+$1,333 +/- $1,010**, with 47 wins, six ties and zero failures over 80 games. The held-out regression pool used ten paired seeds per opponent. Version 1.20.0 won 416 of 420 games, was positive against all 21 opponents and had no failures.

The release source is `agents_1.0.x/v1_20_0_always_sell`. It changes one default from 1.19.0. The immediate-sale setting remains reversible with `KAGG_ALWAYS_SELL=0`. Archive and single-file equivalence each compared 28,760 actions over 40 games and found zero mismatches and zero failures. Decision p99 was 8.65 ms. The full suite passed 374 tests. The archive SHA-256 is `57b9cb3fcb3cb0ce2f3f9784c5ba1b2c3ab3f57d7d8cc525650a00999d771712`. It is a local release and has not been sent to Kaggle.

## Round 46 work slack, service and reinvestment

Status: all policy arms rejected. Version 1.20.0 remains the champion. Work used the isolated `experiment/round46-slack-water` branch.

The first ten-pair scorecard for 1.20.0 reported 71.9% productive occupancy, 42.8% movement, 31.7% work and 19.3% idle time. Missed water, feed and care were 2.7%, 8.9% and 9.3%. Mean crop drought deaths were 2.0 per game. The policy bought the first extra quadrant on day 9, which made 50 tiles available on day 10. Cash before day 9 was too low for an earlier purchase.

### Water slack and added capacity

The candidate never removed `WATER!`. It kept safe water that added non-ongoing yield or a fertilized ongoing-crop bonus. Other safe water used stable cohorts. A second arm also kept work under a unit.

| Arm | Paired seeds | Delta |
|:---|---:|---:|
| Mandatory water only, no yield guard | 10 | -$39,048 +/- $5,964 |
| Mandatory water with yield guard | 10 | -$6,671 +/- $2,188 |
| Two cohorts, no yield guard | 10 | -$33,102 +/- $4,282 |
| Two cohorts with yield guard | 10 | -$5,737 +/- $1,663 |
| Three cohorts with yield guard | 10 | -$7,774 +/- $1,895 |
| Two cohorts, yield guard and underfoot work | 10 | -$5,498 +/- $1,604 |
| Same arm with care before safe water | 10 | -$3,391 +/- $2,696 |

The two-cohort scorecard cut idle time from 19.3% to 14.8%, but movement rose from 42.8% to 52.2%. Missed water rose to 36.3%, crop drought deaths rose to 3.5 and lost held crop yield rose from 3.4 to 18.4 units. Removing tasks did not create useful routes.

The saved work did not make more assets profitable. Release caps of 54 and 60 plants lost $8,995 and $10,079. Fourteen dynamic animals lost $6,218. A fixed 54-plant and 14-animal portfolio lost $13,031. All screens used ten paired seeds and had no failures.

### Animal service and route settings

Care before safe water was the only arm with the same positive sign in two screens: +$230 +/- $734 on ten pairs and +$294 +/- $795 on 20 new pairs. The final 100-pair confirmation reversed to -$157 +/- $333 and 48% points. A mechanism scorecard reduced missed feed from 8.9% to 8.6% and missed care from 9.4% to 9.2%, but this did not increase money.

| Arm | Paired seeds | Delta |
|:---|---:|---:|
| Pre-care for every service day | 10 | -$4 +/- $1,251 |
| Care priority plus full pre-care | 10 | -$1,252 +/- $2,189 |
| Same arm with a late work reserve | 10 | -$1,307 +/- $2,283 |
| Production-night feed choice | 10 | -$668 +/- $2,121 |
| Four feed carriers | 20 | -$662 +/- $1,396 |
| Daily-route detour 2 | 10 | -$52 +/- $2,586 |
| Daily-route detour 4 | 10 | -$1,507 +/- $2,305 |
| Daily-route detour 8 | 10 | +$4 +/- $1,171 |

The selected six-tile daily-route detour remains unchanged.

### Earlier land and peak labour

A bounded first-land reserve was action-identical when enabled on days 7, 8 or 9. The farm had mean maximum cash of $915 on day 7, $613 on day 8 and $3,968 on day 9. The current policy already placed the land order on day 9.

A one-time wheat bridge replaced four, six, eight or ten opening melons. It tried to sell a short crop before the normal day-9 land purchase. The four arms lost $12,134, $14,825, $11,936 and $15,915. The bridge reduced our premium-crop supply and left the shared melon price to the opponent.

A thirteenth hand used only during selected peak windows also failed. Days 12 to 17 lost $933, days 18 to 26 lost $1,092 and days 21 to 26 lost $461. An asset-count gate lost $1,709. The extra useful work did not repay the $233 daily marginal wage.

### Decision

Do not release any Round 46 policy. Safe watering is productive work under the current crop mix. The first extra land purchase already uses the first large harvest. Twelve animals and 12 hired hands remain the measured economic limit. The next field experiment must change the complete crop, route and shared-market plan. It must not add another static cap, watering period or labour window.

## Round 47 market compounding

Status: released as local champion 1.21.0.

Twenty new 1.19.0 ladder replays exposed a test gap. The agent bought both extra quadrants after its first melon harvest. Winning opponents bought the second quadrant near day 7, sold wheat through the season and maintained more productive assets. The local lineage pool did not represent this strategy.

`tools/replay_scorecard.py` now applies the common scorecard to stored ladder games. `tools/replay_eval.py` runs a candidate against the opponent's recorded actions on the original seed and seat. The submitted 1.19.0 agent reproduced all 33 tested ladder games exactly, including both rewards in every game.

The latest 20 games showed the execution gap:

| Metric | 1.19.0 | Winning opponents |
|:---|---:|---:|
| Productive occupancy | 73.0% | 78.6% |
| Idle unit-turns | 18.4% | 8.4% |
| WATER | 981 | 838 |
| PICKUP | 429 | 255 |
| PLANT | 91 | 154 |
| Requested wheat sale units | 73 | 864 |

The selected policy replaces six opening melons with one wheat cohort and caps standing melons at 13. The wheat harvest provides cash before the normal melon harvest. The first extra quadrant is available on day 10 in every measured replay instead of 44% of them. Productive assets on day 12 rise from 35.2 to 52.9. The melon cap then prevents the changed market state from moving the later portfolio away from strawberry.

On the newest 20 ladder replays, 1.20.0 won nine games, scored $85,393 and held a mean $2,933 lead. The candidate won 15, scored $92,489 and held a mean $18,927 lead. On 13 older unseen 1.19.0 replays, the candidate scored $93,561 against $88,946 for 1.20.0. Across all 33 replays, the candidate improved match margin by **$10,941 +/- $7,035** in 26 games. Its own score improved by $6,119 +/- $9,993.

Fresh direct confirmations against 1.20.0 used 140 paired seeds:

| Paired seeds | Games | Wins | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|---:|
| 40, `4700020..4700059` | 80 | 59 | 74% | **+$4,261 +/- $1,721** | 0 |
| 100, `4700060..4700159` | 200 | 140 | 70% | **+$3,726 +/- $1,332** | 0 |

The 50-tile regression used 40 fresh paired seeds. It scored 66% points and **+$2,421 +/- $2,182**, with no failures.

The five-pair regression pool won 207 of 210 games, scored 99% points and was positive against all 21 opponents. Exact candidate equivalence against the tested configured arm compared 14,380 actions with zero mismatches and zero failures. Decision p99 was 9.85 ms.

Compact action fixtures keep all 33 counterfactual replay checks reproducible without the ignored raw replay files. Version 1.19.0 reproduced all 34 seats exactly. The full suite passed 396 tests.

Three interactions failed. Two-cohort safe watering lost $4,739 +/- $2,100. Pickup on demand lost $1,509 +/- $2,674. Raising the crop cap from 48 to 54 lost $3,974 +/- $2,384. Fourteen dynamic animals stayed inconclusive at +$959 +/- $1,395 on 20 pairs and reduced own replay score, so the candidate keeps 12.

The release source is `agents_1.0.x/v1_21_0_market_compounding`. Archive and single-file validation each compared 28,760 actions over 40 games and found zero mismatches and zero failures. Decision p99 was 56.1 ms. The deterministic archive SHA-256 is `7b951534e827797c351350f86fc9fda00676d11389a0e30e2bfc766303b3ad64`. It is a local release and has not been sent to Kaggle.

## Round 48 ladder gate and early assets

Status: selected `round48_1_ladder_bridge` for local release 1.22.0. All work used the isolated `experiment/round48-ladder-gate` worktree.

The completed ladder ratings exposed the mirror-test error. Version 1.21.0 reached 890.2, ahead of 1.15.0 at 863.7, 1.16.0 at 862.8, 1.19.0 at 852.4 and 1.17.0 at 842.5. The market-compounding change was the first local improvement in this line that also gave a clear ladder gain.

The new ladder report measured 157 public games from versions 1.15.0, 1.16.0, 1.17.0 and 1.19.0. Their losses shared the same early asset deficit. Winning opponents held 17 to 22 more productive assets on day 9, planted 56 to 82 more crops and requested 490 to 779 more wheat sales. They missed more safe water but completed more feed, care, harvest and planting work.

Increasing the opening wheat bridge from six to ten was the first accepted arm. The 40-pair confirmation used seeds `4800030..4800069`.

| Board | Paired seeds | Games | Points | Paired delta | Failures |
|:---|---:|---:|---:|---:|---:|
| 75 tiles | 40 | 80 | 74% | **+$3,044 +/- $1,389** | 0 |
| 50 tiles | 20 | 40 | 72% | **+$1,650 +/- $975** | 0 |

The bridge won 129 of 157 counterfactual ladder games, up from 118 for 1.21.0. It improved match margin significantly in every version group and recovered 11 losses.

The next arms filled the day 15 to 18 asset valley or allowed profitable animal additions up to 14. Each arm included the ten-wheat bridge. Local mirror results alone selected the complete combination.

| Arm | Fresh paired delta vs 1.21.0 | Cross-version wins |
|:---|---:|---:|
| Bridge only | +$3,044 +/- $1,389 | 100/160 |
| Plant release 46 on day 14 | +$2,624 +/- $2,140 | 93/160 |
| Dynamic herd up to 14 | +$3,435 +/- $2,276 | **105/160** |
| Plant release and dynamic herd | +$4,353 +/- $1,799 | 97/160 |

The plant release is rejected. It raises our mean score but reduces match wins against different policies. This is the same mirror error that the round was designed to detect. The selected herd is not a fixed 14. It keeps the minimum at 12, caps the economic plan at 14 and buys additions only when the existing marginal animal model gives positive value. Raising the work budget from 84 to 90 permits this calculation.

The final selected policy scored 58 wins in 80 games and **+$3,533 +/- $1,971** against 1.21.0 on fresh seeds `4800240..4800279`. On 50 tiles it scored 75% points and **+$4,153 +/- $1,949** against 1.21.0. It was positive against each of 1.15.0, 1.16.0, 1.17.0 and 1.19.0 and won 105 of 160 direct games. It won 126 of 157 older replay games and ten of 14 new 1.21.0 replay games, with no failures.

The fourth quadrant remains rejected. Buying it without more assets lost **$3,027 +/- $1,169**. A 63-plant, 14-hand plan lost **$16,889 +/- $1,907**. A 75-plant, 16-hand plan lost **$46,737 +/- $2,043**. The Fibonacci wage curve makes physical occupancy negative. The release keeps 75 tiles.

`tools/ladder_gate.py` reports the common failure shape across submitted versions. `tools/replay_eval.py` selects repeated submission groups and measures candidate and recorded-opponent scorecards. `tools/replay_compare.py` aggregates only candidate losses. Compact action fixtures make the counterfactual gate available without raw replay downloads.

The release source is `agents_1.0.x/v1_22_0_ladder_bridge`. Exact configured-policy equivalence compared 14,380 actions over 20 episodes and found zero mismatches and zero failures. Archive and single-file validation each compared 28,760 actions over 40 games with zero mismatches and zero failures. Decision p99 was 19.08 ms. The full suite passed 404 tests. The deterministic archive SHA-256 is `cd69331e98b21d81505de650925566ee94890f22b417d0ef891306cd98b14301`. It is a local release and has not been sent to Kaggle.

## Round 49 top-player routing

Status: selected an experimental route package. It is not a release.

Thirty-five current top-player games showed that the winner held less cash through day 9, then held $4,479 more by day 18. Winners used 31 more fertilizer actions, harvested 32 more units with 12 fewer harvest actions and used 55 fewer water actions. Fertilizer was not our missing mechanism: 1.21.0 already used 110 applications per game against 88 for the opponents that beat it. The larger gap was logistics. Version 1.21.0 used 456 pickups for 262 feeds and 259 care actions. Its winning opponents used 233 pickups for 285 feeds and 281 care actions.

A fixed copy of the top crop calendar failed. It raised occupancy, but its result depended on the opponent's supply. It lost all twelve Crop Dusta replay gates and helped only part of the junseok sample. A feed-demand forecast was neutral, and a visible crop-supply forecast reversed on fresh seeds. Eighteen animals lost $3,922 +/- $1,557. A persistent task target lost $8,181 +/- $3,073.

The selected package combines four mechanisms:

- global task value across the old safety classes;
- four feed carriers;
- distance price 100, reduced to 70 after an opponent reaches 30 productive assets by day 9;
- a $100 preference for work owned by the unit's daily route.

The package is enabled only when the configured land target is at least 75 tiles. A 50-tile target reproduced the 1.21.0 paired result exactly. On 100 fresh paired seeds `4902000..4902099`, the package scored 108 wins in 200 games and **+$716 +/- $709**, with no failures. The lower 95% bound was $7.

The current top replay gates also improved. Replacing Crop Dusta in twelve games produced three wins, an $85,180 mean score and a -$11,282 game margin. Replacing junseok in fourteen games produced six wins, an $84,484 mean score and a -$12,337 game margin. The package still does not match the top players.

The mechanism scorecard measured 5.9% missed feed and 6.4% missed care. Movement remained high at 52.9%. Exact route-load pickup added $930 +/- $735 locally but worsened the Crop Dusta replay margin, so it was rejected. The remaining route problem is movement, not animal service.

The experimental source became `agents_1.0.x/v1_23_0_depot_routes`. The fixed calendar is disabled. The selected routing settings are enabled. The full suite passed 417 tests at this stage.

## Round 49 depot delivery and storage loss

Status: accepted for local release 1.23.0.

The first storage metric counted carried goods before same-turn market sales. The corrected metric subtracts requested sales before it estimates the minimum end-of-day discard. The selected route package still discarded 11.2 product units per game. Mean terminal carried and shed product were both zero. The agent sold all remaining stock by season end, but it lost goods when day 21 and day 25 harvests exceeded the shed capacity.

The environment executes unit actions before market orders. The old policy planned sales from the shed before a unit's `DROP`, so newly delivered goods waited one turn. A same-turn sale of newly dropped crops and animal products scored only +$105 +/- $31 because normal play used `DROP` mainly on day 29.

The accepted depot route starts at hour 17 when shed plus carried inventory exceeds 85 units. It selects enough high-value carriers to clear the risk, sends them to the nearest unlocked shed port, drops their load and sells the new crops and animal products in the same turn. It does not sell carried wheat or fertilizer. It is active only for a configured target of at least 75 tiles.

Raising the economic underfoot value from 500 to 1200 first scored +$1,008 +/- $962 over 20 fresh pairs. The depot route then scored **+$3,616 +/- $552** over the strengthened route package on 20 new pairs and won all 40 games. The mechanism scorecard reduced minimum estimated discard from 11.4 to 0.0 units. Movement fell from 51.9% to 51.5%. The route cost raised missed feed from 6.4% to 7.7% and missed care from 7.1% to 8.7%, but the recovered goods and earlier sales paid for this work.

The final fixed-target confirmation against 1.21.0 used 100 fresh paired seeds `4902400..4902499`.

| Paired seeds | Games | Wins | Points | Paired delta | Failures |
|---:|---:|---:|---:|---:|---:|
| 100 | 200 | 154 | 77% | **+$3,539 +/- $766** | 0 |

The 50-tile regression reproduced 1.21.0 exactly with $0 +/- $0 and 14 ties in 20 games. The top-player replacement gates did not show a common regression. The fixed target won four of twelve Crop Dusta replacements, four of fourteen junseok replacements and two of three Ryo Hasegawa replacements. It improved the Crop Dusta replacement margin by about $3,700 and the Subramanya N margin by about $1,200. Its Ryo and junseok effects were neutral within the small samples.

Lower inventory targets were rejected despite large mirror gains. Target 75 scored +$1,451 +/- $745 over target 85. Target 65 added +$1,282 +/- $771 over target 75 and scored +$4,979 +/- $1,027 against 1.21.0 over 100 pairs. The target-65 Crop Dusta and junseok replay margins were about $1,900 and $2,100 worse than target 85. Crop-speed and urgent-backlog adaptive rules also won local screens and lost external quality. The selected external-safe target remains 85.

The scorecard now reports discard by product, discard by day and work-route distance by operation. WATER generated the largest work-route distance, followed by FEED and HARVEST. These metrics separate terminal stock, shed-capacity loss and travel between completed work actions.

The first full suite passed 420 tests in 233.97 seconds before release preparation. A direct gate against 1.22.0 then used 40 fresh paired seeds `4902600..4902639`. Version 1.23.0 won 55 of 80 games, scored 69% points and **+$1,939 +/- $1,876**, with no failures.

Adversarial review found that the first discard metric missed overflow from an explicit `DROP`. The simulator removes that overflow before it processes market sales. The corrected metric counts this loss. The new regression test reproduces a full shed, a four-unit drop and a same-turn sale. A ten-pair corrected scorecard still measured zero minimum discard for the accepted route.

The release source is `agents_1.0.x/v1_23_0_depot_routes`. Archive and single-file validation each compared 28,760 actions over 40 games with zero mismatches and zero failures. Decision p99 was 5.29 ms. The full suite passed 421 tests in 236.26 seconds. The deterministic archive SHA-256 is `53eaaf77307e7b9970977d25cbd3783f904c9622ed7c48a1bb65d6e2008c65cc`. It is a local release and has not been sent to Kaggle.

## Round 50 bridge and depot routes

Status: selected `round50_2_bridge_routes` as the next candidate. It is not a release.

The corrected 1.23.0 scorecard showed zero minimum shed discard. The next large losses were 51.7% movement, 17.6 lost pending-care units and 9.1 lost care units. WATER created 1,177 work-route tiles per game. Fixed routing and service changes did not improve score. A route-owner bonus of 200 lost **$1,949 +/- $1,670**. Depot start hours 18 and 19 scored -$40 +/- $314 and -$202 +/- $610. Depot target 90 scored +$85 +/- $577. CARE value 1,100 scored -$339 +/- $1,173, and 1,000 scored +$27 +/- $673.

Daily metrics exposed unused opening labour. Days 0 through 8 had 25 to 60 idle unit-turns and only 17 to 21 productive tiles. Version 1.23.0 had returned to the six-wheat bridge and work budget 84 from 1.21.0. Combining its depot routes with 1.22.0's ten-wheat bridge scored **+$3,581 +/- $1,684** on ten paired seeds. Restoring work budget 90 and the economic herd cap 14 added **+$2,758 +/- $2,425** over bridge-only on another ten pairs.

The combined policy confirmed against 1.23.0 on 20 fresh paired seeds `5000100..5000119`. It won 28 of 40 games, scored 70% points and **+$3,559 +/- $2,464**, with no failures. The 50-tile regression won 18 of 20 games and scored **+$3,250 +/- $2,162**.

The external gate used 42 recent public replay opponents. The combined policy won 39 games versus 34 for 1.23.0. It increased own score by **$9,395 +/- $6,177** and match margin by **$10,053 +/- $4,012**. Day-12 productive tiles rose from 55.7 to 61.5. Missed feed fell from 6.7% to 5.9%, missed care fell from 7.5% to 6.5%, and idle work fell from 8.8% to 7.7%. Missed water rose from 10.2% to 11.4%, but the extra early assets and animal service paid for it.

The candidate source is `agents_1.0.x/round50_2_bridge_routes`. It changes only three defaults from 1.23.0: opening bridge wheat 6 to 10, daily work budget 84 to 90 and dynamic herd cap 18 to 14. The work budget limits the actual economic herd plan to 14 animals. Exact configured-policy validation compared 7,190 actions over ten games with zero mismatches and zero failures. Nineteen focused tests passed.

### Closed capacity and portfolio arms

Further fixed-cap changes did not improve the selected policy. Bridge sizes eight and twelve scored -$2,312 +/- $2,770 and -$2,867 +/- $1,218 against size ten. Work budget 87 scored -$1,487 +/- $1,540. Budget 93 first screened at +$2,173 +/- $1,220, then confirmed at only +$251 +/- $630. Budget 96 scored +$2,036 +/- $2,377. Release plant caps 54 and 60 scored +$186 +/- $1,608 and -$1,501 +/- $2,020. The fourth quadrant alone scored -$3,136 +/- $1,088, and the coordinated fourth-quadrant cap and labour arm scored -$2,832 +/- $1,807.

Opening-only wheat fertilizer scored -$2,200 +/- $1,141. A 0.60 goose realization changed no paired result because cow and sheep margins still ranked higher. Holding herd growth for earlier second-quadrant land scored -$2,311 +/- $2,357 and did not recover either public loss. CARE values, route-owner bias, depot timing, depot capacity, distance price, underfoot value and sheep realization were also neutral or negative.

### Exact late wheat pickup reservation

The product-level pickup metric found 160 and 171 failed pickup actions in the two newest public losses. Multiple units requested the same shed stock in one turn. Earlier requests consumed it, so later requests executed with zero units. Opponents lost one pickup action in each game.

The old full pickup budget was positive locally at **+$1,243 +/- $1,178**, but public score fell from $105,254 to $95,863 and wins fell from 12 of 14 to 11. It reduced both shed stock and carrier demand, so units left the shed before next-turn wheat arrived. Exact reservation without demand reduction was neutral locally at +$212 +/- $1,081. Fertilizer-only reservation scored -$65 +/- $929. Whole-season wheat-only reservation confirmed at **+$1,256 +/- $1,031**, but public score still fell to $100,816.

Starting exact wheat reservation on day 18 kept the opening unchanged. It screened at **+$752 +/- $401**, confirmed on 20 fresh pairs at **+$672 +/- $648**, and held on 40 final fresh pairs at **+$491 +/- $399** with no failures. The recent public gate stayed at 12 wins from 14. Mean score was $104,007 against $105,254 for the control, and mean match margin changed by only -$202. In the two traced losses, failed wheat pickups fell from 105 to 46 and from 136 to 55.

Adversarial review found that depot delivery could replace a pickup after its wheat was reserved, including a delivery assignment retained from an earlier hour. The final policy releases any prior delivery assignment and protects the pickup from replacement. Its focused 20-pair regression scored **+$422 +/- $328**. Regression tests cover both same-hour and retained-delivery conflicts.

The selected source is `agents_1.0.x/round50_6_exact_pickup`. It applies only when the configured target is at least 75 tiles. The 50-tile gate compared 4,314 actions with zero mismatches. Exact selected-policy validation compared 7,190 actions with zero mismatches and zero failures. Decision p99 was 5.00 ms. It is the next candidate, not a release.

## Round 51 late supply reservation

Status: selected `round51_1_late_supply` as the next candidate. It is not a release.

The two public losses still used 52% to 53% movement against 44% to 48% for the winners. The winners planted 83 to 86 more crops and used 175 to 300 fewer pickup actions. They collected the same amount of fertilizer, so fertilizer collection was not the source of the route gap.

Three smaller melon portfolios lost $356 to $1,913 in ten-pair screens. Disabling either the economic scheduler or daily routes also lost. Making the daily route the final selector cut movement from 52.3% to 47.1%, raised work from 33.5% to 34.7% and reduced missed water from 10.7% to 3.0%. It still lost $1,748 in the first screen because feed and care misses rose. Restricting this override by priority or task family also lost. The current daily route cannot replace economic selection safely.

The remaining pickup metric showed about 50 failed fertilizer pickups per public game. Exact fertilizer reservation over the whole season was previously neutral. Starting it with the selected wheat reservation on day 18 passed at **+$857 +/- $762** on ten fresh pairs. It held at +$458 +/- $467 on twenty fresh pairs and passed the final forty-pair gate at **+$437 +/- $359**, with 51 wins in 80 games and no failures.

The fourteen public replay opponents stayed at twelve wins. Mean score rose from $104,007 to $104,957. Match margin rose by $302 against the wheat-only candidate and by $100 against `round50_2_bridge_routes`.

The selected source is `agents_1.0.x/round51_1_late_supply`. It reserves both wheat and fertilizer from day 18. Earlier policy, land, assets and routing are unchanged. Exact selected-policy validation compared 7,190 actions with zero mismatches and zero failures. The 50-tile gate compared 4,314 actions with zero mismatches. Decision p99 was 7.52 ms.

## Round 52 external policy search

Status: no new policy selected.

Submission 55747156 supplied 44 public games. The first 33 formed the development gate. The newest 11 formed a final recent gate. `round51_1_late_supply` won 28 of 33 development games, scored $99,675 and held a mean $23,872 lead. It won seven of 11 recent games, scored $89,359 and held a mean $616 lead.

Eight policy families failed the combined fresh-pair and public-replay gates.

| Policy | Fresh paired result | External result |
|:---|---:|:---|
| Two-cohort safe water | -$363 +/- $2,049 | Rejected before final gate |
| Safe-water route ownership | +$918 +/- $948 | 29/33 wins, score $97,860 |
| Exact global assignment | -$3,011 +/- $1,459 | Rejected before final gate |
| Late wheat target 10 | -$2,134 in the local screen | 29/33 wins, score $98,265 |
| Urgent water value 1,100 | -$113 in confirmation | 28/33 wins, score $99,873 but lower match-margin lift |
| Stable feed routes | -$36 to -$2,136 across carrier counts | Rejected before final gate |
| One demand-gated goose | +$317 in the first screen | 27/33 wins, score $93,117 |
| Harvest-aware depot capacity, factor 0.50 | +$1,512 +/- $709 | 27/33 development wins and 7/11 recent wins; scores $98,287 and $87,909 |

The harvest-aware depot arm removed the measured 11-unit shed discard in public game 98763999. Its score in that game still fell from $114,679 to $98,399. A smaller 0.25 forecast scored +$488 +/- $626 on 20 fresh pairs, but its development score was $99,562 and its recent score was $89,056. Both were below the selected policy.

An opponent-conditioned catch-up arm raised the plant cap only when the opponent led by ten or 15 productive assets. It was action-identical in mirror games. Public development scores were $97,690 for cap 54 and deficit 10, $98,486 for cap 54 and deficit 15, and $99,245 for cap 60 and deficit 15. The selected policy scored $99,675. The catch-up arms changed shared prices and recovered some match margin, but reduced our farm value.

The closed changes reduced one measured loss at a time but moved work or stock away from another profitable use. Lower movement alone did not pay. Lower discard alone did not pay. More plants alone did not pay. The public gate prevented positive mirror noise from becoming a release.

Keep `round51_1_late_supply` as the selected candidate. The next large experiment needs a joint opponent model, market forecast and day-level task budget. It must predict our score and match margin before it changes the crop or animal portfolio.

## Round 53 opponent-aware policy portfolio

Status: selected `round53_2_market_profile` as the next candidate. It is not a release.

Seven complete policy generations were replayed against the same 44 public opponents. `round51_1_late_supply` was the best single policy with 35 wins and a $97,096 mean score. The per-game match-margin oracle won 38 games, raised mean own score by $3,606 and raised mean match margin by $4,636. The older policies needed different opening actions. A day-3 switch to the 1.19.0 daily-route policy kept 28 of 33 development wins but reduced mean score by $6,002. It also reduced the newest gate from seven wins to six.

The next portfolio used five Round 51 variants with the same opening. They changed only water routing, urgent-water value, late wheat, feed distribution or depot capacity. The best single profile set urgent-water value to 1,100. Across all 44 games it kept 35 wins, raised own score by $788 and raised match margin by $547. The same-opening match-margin oracle won 40 games and raised mean margin by $7,145.

A one-level selector was trained on the first 33 games. At day 1, an opponent with at most $48 selects urgent-water value 1,100. A richer opponent keeps urgent-water value 1,300 and enables a water-route owner bonus of 600 from day 9 only while our cash trails by at least $500. The rule uses only the visible opponent farm state. The selection remains fixed for the episode.

| Gate | Candidate | Round 51 | Change |
|:---|---:|---:|---:|
| Development wins | 30/33 | 28/33 | +2 |
| Development score | $100,114 | $99,675 | +$439 |
| Development match margin | $25,872 | $23,872 | +$2,000 |
| Newest wins | 7/11 | 7/11 | 0 |
| Newest score | $91,733 | $89,359 | +$2,374 |
| Newest match margin | $1,875 | $616 | +$1,259 |

The first fresh screen scored +$170 +/- $351 on 20 paired seeds. The confirmation used 100 new paired seeds `5300040..5300139`. It won 97 of 200 games with ten ties and scored **+$186 +/- $181**, with no failures. The lower 95% bound was $5. A 40-pair 50-tile regression scored $0 +/- $0.

The five-pair regression pool won 208 of 210 games and was positive against all 21 opponents. It scored +$7,962 +/- $5,943 against the configured local champion. Timing validation measured 14,380 decisions. Candidate p99 was 24.09 ms and the CPU ratio against Round 51 was 0.97.

## Round 54 live release and current ladder failures

Status: released and submitted as 1.24.0. Submission 55942705 completed validation without an error.

The 20 newest 1.23.0 public games had five wins, a $79,128 mean score and a -$14,213 mean match margin. Winning opponents averaged $98,629. They bought their first extra quadrant before day 9. Version 1.23.0 still had 25 tiles on day 9, while winning opponents averaged 52 tiles and 47 productive assets.

The largest full-game gaps were productive occupancy at 74.5% against 87.0%, work at 32.2% against 38.3%, and productive assets on day 15 at 62.1 against 69.8. Version 1.23.0 requested 501 pickups per game against 214 for winning opponents. Its failed requests included 102 wheat and 39 fertilizer pickups per game. Winning opponents also finished more feed, care, harvest and plant work while skipping more safe watering.

Version 1.24.0 was run against the same seeds, seats and recorded opponent actions. It won 11 of 20 games, scored $94,106 and held a +$2,243 mean margin. Relative to the real 1.23.0 results, own score rose by $14,977 and match margin rose by $16,456. No game failed. The nine remaining losses all trailed by at least ten productive assets on day 9. Their mean day-9 gap was 24.2 assets.

Two large alternatives were rejected. The full fixed top-player calendar won nine games and scored $81,536. A top-player opening followed by the current planner won ten and scored $88,514. Both changed shared prices in the wrong direction. Whole-season exact pickup reservation raised own score by $572 but reduced wins from eleven to nine. Removing wasted work can also help the opponent through the shared market.

The first 12 real 1.24.0 public games produced seven wins, a $84,143 mean score and a +$10,809 mean margin. The displayed rating reached 993.8 before it settled at 907.3, still above 844.6 for 1.23.0. The newest four games added one win and three losses, with a $74,527 mean score and a -$1,464 mean margin.

The second loss confirms the remaining scale gap. The opponent bought all four quadrants by day 12, reached 90 productive assets and 18 animals, and scored $97,771. Version 1.24.0 held 75 tiles, peaked at 60 productive assets and carried 14 animals. The opponent completed 37.6% work with 49.8% movement and 251 pickups. Version 1.24.0 completed 33.8% work with 52.3% movement and 395 pickups. The opponent accepted 98 crop deaths but protected animal service, with 2.2% missed feed and 2.7% missed care. This is a different economic policy, not a small routing correction.

The next three losses show the same policy gap without a fourth quadrant. Their winners used 75 tiles but held about 73 productive assets on days 12 to 18, against 54 to 64 for 1.24.0. They completed 38.6% work with 44.3% movement and only 142 pickups per game. Version 1.24.0 completed 33.5% work with 52.8% movement and 405 pickups. The winners planted 181 times against 120, harvested 366 times against 329, and intentionally missed 38.4% of watering. The largest immediate target is therefore supply movement and selective watering, followed by a rolling asset admission plan that fills the released capacity.

The next large experiment must join three decisions in one rolling plan: early crop and animal investment, land timing, and the daily supply route. It must score both our cash and the opponent's price response. A fixed crop calendar, static asset cap, or global pickup rule does not meet this requirement.

## Round 55 adaptive capacity profile

Status: accepted for local release 1.25.0.

The current public games confirmed that safe watering is the main work limit. A strict policy keeps urgent water and production-day water that gives a yield bonus. It skips other safe water. The saved work supports four more plants in the day-11 to day-13 compounding group.

The global policy was not safe. It raised own score by $10,284 on the newest 12 public replay opponents. It then scored -$720 +/- $853 on 20 fresh paired seeds. Fertilizer pickup batches, fast-opponent asset rules and hard task bundles also failed. These paths are not in the selected source.

A day-3 opponent profile separated the public policy groups. The selected rule activates strict water and 16 extra plant slots only when visible opponent cash is at most $213.50. It keeps the 1.24.0 policy for a richer opponent. The rule is active only when the configured target is at least 75 tiles.

| Gate | Candidate | 1.24.0 | Change |
|:---|---:|---:|---:|
| Older 20 public wins | 11 | 11 | 0 |
| Older 20 public score | $93,763 | $94,106 | -$343 |
| Older 20 match margin | $5,595 | $2,243 | +$3,352 |
| Newest 12 public wins | 7 | 7 | 0 |
| Newest 12 public score | $95,569 | $84,143 | +$11,426 |
| Newest 12 match margin | $22,658 | $10,809 | +$11,849 |
| All 32 public wins | 18 | 18 | 0 |
| All 32 public score | $94,440 | $90,370 | +$4,071 |
| All 32 match margin | $11,993 | $5,455 | +$6,538 |

Twenty fresh mirror pairs scored $0 +/- $0 because the selector kept the control policy. A ten-pair 50-tile gate also scored $0 +/- $0. The 21-opponent regression pool kept 409 wins in 420 games and raised mean own score by $318 per opponent. No game failed.

The selected source contains only the day-3 profile, selective water rule and conditional four-plant increase. The final source reproduced every score from the tested profile before rejected experiment paths were removed. Seven focused tests pass.

The release source is `agents_1.0.x/v1_25_0_adaptive_capacity`. Archive and single-file validation each compared 14,380 actions with no mismatch or failure. Decision p99 was below 19 ms. The full suite passed 450 tests. The single-file SHA-256 is `fe8b0f27f8ee6776962424d3324e355340ed87420fdc8559028e464e3030555f`. The archive SHA-256 is `f80f8562dc9f3cc7e8d087eba6dd127955933c114eb7b86e79e81e05f7c27782`. Kaggle submission 55945804 completed validation with an initial rating of 600.0.
