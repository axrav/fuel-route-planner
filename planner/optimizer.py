from dataclasses import dataclass
from math import inf

from .exceptions import NoFuelPlan

# Only the cheapest station in each stretch of this length is searched.
SEGMENT_MILES = 25

EMPTY = -1


@dataclass(frozen=True)
class Fill:
    station: int
    gallons: float


def plan_fills(miles, prices, trip_miles, *, tank_miles, mpg, stop_cost):
    if trip_miles <= 0:
        return []
    shortlist = _cheapest_per_segment(miles, prices)
    fills = _search(
        [miles[i] for i in shortlist],
        [prices[i] for i in shortlist],
        trip_miles,
        tank_miles,
        mpg,
        stop_cost,
    )
    if fills is None and len(shortlist) < len(miles):
        # The shortlist can open a gap the tank cannot cross; the full list may not.
        shortlist = range(len(miles))
        fills = _search(miles, prices, trip_miles, tank_miles, mpg, stop_cost)
    if fills is None:
        raise NoFuelPlan()
    return [Fill(shortlist[fill.station], fill.gallons) for fill in fills]


def _cheapest_per_segment(miles, prices):
    cheapest = {}
    for i, mile in enumerate(miles):
        segment = -1 if mile == 0 else int(mile // SEGMENT_MILES)
        if segment not in cheapest or prices[i] < prices[cheapest[segment]]:
            cheapest[segment] = i
    return sorted(cheapest.values())


def _search(miles, prices, trip_miles, tank_miles, mpg, stop_cost):
    count = len(miles)
    # best[i][k]: cheapest way to stop at i, tank last filled at k (EMPTY: arrived dry)
    best = [{} for _ in range(count)]
    for i in range(count):
        if miles[i] > 0:
            break
        best[i][EMPTY] = (stop_cost, None, 0.0)

    cheapest, last, top_up = inf, None, 0.0
    for i in range(count):
        for k, (spent, _, _) in best[i].items():
            fuel = 0.0 if k == EMPTY else tank_miles - (miles[i] - miles[k])
            remaining = trip_miles - miles[i]
            if remaining <= tank_miles:
                buy = max(remaining - fuel, 0.0)
                total = spent + buy * prices[i] / mpg
                if total < cheapest:
                    cheapest, last, top_up = total, (i, k), buy
            for j in range(i + 1, count):
                leg = miles[j] - miles[i]
                if leg > tank_miles:
                    break
                # Fill up only if the next stop is pricier, else buy just enough.
                if prices[j] > prices[i]:
                    buy, arrive = tank_miles - fuel, i
                else:
                    buy, arrive = leg - fuel, EMPTY
                if leg == 0 or buy <= 0:
                    continue
                total = spent + buy * prices[i] / mpg + stop_cost
                if total < best[j].get(arrive, (inf,))[0]:
                    best[j][arrive] = (total, (i, k), buy)

    if last is None:
        return None
    fills = [Fill(last[0], top_up / mpg)]
    state = last
    while True:
        _, previous, bought = best[state[0]][state[1]]
        if previous is None:
            break
        fills.append(Fill(previous[0], bought / mpg))
        state = previous
    fills.reverse()
    return fills
