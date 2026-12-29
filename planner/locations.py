import hashlib
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from . import places, upstream
from .constants import STATE_CODES, USA_BOUNDS
from .exceptions import LocationNotFound

COORDINATES = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class Location:
    name: str
    lat: float
    lng: float


def resolve(query):
    match = COORDINATES.match(query)
    if match:
        location = Location(query.strip(), float(match[1]), float(match[2]))
    else:
        location = _from_places(query) or _from_geocoder(query)
    if location is None:
        raise LocationNotFound(f'Could not find "{query}" in the USA.')
    south, west, north, east = USA_BOUNDS
    if not (south <= location.lat <= north and west <= location.lng <= east):
        raise LocationNotFound(f'"{query}" is outside the USA.')
    return location


def _from_places(query):
    city, _, region = query.rpartition(",")
    state = STATE_CODES.get(region.strip().lower())
    if not state or not city.strip():
        return None
    place = places.find(city, state)
    return place and Location(str(place), place.latitude, place.longitude)


def _from_geocoder(query):
    text = " ".join(query.lower().split())
    key = "geocode:" + hashlib.sha1(text.encode()).hexdigest()
    found = cache.get_or_set(
        key, lambda: upstream.geocode(query), settings.UPSTREAM_CACHE_SECONDS
    )
    return found and Location(*found)
