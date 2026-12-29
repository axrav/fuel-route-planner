import csv
from collections import defaultdict
from decimal import Decimal
from functools import cache
from statistics import mean

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from planner import places
from planner.constants import US_STATES
from planner.models import FuelStation, Place

PRICE_PRECISION = Decimal("0.0001")


class Command(BaseCommand):
    help = "Load fuel stations from the price list and place each at its city."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=settings.FUEL_PRICES_FILE)

    def handle(self, *args, **options):
        if not Place.objects.exists():
            raise CommandError(
                "No places loaded yet. Run `manage.py load_places` first."
            )

        with open(options["path"], newline="", encoding="utf-8-sig") as source:
            rows = [
                {field: value.strip() for field, value in row.items()}
                for row in csv.DictReader(source)
            ]

        listings = defaultdict(list)
        for row in rows:
            if row["State"] in US_STATES:
                listings[row["OPIS Truckstop ID"]].append(row)
        outside_us = len(rows) - sum(len(group) for group in listings.values())

        locate = cache(places.find)
        stations = []
        unplaced = set()
        for opis_id, group in listings.items():
            first = group[0]
            place = locate(first["City"], first["State"])
            if place is None:
                unplaced.add(f"{first['City']}, {first['State']}")
                continue
            # Repeated listings carry no date, so no single price can be called current.
            price = mean(Decimal(row["Retail Price"]) for row in group)
            stations.append(
                FuelStation(
                    opis_id=int(opis_id),
                    name=first["Truckstop Name"],
                    address=first["Address"],
                    city=first["City"],
                    state=first["State"],
                    rack_id=int(first["Rack ID"]),
                    price=price.quantize(PRICE_PRECISION),
                    latitude=place.latitude,
                    longitude=place.longitude,
                )
            )

        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(stations, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(stations):,} stations from {len(rows):,} rows."
            )
        )
        self.stdout.write(f"  {outside_us:,} rows outside the US skipped")
        if unplaced:
            skipped = len(listings) - len(stations)
            self.stdout.write(
                f"  {skipped:,} stations skipped, city could not be placed: "
                + "; ".join(sorted(unplaced))
            )
