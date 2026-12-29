from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .exceptions import StationsNotLoaded
from .geo import to_xyz
from .models import FuelStation


@dataclass(frozen=True)
class Station:
    name: str
    address: str
    city: str
    state: str
    price: float
    latitude: float
    longitude: float


_loaded = None


def _load():
    global _loaded
    if _loaded is None:
        rows = FuelStation.objects.values(
            "name", "address", "city", "state", "price", "latitude", "longitude"
        )
        stations = [Station(**row | {"price": float(row["price"])}) for row in rows]
        if not stations:
            raise StationsNotLoaded()
        _loaded = stations, to_xyz([(s.latitude, s.longitude) for s in stations])
    return _loaded


def along_route(points, marks, max_detour):
    stations, positions = _load()
    distance, nearest = cKDTree(to_xyz(points)).query(
        positions, distance_upper_bound=max_detour
    )
    on_route = np.flatnonzero(np.isfinite(distance))
    found = [(float(marks[nearest[i]]), stations[i]) for i in on_route]
    return sorted(found, key=lambda hit: (hit[0], hit[1].price))
