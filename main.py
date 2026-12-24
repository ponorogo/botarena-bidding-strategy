#!/usr/bin/env python3
"""Twenty-four units, thirty orders: a BotArena bidding strategy.

Rules implemented (exactly as briefed)
---------------------------------------
* A duel has 30 delivery orders; each order needs 1-5 capacity units and has
  a price ceiling of 8-28 points.
* Each bot starts a playing with 24 capacity units.
* A valid bid is an integer strictly above cost (3 points per capacity
  unit), not above the ceiling, and the bot must have enough capacity left.
* The lowest valid bid wins the order; on equal bids the fixed seat
  priority (Seat 1) decides.  The winner spends the capacity and earns
  ``bid - 3 * size``.
* The same 30 orders are played twice with the seats swapped.

How this strategy chooses a bid (the short note)
------------------------------------------------
Twenty-four units cannot cover thirty orders (at an average size of 3 the
orders demand ~90 units, and the two bots hold 48 between them), so the
real decision is which orders to refuse.  Two separate questions are kept
separate -- conflating them is the classic failure mode, because a bot
that passes whenever its *asking margin* is below some threshold ends up
passing on exactly the rich orders it priced keenly:

1.  Is the order worth any units?  (the pass gate, on order quality)
    An order is judged by its surplus density ``ceiling/size - 3`` --
    profit on offer per unit -- never by its headline ceiling: a 1-unit
    order at ceiling 20 is far richer than a 5-unit order at ceiling 28.
    The required surplus density depends on capacity pressure::

        pressure = capacity_left / orders_left_including_this_one
        required = 8.5 * exp(-1.2 * pressure)

    At the opening (24 units, 30 orders) an order needs density above
    ~6.3 points/unit to be worth bidding on.  As orders run out the
    requirement decays towards zero, so leftover units are spent rather
    than wasted; a bot that has already spent most of its capacity
    (low pressure) raises the bar and keeps its last units for
    exceptional orders.
2.  What price?  (the asking margin, on competitiveness)
    Independently of the gate, the target profit per unit grows with
    surplus density but is capped::

        margin = min(2.8, 1.75 + 1.0 * (ceiling/size - 3))

    Rich orders are therefore asked at a flat 2.8/unit -- keen enough to
    beat margin-greedy opponents, high enough to bank real profit --
    while thin orders that only pass the gate late are asked less.
    When capacity is plentiful relative to the orders left, the margin
    is shaved further (0.65 per unit of pressure above 0.4, floor 0.2):
    in the endgame, winning an order at a small profit beats carrying
    worthless units into the replay.
3.  Seats are priced symmetrically, on purpose.  Seat 1 wins ties, and
    the obvious move is to shave a point in Seat 2 -- but that point is
    paid on *every* Seat-2 win while only flipping exact ties, and the
    seat-swapped replay already splits tied orders between the bots.
    In simulation against a broad opponent ensemble the unconditional
    Seat-2 shave (and every conditional variant tried) lowered the win
    rate, so the same target price is bid from either seat.  The
    ``seat`` argument is accepted and deliberately not priced.
4.  Unopposed orders.  If the opponent is known to lack the capacity for
    this order, there is nobody to undercut, so the bot bids the ceiling
    and banks the full surplus.  If opponent capacity is not known
    (``None``), this branch simply never fires.
5.  Validity is enforced last and always: pass if capacity is short or
    the ceiling does not exceed cost; otherwise clamp the integer bid
    into ``[3*size + 1, ceiling]``.

The strategy is a pure function of (size, ceiling, capacity left, seat,
order index, opponent capacity if known): no randomness, no clock, no I/O,
no hidden state.  The same inputs always produce the same bid.

Running this file plays seeded simulated duels (orders generated from
fixed seeds, seats swapped, as in the real duel) against a small ensemble
of simple reference bots written for validation, and prints the win rate.
The simulation is only a sanity check; the strategy itself never uses
randomness.
"""

from __future__ import annotations

import math
import random

COST_PER_UNIT = 3
START_CAPACITY = 24
ORDERS_PER_DUEL = 30

# Tuned constants (see module docstring).  Fixed numbers, not learned at
# runtime, so behaviour is fully deterministic and auditable.
_MARGIN_BASE = 1.75       # profit/unit asked on a break-even-density order
_MARGIN_SLOPE = 1.0       # extra profit/unit per point of surplus density
_MARGIN_CAP = 2.8         # never ask more than this profit per unit
_GATE_SCALE = 8.5         # required surplus density when capacity is scarce
_GATE_DECAY = 1.2         # how fast the gate relaxes as pressure eases
_ENDGAME_SHAVE = 0.65     # margin shaved per unit of excess pressure
_SHAVE_FROM = 0.4         # pressure above which the endgame shave applies
_MARGIN_FLOOR = 0.2       # margin never shaved below this


def bid(
    size: int,
    ceiling: int,
    capacity_left: int,
    seat: int = 1,
    order_index: int = 0,
    opponent_capacity_left: int | None = None,
) -> int | None:
    """Return the deterministic bid for one order, or None to pass.

    Parameters
    ----------
    size: capacity units the order needs (1-5).
    ceiling: maximum price the order pays (8-28).
    capacity_left: this bot's remaining capacity units.
    seat: 1 or 2; Seat 1 wins ties.  Accepted but deliberately not
        priced -- see point 3 of the module docstring.
    order_index: 0-based position of this order in the 30-order playing.
    opponent_capacity_left: opponent's remaining capacity, if known.
    """
    cost = COST_PER_UNIT * size

    # Hard validity gates: not enough capacity, or no profit exists at any
    # valid price (ceiling at or below cost).
    if size <= 0 or capacity_left < size or ceiling <= cost:
        return None

    # Nobody to undercut: take the full ceiling.
    if opponent_capacity_left is not None and opponent_capacity_left < size:
        return ceiling

    orders_left = max(1, ORDERS_PER_DUEL - order_index)
    pressure = capacity_left / orders_left
    density = ceiling / size

    # Pass gate on order quality only: keep the units if this order's
    # surplus per unit does not clear the bar set by capacity pressure.
    required = _GATE_SCALE * math.exp(-_GATE_DECAY * pressure)
    if density - COST_PER_UNIT < required:
        return None

    # Asking margin, priced independently of the gate.
    margin = min(_MARGIN_CAP, _MARGIN_BASE + _MARGIN_SLOPE * (density - COST_PER_UNIT))
    # Endgame: capacity that cannot be carried into the next playing is
    # worthless, so bid keener when units are plentiful vs. orders left.
    margin = max(margin - _ENDGAME_SHAVE * max(0.0, pressure - _SHAVE_FROM),
                 _MARGIN_FLOOR)

    price = int(round(cost + margin * size))
    return max(cost + 1, min(ceiling, price))


# ---------------------------------------------------------------------------
# Validation simulation (not part of the strategy): simple reference bots.
# ---------------------------------------------------------------------------

def _ref_floor(size, ceiling, capacity, seat, index, opp_capacity):
    return 3 * size + 1 if capacity >= size and ceiling > 3 * size else None


def _ref_ceiling(size, ceiling, capacity, seat, index, opp_capacity):
    return ceiling if capacity >= size and ceiling > 3 * size else None


def _ref_midpoint(size, ceiling, capacity, seat, index, opp_capacity):
    if capacity < size or ceiling <= 3 * size:
        return None
    return max(3 * size + 1, (3 * size + ceiling) // 2)


def _ref_keen(size, ceiling, capacity, seat, index, opp_capacity):
    if capacity < size or ceiling <= 3 * size:
        return None
    return max(3 * size + 1, round(3 * size + 0.25 * (ceiling - 3 * size)))


def _ref_greedy(size, ceiling, capacity, seat, index, opp_capacity):
    if capacity < size or ceiling <= 3 * size:
        return None
    return min(ceiling, round(3 * size + 0.75 * (ceiling - 3 * size)))


def _ref_margin_gate(size, ceiling, capacity, seat, index, opp_capacity):
    # Selective: only density >= 6, asks a fixed 3 points/unit profit.
    if capacity < size or ceiling / size < 6:
        return None
    if opp_capacity is not None and opp_capacity < size:
        return ceiling
    return min(ceiling, 6 * size)


def _ref_margin_keen(size, ceiling, capacity, seat, index, opp_capacity):
    # Selective and keen: only density >= 5, asks 2 points/unit profit.
    if capacity < size or ceiling / size < 5:
        return None
    if opp_capacity is not None and opp_capacity < size:
        return ceiling
    return min(ceiling, 5 * size)


def _ref_ceiling_selective(size, ceiling, capacity, seat, index, opp_capacity):
    # Only rich orders, but bids the full ceiling for them.
    if capacity < size or ceiling / size < 5.5:
        return None
    return ceiling


def _ref_keen_selective(size, ceiling, capacity, seat, index, opp_capacity):
    # Only density >= 6, asks 25% of the surplus.
    if capacity < size or ceiling / size < 6:
        return None
    if opp_capacity is not None and opp_capacity < size:
        return ceiling
    return max(3 * size + 1, round(3 * size + 0.25 * (ceiling - 3 * size)))


def _ref_random_fixed(seed):
    rng = random.Random(seed)

    def _bot(size, ceiling, capacity, seat, index, opp_capacity):
        if capacity < size or ceiling <= 3 * size:
            return None
        return rng.randint(3 * size + 1, ceiling)

    return _bot


def _play(orders, bot_a, bot_b):
    """One playing: bot_a in Seat 1, bot_b in Seat 2. Returns profits."""
    cap_a = cap_b = START_CAPACITY
    profit_a = profit_b = 0
    for index, (size, ceiling) in enumerate(orders):
        bid_a = bot_a(size, ceiling, cap_a, 1, index, cap_b)
        bid_b = bot_b(size, ceiling, cap_b, 2, index, cap_a)
        valid_a = bid_a is not None and 3 * size < bid_a <= ceiling and cap_a >= size
        valid_b = bid_b is not None and 3 * size < bid_b <= ceiling and cap_b >= size
        if valid_a and (not valid_b or bid_a <= bid_b):  # Seat 1 wins ties
            cap_a -= size
            profit_a += bid_a - 3 * size
        elif valid_b:
            cap_b -= size
            profit_b += bid_b - 3 * size
    return profit_a, profit_b


def _duel(orders, bot_a, bot_b):
    """Same orders twice, seats swapped; returns (profit_a, profit_b)."""
    first_a, first_b = _play(orders, bot_a, bot_b)
    second_b, second_a = _play(orders, bot_b, bot_a)
    return first_a + second_a, first_b + second_b


def simulate(duels_per_opponent: int = 500, seed_start: int = 20261224) -> None:
    references = {
        "floor (cost+1)": _ref_floor,
        "ceiling": _ref_ceiling,
        "midpoint": _ref_midpoint,
        "keen (25% surplus)": _ref_keen,
        "greedy (75% surplus)": _ref_greedy,
        "margin-gate (density>=6, +3/unit)": _ref_margin_gate,
        "margin-keen (density>=5, +2/unit)": _ref_margin_keen,
        "ceiling-selective (density>=5.5)": _ref_ceiling_selective,
        "keen-selective (density>=6, 25%)": _ref_keen_selective,
        "random-fixed": None,  # rebuilt per duel with a fixed seed
    }
    total_wins = total_draws = total_duels = 0
    print(f"Simulating {duels_per_opponent} seat-swapped duels per opponent "
          f"(order seeds {seed_start}..{seed_start + duels_per_opponent - 1})")
    for name, reference in references.items():
        wins = draws = margin = 0
        for i in range(duels_per_opponent):
            rng = random.Random(seed_start + i)
            orders = [(rng.randint(1, 5), rng.randint(8, 28))
                      for _ in range(ORDERS_PER_DUEL)]
            opponent = _ref_random_fixed(777000 + i) if reference is None else reference
            ours, theirs = _duel(orders, bid, opponent)
            wins += ours > theirs
            draws += ours == theirs
            margin += ours - theirs
        total_wins += wins
        total_draws += draws
        total_duels += duels_per_opponent
        print(f"  vs {name:36s} win {wins / duels_per_opponent:6.1%}  "
              f"draw {draws / duels_per_opponent:5.1%}  "
              f"avg margin {margin / duels_per_opponent:+7.1f}")
    print(f"Overall: win {total_wins / total_duels:.1%}  "
          f"draw {total_draws / total_duels:.1%}  "
          f"over {total_duels} duels")

    # Determinism / validity spot checks.
    assert bid(1, 28, 24, seat=1, order_index=0) == bid(1, 28, 24, seat=1, order_index=0)
    assert bid(1, 28, 24, seat=1, order_index=0) == bid(1, 28, 24, seat=2, order_index=0)
    assert bid(5, 8, 24) is None            # ceiling below cost: pass
    assert bid(5, 28, 4) is None            # not enough capacity: pass
    assert bid(2, 20, 24, opponent_capacity_left=1) == 20  # unopposed: ceiling
    for size in range(1, 6):
        for ceiling in range(8, 29):
            for capacity in (0, 1, 5, 12, 24):
                for seat in (1, 2):
                    for index in (0, 15, 29):
                        for opp in (None, 0, 4, 24):
                            value = bid(size, ceiling, capacity, seat, index, opp)
                            assert value is None or 3 * size < value <= ceiling
    print("Determinism and bid-validity checks passed.")


if __name__ == "__main__":
    simulate()
