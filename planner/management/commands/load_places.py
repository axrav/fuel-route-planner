import csv
import gzip
from collections import defaultdict, namedtuple

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from planner.constants import US_STATES
from planner.geo import miles_between
from planner.models import Place
from planner.places import normalize

CENSUS, GEONAMES_NAME, GEONAMES_ALTERNATE = range(3)

# Same-named candidates closer than this are treated as one place.
SAME_PLACE_MILES = 20

Candidate = namedtuple("Candidate", "rank population latitude longitude name")


def near(a, b):
    distance = miles_between(a.latitude, a.longitude, b.latitude, b.longitude)
    return distance <= SAME_PLACE_MILES


def pick(candidates):
    candidates.sort(key=lambda c: (c.rank, -c.population))
    first = candidates[0]
    tied = [
        c
        for c in candidates
        if (c.rank, c.population) == (first.rank, first.population)
    ]
    if all(near(first, other) for other in tied):
        return first
    # Same name, different places: the most populous lower-ranked entry decides.
    for candidate in candidates[len(tied) :]:
        if candidate.population:
            match = next((c for c in tied if near(c, candidate)), None)
            if match:
                return match
    return None


class Command(BaseCommand):
    help = "Load US place coordinates used to locate fuel stations and trip endpoints."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=settings.PLACES_FILE)

    def handle(self, *args, **options):
        candidates = defaultdict(list)
        with gzip.open(options["path"], "rt", encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source, delimiter="\t"):
                if row["state"] not in US_STATES:
                    continue
                rank = CENSUS if row["source"] == "census" else GEONAMES_NAME
                ranks = {normalize(row["name"]): rank}
                for alternate in row["alternate_names"].split(","):
                    ranks.setdefault(normalize(alternate), GEONAMES_ALTERNATE)
                ranks.pop("", None)
                for key, rank in ranks.items():
                    candidates[key, row["state"]].append(
                        Candidate(
                            rank,
                            int(row["population"] or 0),
                            float(row["latitude"]),
                            float(row["longitude"]),
                            row["name"],
                        )
                    )

        places = []
        for (key, state), same_name in candidates.items():
            chosen = pick(same_name)
            if chosen:
                places.append(
                    Place(
                        key=key,
                        state=state,
                        name=chosen.name,
                        latitude=chosen.latitude,
                        longitude=chosen.longitude,
                    )
                )

        with transaction.atomic():
            Place.objects.all().delete()
            Place.objects.bulk_create(places, batch_size=5000)

        ambiguous = len(candidates) - len(places)
        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(places):,} place names; {ambiguous:,} left out because "
                "several places share the name and nothing tells them apart."
            )
        )
