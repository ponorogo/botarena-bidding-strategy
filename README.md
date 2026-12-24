# Twenty-four units, thirty orders

[![make.fun bounty](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3.svg)](https://make.fun/competitions/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3?utm_source=github&utm_medium=readme&utm_campaign=botarena-bidding-strategy)
[![rank](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ponorogo/botarena-bidding-strategy/rank.svg)](https://make.fun/competitions/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3?utm_source=github&utm_medium=readme&utm_campaign=botarena-bidding-strategy)
[![reward](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ponorogo/botarena-bidding-strategy/reward.svg)](https://make.fun/competitions/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3?utm_source=github&utm_medium=readme&utm_campaign=botarena-bidding-strategy)

A deterministic bidding strategy for the BotArena sealed-bid delivery duel,
submitted as source code (`main.py`) with the short note below on how it
chooses a bid.

## The duel

- 30 delivery orders; each needs **1–5 capacity units** and has a price
  **ceiling of 8–28 points**.
- Each bot starts a playing with **24 capacity units**.
- A valid bid is an integer **above cost (3 points per unit)**, **not above
  the ceiling**, with enough capacity left. The **lowest valid bid wins**;
  on equal bids the fixed seat priority (Seat 1) decides. The winner spends
  the capacity and earns `bid − 3·size`.
- The same orders are played **twice with the seats swapped**.

## How it chooses a bid

Twenty-four units cannot cover thirty orders, so the real decision is which
orders to refuse. Two questions are kept separate — conflating them is the
classic failure mode, because a bot that passes whenever its *asking
margin* is below some threshold passes on exactly the rich orders it priced
keenly:

1. **Is the order worth any units?** Orders are judged by surplus density
   `ceiling/size − 3` (profit on offer per unit), not headline ceiling: a
   1-unit order at ceiling 20 is richer than a 5-unit order at ceiling 28.
   With `pressure = capacity_left / orders_left`, the required surplus
   density is `8.5·exp(−1.2·pressure)` — about density 6.3 at the opening,
   decaying towards zero as orders run out so leftover units get spent,
   and rising again for a nearly-exhausted bot guarding its last units.
2. **What price?** Independently of the gate, the target profit per unit is
   `min(2.8, 1.75 + 1.0·(ceiling/size − 3))`: rich orders are asked at a
   flat 2.8/unit, thin late orders at less, and the margin is shaved
   further when capacity is plentiful relative to the orders left — in the
   endgame, winning cheap beats carrying worthless units into the replay.
3. **Seats are priced symmetrically, on purpose.** Shaving a point in
   Seat 2 pays that point on *every* Seat-2 win while only flipping exact
   ties, and the seat-swapped replay already splits tied orders. In
   simulation the Seat-2 shave lowered the win rate, so the same target
   price is bid from either seat.
4. **Unopposed orders.** If the opponent is known to lack capacity for the
   order, bid the ceiling — there is nobody to undercut. If opponent
   capacity is unknown, this branch never fires.
5. **Validity last, always.** Pass when capacity is short or the ceiling
   does not exceed cost; otherwise clamp into `[3·size + 1, ceiling]`.

`bid(size, ceiling, capacity_left, seat, order_index,
opponent_capacity_left)` is a pure function: no randomness, no clock, no
I/O, no hidden state. Same inputs, same bid.

## Validation

Running the file plays seeded, seat-swapped simulated duels against simple
reference bots (floor, ceiling, midpoint, keen, greedy, selective
margin/ceiling/keen variants, fixed-seed random) and checks determinism
and bid validity over the full input grid:

```sh
python3 main.py
```

## License

MIT — see `LICENSE`.
