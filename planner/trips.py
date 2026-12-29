from django.conf import settings
from django.core.cache import cache

from . import stations, upstream
from .exceptions import NoFuelPlan
from .geo import resample
from .optimizer import plan_fills


def plan_trip(start, finish):
    key = f"trip:{start.lat:.4f},{start.lng:.4f};{finish.lat:.4f},{finish.lng:.4f}"
    return cache.get_or_set(
        key, lambda: _plan(start, finish), settings.UPSTREAM_CACHE_SECONDS
    )


def _plan(start, finish):
    route = upstream.fetch_route(start, finish)
    points, marks = resample(route.points, route.miles)
    reach = settings.STATION_MAX_DETOUR_MILES
    tank = settings.VEHICLE_RANGE_MILES
    nearby = stations.along_route(points, marks, reach)
    if not nearby:
        raise NoFuelPlan(
            f"The price list has no fuel station within {reach} miles of this route."
        )

    # Tank starts empty: stations by the start, or else the first one, count as mile 0.
    departure = max(reach, nearby[0][0])
    miles = [0.0 if mile <= departure else mile for mile, _ in nearby]
    prices = [station.price for _, station in nearby]

    stretches = zip(miles, [*miles[1:], route.miles])
    gap, begins = max((end - begin, begin) for begin, end in stretches)
    if gap > tank:
        raise NoFuelPlan(
            f"The price list has no fuel station for {gap:.0f} miles of this route, "
            f"from mile {begins:.0f}. The vehicle's range is {tank} miles."
        )

    fills = plan_fills(
        miles,
        prices,
        route.miles,
        tank_miles=tank,
        mpg=settings.VEHICLE_MPG,
        stop_cost=settings.STOP_COST,
    )

    stops = []
    for fill in fills:
        mile, station = nearby[fill.station]
        stops.append(
            {
                "name": station.name,
                "address": station.address,
                "city": station.city,
                "state": station.state,
                "lat": station.latitude,
                "lng": station.longitude,
                "mile": round(mile),
                "price_per_gallon": round(station.price, 3),
                "gallons": round(fill.gallons, 2),
                "cost": round(fill.gallons * station.price, 2),
            }
        )

    return {
        "distance_miles": round(route.miles, 1),
        "duration_hours": round(route.hours, 1),
        "fuel_gallons": round(route.miles / settings.VEHICLE_MPG, 2),
        "fuel_cost": round(sum(stop["cost"] for stop in stops), 2),
        "stops": stops,
        "route": {
            "type": "LineString",
            "coordinates": [
                [round(lng, 5), round(lat, 5)] for lat, lng in points.tolist()
            ],
        },
    }
