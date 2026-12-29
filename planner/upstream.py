from dataclasses import dataclass

import numpy as np
import requests
from django.conf import settings

from .exceptions import RouteNotFound, UpstreamUnavailable
from .geo import METERS_PER_MILE, decode_polyline

# One session so repeat calls reuse the TLS connection.
session = requests.Session()
session.headers["User-Agent"] = settings.UPSTREAM_USER_AGENT


@dataclass(frozen=True)
class Route:
    points: np.ndarray
    miles: float
    hours: float


def _get(url, params):
    try:
        response = session.get(url, params=params, timeout=settings.UPSTREAM_TIMEOUT)
        body = response.json()
    except (requests.RequestException, ValueError) as error:
        raise UpstreamUnavailable() from error
    return response.status_code, body


def fetch_route(start, finish):
    url = (
        f"{settings.OSRM_URL}/route/v1/driving/"
        f"{start.lng},{start.lat};{finish.lng},{finish.lat}"
    )
    _, body = _get(url, {"overview": "full", "geometries": "polyline"})
    code = body.get("code") if isinstance(body, dict) else None
    if code in ("NoRoute", "NoSegment"):
        raise RouteNotFound()
    if code != "Ok":
        raise UpstreamUnavailable()
    route = body["routes"][0]
    return Route(
        points=decode_polyline(route["geometry"]),
        miles=route["distance"] / METERS_PER_MILE,
        hours=route["duration"] / 3600,
    )


def geocode(query):
    status_code, body = _get(
        f"{settings.NOMINATIM_URL}/search",
        {"q": query, "countrycodes": "us", "format": "jsonv2", "limit": 1},
    )
    if status_code != 200 or not isinstance(body, list):
        raise UpstreamUnavailable()
    if not body:
        return None
    return body[0]["display_name"], float(body[0]["lat"]), float(body[0]["lon"])
