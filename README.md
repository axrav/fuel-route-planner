# Fuel route planner

An API that takes a start and a finish in the USA and returns the driving route, where
to buy fuel along it for the lowest total cost, and what that fuel costs. The vehicle
has a 500-mile range and does 10 mpg. Prices come from the supplied truck stop list.

Django 6.1 and Django REST Framework. Routing is one call to the public OSRM server per
request, and none when the trip is already cached.

## Run it

With Docker, one command:

```
docker compose up --build
```

The image is built with the data already loaded. Without Docker, on Python 3.12 or
newer:

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_places         # city coordinates, about 10 seconds
python manage.py load_fuel_prices    # the price list in data/
python manage.py runserver
```

Either way, http://localhost:8000 is a small page with a form for start and finish
that calls the API and draws the route and stops on a map.
`postman/fuel-route.postman_collection.json` has ready-made API requests.

## API

```
GET /api/route/?start=Chicago, IL&finish=Dallas, TX
```

`start` and `finish` accept `City, ST`, `City, State` or `lat,lng`, all resolved
locally. Anything else (a street address, a landmark, a city with no state) falls back
to Nominatim, which is one extra call for each such string.

```json
{
  "start": {"name": "Chicago, IL", "lat": 41.837045, "lng": -87.684939},
  "finish": {"name": "Dallas, TX", "lat": 32.793333, "lng": -96.766513},
  "map_url": "http://127.0.0.1:8000/?start=Chicago%2C+IL&finish=Dallas%2C+TX",
  "distance_miles": 961.5,
  "duration_hours": 17.1,
  "fuel_gallons": 96.15,
  "fuel_cost": 295.95,
  "stops": [
    {
      "name": "RICKY ROCKETS FUEL CENTER",
      "address": "SR-50 & SR-83",
      "city": "Midlothian",
      "state": "IL",
      "lat": 41.625428,
      "lng": -87.724233,
      "mile": 18,
      "price_per_gallon": 3.149,
      "gallons": 45.92,
      "cost": 144.61
    }
  ],
  "route": {"type": "LineString", "coordinates": [[-87.68489, 41.83705], [-87.68489, 41.82266]]}
}
```

`stops` and `route` are shortened here. `route` is GeoJSON, and `map_url` opens the
same trip on the web page.

Errors:

- `400` a location is missing, not found, or outside the USA
- `422` no drivable route, or a stretch longer than the range has no listed station
- `502` the routing or geocoding service did not answer

## How a request is handled

1. Resolve start and finish to coordinates from the local places table.
2. Ask OSRM for the route: one call returns the full geometry, distance and duration.
3. Resample the geometry to one point per mile and find every station within 10 miles
   of it with a KD-tree. Each station gets a mile marker along the route.
4. Choose where to buy and how much (see below).
5. Cache the result for a day, keyed on the two coordinates.

Calls to outside services per request:

- **One**, to OSRM, when both locations are `City, ST` or coordinates.
- **Up to three** when both locations need the geocoder. Its answers are cached too.
- **None** when the same trip was planned in the last day.

Measured locally: the OSRM round trip takes 0.3 to 1.1 seconds, depending on the route
and whether the connection is already open. Everything this service does on top takes
about 22 ms for New York to Los Angeles (2,810 miles), and a repeat of the same trip
returns in about 3 ms.

## Choosing the stops

At each stop the rule is: if the next stop is cheaper, buy just enough to reach it,
otherwise fill the tank. Given that rule, picking the stops is a shortest-path search
over (station, fuel on arrival), which `planner/optimizer.py` solves exactly.

Two things are layered on top:

- **A stop costs $5** (`STOP_COST`). The strictly cheapest plan for Seattle to Miami
  is 19 stops, several of them one or two gallons, for $1,010.77. Pricing a stop at $5
  gives 9 stops for $1,018.71, which is 0.8% more fuel money for half the stops. The
  $5 is not added to `fuel_cost`. Set it to 0 for the strict minimum.
- **Only the cheapest station in each 25-mile stretch is searched.** That takes the
  search from about 120 ms to 2 ms on a coast-to-coast route. If the shortlist leaves a
  gap the tank cannot cross, the search runs again on every station.

## Decisions and why

**Stations sit at their city, not their street address.** The price list has no
coordinates, and its addresses are highway exits ("I-44, EXIT 283 & US-69") that free
geocoders do not resolve. Geocoding 6,600 of them through a free API would also take
hours and put that API in the setup path. City coordinates are a few miles off at
worst, and the 10-mile search radius absorbs that.

**City coordinates come from the Census gazetteer first, GeoNames second.** GeoNames
covers more small communities but ranks same-named places by population figures that
are sometimes wrong. Checked against the Census, it put 25 of 3,571 station towns more
than 10 miles from where they are. So the Census decides where it lists a place, and
GeoNames fills in the rest. When two places in a state share a name and nothing
separates them, the name is left out instead of guessed.

**What the import drops.** Of 8,151 rows, 620 are in Canadian provinces. Both ends of
a trip are in the USA, the place data is US-only, and 93% of those rows are priced
above the US median, so they would rarely be chosen. Of the 6,626 US stations, 25
could not be placed (19 towns) and are listed by the import command. That leaves 6,601.

**Repeated prices are averaged.** 487 US stations appear more than once with different
prices and no date. Nothing says which is current, and taking the lowest would favour
stations simply for being listed more often.

**The tank starts empty.** The brief does not give a starting fuel level. Starting
empty means every mile driven is paid for, so the total is always distance / 10 mpg at
the prices chosen. Starting full would make any trip under 500 miles cost $0. The
first fill is at a station within 10 miles of the start, or the first one on the route
if there is none that close.

**Stations are held in memory, not queried with PostGIS.** There are 6,601 of them and
they do not change at runtime. A KD-tree lookup takes about 2 ms and needs nothing
installed. The index is built on first use, so restart the server after reloading data.

**OSRM's public server for routing.** It needs no API key, so the project runs straight
from a clone. `OSRM_URL` points it at another instance.

## Limits

- The price list has no stations in most of California, only in the Imperial and
  Coachella valleys. San Francisco to Los Angeles has none within 50 miles of the
  route, and Seattle to Los Angeles has an 877-mile stretch without one. Those trips
  return 422 with the stretch named, since no plan within a 500-mile range exists.
- The detour from the route to a station is not charged. With city-level coordinates
  it would be noise.
- A US-to-US route can pass through Canada (Detroit to Buffalo does). No stops are
  offered on that stretch.
- The cache is in process memory, so it empties on restart. The Docker image runs one
  gunicorn worker with threads for that reason. Several workers would want Redis
  behind Django's cache.

## Tests

```
python manage.py test
```

They cover the optimiser (including a comparison with the textbook greedy algorithm on
random trips), the import rules, and the API with the routing call mocked.

## Data

- `data/fuel-prices-for-be-assessment.csv` is the supplied file, unmodified.
- `data/us_places.tsv.gz` holds the city coordinates. It is built by
  `scripts/build_places.py` from two public downloads: the US Census Bureau's 2025
  places gazetteer (public domain) and the GeoNames US dump (CC BY 4.0). Only this
  trimmed file is in the repo, because the GeoNames dump is 71 MB.
- Routes come from OSRM and map tiles from OpenStreetMap, both © OpenStreetMap
  contributors.

To rebuild the places file:

```
curl -O https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_place_national.zip
curl -O https://download.geonames.org/export/dump/US.zip
python scripts/build_places.py 2025_Gaz_place_national.zip US.zip data/us_places.tsv.gz
```
