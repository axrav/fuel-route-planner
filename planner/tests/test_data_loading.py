import tempfile
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from planner.management.commands.load_places import (
    CENSUS,
    GEONAMES_ALTERNATE,
    GEONAMES_NAME,
    Candidate,
    pick,
)
from planner.models import FuelStation, Place
from planner.places import normalize

PRICES = """OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price
7,WOODSHED OF BIG CABIN,"I-44, EXIT 283 & US-69",Big Cabin                  ,OK,307,3.00
7,WOODSHED,"I-44, EXIT 283 & US-69",Big Cabin,OK,307,3.10
9,FLYING J CARDLOCK #829,HWY 3,Creston,BC,50,5.15
11,NOWHERE FUEL,US-1,Atlantis,FL,10,3.50
"""


class NormalizeTests(SimpleTestCase):
    def test_spelling_variants_share_a_key(self):
        for a, b in [
            ("St. Louis", "Saint Louis"),
            ("Winston-Salem", "Winston Salem"),
            ("S Coffeyville", "South Coffeyville"),
            ("La Cañada Flintridge", "La Canada Flintridge"),
            ("Coeur d'Alene", "COEUR D ALENE"),
        ]:
            self.assertEqual(normalize(a), normalize(b))


class PickTests(SimpleTestCase):
    def test_census_beats_a_bigger_geonames_entry(self):
        census = Candidate(CENSUS, 0, 38.38, -88.37, "Fairfield")
        geonames = Candidate(GEONAMES_NAME, 5255, 42.22, -88.06, "Fairfield")
        self.assertEqual(pick([geonames, census]), census)

    def test_population_settles_two_census_places(self):
        city = Candidate(CENSUS, 0, 32.76, -96.58, "Mesquite")
        hamlet = Candidate(CENSUS, 0, 26.40, -98.98, "Mesquite")
        hint = Candidate(GEONAMES_NAME, 150108, 32.77, -96.60, "Mesquite")
        self.assertEqual(pick([hamlet, city, hint]), city)

    def test_places_nothing_can_separate_are_left_out(self):
        north = Candidate(GEONAMES_NAME, 0, 36.0, -86.0, "Cedar Grove")
        south = Candidate(GEONAMES_NAME, 0, 35.0, -88.5, "Cedar Grove")
        self.assertIsNone(pick([north, south]))

    def test_alternate_names_rank_last(self):
        named = Candidate(GEONAMES_NAME, 900, 40.0, -90.0, "Troy")
        alias = Candidate(GEONAMES_ALTERNATE, 90000, 41.0, -88.0, "Shorewood")
        self.assertEqual(pick([alias, named]), named)


class LoadFuelPricesTests(TestCase):
    def load(self):
        out = StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prices.csv"
            path.write_text(PRICES)
            call_command("load_fuel_prices", path, stdout=out)
        return out.getvalue()

    def test_requires_places(self):
        with self.assertRaises(CommandError):
            self.load()

    def test_cleans_and_places_stations(self):
        Place.objects.create(
            key="bigcabin",
            state="OK",
            name="Big Cabin",
            latitude=36.54,
            longitude=-95.22,
        )
        output = self.load()

        station = FuelStation.objects.get()
        self.assertEqual(station.opis_id, 7)
        self.assertEqual(station.name, "WOODSHED OF BIG CABIN")
        self.assertEqual(station.city, "Big Cabin")
        self.assertEqual(station.price, Decimal("3.0500"))
        self.assertEqual((station.latitude, station.longitude), (36.54, -95.22))
        self.assertIn("1 rows outside the US", output)
        self.assertIn("Atlantis, FL", output)

    def test_reloading_replaces_rather_than_duplicates(self):
        Place.objects.create(
            key="bigcabin",
            state="OK",
            name="Big Cabin",
            latitude=36.54,
            longitude=-95.22,
        )
        self.load()
        self.load()
        self.assertEqual(FuelStation.objects.count(), 1)
