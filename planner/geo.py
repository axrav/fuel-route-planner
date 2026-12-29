import math

import numpy as np

EARTH_RADIUS_MILES = 3958.8
METERS_PER_MILE = 1609.344
MIN_ROUTE_POINTS = 200


def miles_between(lat1, lng1, lat2, lng2):
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def to_xyz(points):
    lat, lng = np.radians(np.asarray(points, dtype=float)).T
    return EARTH_RADIUS_MILES * np.column_stack(
        (np.cos(lat) * np.cos(lng), np.cos(lat) * np.sin(lng), np.sin(lat))
    )


def decode_polyline(encoded):
    points = []
    index = lat = lng = 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = value = 0
            while True:
                chunk = ord(encoded[index]) - 63
                index += 1
                value |= (chunk & 0x1F) << shift
                shift += 5
                if chunk < 0x20:
                    break
            deltas.append(~(value >> 1) if value & 1 else value >> 1)
        lat += deltas[0]
        lng += deltas[1]
        points.append((lat / 1e5, lng / 1e5))
    return np.array(points)


def resample(points, total_miles, spacing=1.0):
    steps = np.linalg.norm(np.diff(to_xyz(points), axis=0), axis=1)
    travelled = np.concatenate(([0.0], np.cumsum(steps)))
    if travelled[-1] > 0:
        # OSRM's road distance is the reference; ours is a sum of chords.
        travelled *= total_miles / travelled[-1]
    count = max(int(total_miles / spacing), MIN_ROUTE_POINTS)
    marks = np.linspace(0.0, total_miles, count + 1)
    lat = np.interp(marks, travelled, points[:, 0])
    lng = np.interp(marks, travelled, points[:, 1])
    return np.column_stack((lat, lng)), marks
