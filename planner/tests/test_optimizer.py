import random

from django.test import SimpleTestCase

from planner.exceptions import NoFuelPlan
from planner.optimizer import _search, plan_fills

TANK = 500
MPG = 10


def plan(miles, prices, trip, stop_cost=0.0):
    return plan_fills(
        miles, prices, trip, tank_miles=TANK, mpg=MPG, stop_cost=stop_cost
    )


def pairs(fills):
    return [(fill.station, fill.gallons) for fill in fills]


def fuel_cost(fills, prices):
    return sum(fill.gallons * prices[fill.station] for fill in fills)


def textbook_cost(miles, prices, trip):
    if miles[0] > 0:
        return None
    points = list(zip(miles, prices)) + [(trip, -1.0)]
    fuel = spent = 0.0
    for i, (mile, price) in enumerate(points[:-1]):
        next_cheaper = next(m for m, p in points[i + 1 :] if p < price)
        wanted = min(next_cheaper - mile, TANK)
        if wanted > fuel:
            spent += (wanted - fuel) * price / MPG
            fuel = wanted
        fuel -= points[i + 1][0] - mile
        if fuel < -1e-9:
            return None
    return spent


def random_trip(rng):
    trip = rng.uniform(50, 2500)
    count = rng.randint(0, 14)
    miles = sorted({0.0, *(round(rng.uniform(1, trip - 1), 1) for _ in range(count))})
    prices = [round(rng.uniform(2.5, 4.5), 3) for _ in miles]
    return miles, prices, trip


class PlanFillsTests(SimpleTestCase):
    def test_one_station_at_the_start_covers_a_short_trip(self):
        self.assertEqual(pairs(plan([0], [3.0], 200)), [(0, 20.0)])

    def test_buys_just_enough_to_reach_cheaper_fuel(self):
        self.assertEqual(pairs(plan([0, 100], [4.0, 3.0], 400)), [(0, 10.0), (1, 30.0)])

    def test_fills_the_tank_before_pricier_fuel(self):
        self.assertEqual(pairs(plan([0, 400], [3.0, 4.0], 700)), [(0, 50.0), (1, 20.0)])

    def test_stop_cost_drops_a_stop_that_saves_less_than_it_costs(self):
        miles, prices = [0, 100], [3.00, 2.99]
        self.assertEqual(len(plan(miles, prices, 400)), 2)
        self.assertEqual(len(plan(miles, prices, 400, stop_cost=5.0)), 1)

    def test_gap_wider_than_the_tank_is_rejected(self):
        with self.assertRaises(NoFuelPlan):
            plan([0, 600], [3.0, 3.0], 900)

    def test_needs_fuel_at_the_start(self):
        with self.assertRaises(NoFuelPlan):
            plan([50], [3.0], 100)

    def test_falls_back_to_every_station_when_the_shortlist_leaves_a_gap(self):
        # 476 is the cheapest in its stretch, but only 499 can reach the station at 990.
        fills = plan([0, 476, 499, 990], [3.5, 3.0, 4.0, 3.0], 1200)
        self.assertIn(2, [fill.station for fill in fills])

    def test_free_stops_match_the_textbook_greedy(self):
        rng = random.Random(7)
        for _ in range(300):
            miles, prices, trip = random_trip(rng)
            expected = textbook_cost(miles, prices, trip)
            fills = _search(miles, prices, trip, TANK, MPG, 0.0)
            if expected is None:
                self.assertIsNone(fills)
            else:
                self.assertAlmostEqual(fuel_cost(fills, prices), expected, places=6)

    def test_plans_never_run_dry_or_overfill(self):
        rng = random.Random(11)
        for _ in range(300):
            miles, prices, trip = random_trip(rng)
            try:
                fills = plan(miles, prices, trip, stop_cost=5.0)
            except NoFuelPlan:
                continue
            fuel, position = 0.0, 0.0
            for fill in fills:
                fuel -= miles[fill.station] - position
                position = miles[fill.station]
                self.assertGreaterEqual(fuel, -1e-6)
                self.assertGreater(fill.gallons, 0)
                fuel += fill.gallons * MPG
                self.assertLessEqual(fuel, TANK + 1e-6)
            self.assertAlmostEqual(fuel, trip - position, places=6)
