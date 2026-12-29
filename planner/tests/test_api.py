from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from planner import stations
from planner.exceptions import LocationNotFound
from planner.geo import decode_polyline, resample
from planner.locations import resolve
from planner.models import FuelStation, Place

# Google's reference polyline: (38.5, -120.2) -> (40.7, -120.95) -> (43.252, -126.453)
POLYLINE = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
ROUTE = {
    "code": "Ok",
    "routes": [{"geometry": POLYLINE, "distance": 800000, "duration": 28800}],
}
TRIP = {"start": "38.5,-120.2", "finish": "43.252,-126.453"}


def osrm(body):
    return Mock(status_code=200, json=Mock(return_value=body))


def station(opis_id, name, price, latitude, longitude):
    return FuelStation.objects.create(
        opis_id=opis_id,
        name=name,
        address="I-5",
        city="Somewhere",
        state="CA",
        rack_id=1,
        price=price,
        latitude=latitude,
        longitude=longitude,
    )


class GeometryTests(SimpleTestCase):
    def test_decodes_the_reference_polyline(self):
        points = decode_polyline(POLYLINE)
        self.assertEqual(
            points.tolist(), [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]
        )

    def test_resampled_marks_run_from_start_to_finish(self):
        points, marks = resample(decode_polyline(POLYLINE), 497.0)
        self.assertEqual((marks[0], marks[-1]), (0.0, 497.0))
        self.assertEqual(points[0].tolist(), [38.5, -120.2])
        self.assertEqual(points[-1].tolist(), [43.252, -126.453])


class RouteApiTests(TestCase):
    def setUp(self):
        cache.clear()
        stations._loaded = None
        station(1, "START FUEL", "4.00", 38.5, -120.2)
        station(2, "CHEAP FUEL", "3.00", 40.7, -120.95)
        station(3, "FAR AWAY", "1.00", 30.0, -90.0)

    @patch("planner.upstream.session.get", return_value=osrm(ROUTE))
    def test_plans_the_trip_with_one_upstream_call(self, get):
        response = self.client.get("/api/route/", TRIP)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            [stop["name"] for stop in body["stops"]], ["START FUEL", "CHEAP FUEL"]
        )
        self.assertAlmostEqual(body["distance_miles"], 497.1, places=1)
        self.assertAlmostEqual(
            sum(stop["gallons"] for stop in body["stops"]), 49.71, places=1
        )
        self.assertEqual(
            body["fuel_cost"], round(sum(s["cost"] for s in body["stops"]), 2)
        )
        self.assertLess(body["stops"][0]["gallons"], body["stops"][1]["gallons"])
        self.assertEqual(body["route"]["type"], "LineString")
        self.assertEqual(body["route"]["coordinates"][0], [-120.2, 38.5])
        self.assertIn("/?start=38.5", body["map_url"])
        self.assertEqual(get.call_count, 1)

    @patch("planner.upstream.session.get", return_value=osrm(ROUTE))
    def test_repeat_requests_are_served_from_cache(self, get):
        first = self.client.get("/api/route/", TRIP).json()
        second = self.client.get("/api/route/", TRIP).json()
        self.assertEqual(first, second)
        self.assertEqual(get.call_count, 1)

    @patch("planner.upstream.session.get", return_value=osrm({"code": "NoRoute"}))
    def test_no_road_between_the_points(self, get):
        response = self.client.get("/api/route/", TRIP)
        self.assertEqual(response.status_code, 422)

    @patch("planner.upstream.session.get", side_effect=requests.ConnectionError)
    def test_routing_service_down(self, get):
        response = self.client.get("/api/route/", TRIP)
        self.assertEqual(response.status_code, 502)

    @patch("planner.upstream.session.get", return_value=osrm(ROUTE))
    def test_no_stations_near_the_route(self, get):
        FuelStation.objects.exclude(name="FAR AWAY").delete()
        response = self.client.get("/api/route/", TRIP)
        self.assertEqual(response.status_code, 422)

    def test_names_the_stretch_with_no_stations(self):
        FuelStation.objects.exclude(name="START FUEL").delete()
        long_route = {"code": "Ok", "routes": [{**ROUTE["routes"][0], "distance": 1e6}]}
        with patch("planner.upstream.session.get", return_value=osrm(long_route)):
            response = self.client.get("/api/route/", TRIP)
        self.assertEqual(response.status_code, 422)
        self.assertIn("for 621 miles", response.json()["detail"])

    def test_rejects_bad_input_without_calling_upstream(self):
        cases = [
            {"start": "38.5,-120.2"},
            {"start": "38.5,-120.2", "finish": "38.5,-120.2"},
            {"start": "51.5074,-0.1278", "finish": "38.5,-120.2"},
        ]
        with patch("planner.upstream.session.get") as get:
            for params in cases:
                self.assertEqual(
                    self.client.get("/api/route/", params).status_code, 400
                )
        get.assert_not_called()


class HomePageTests(SimpleTestCase):
    def test_form_keeps_what_was_asked_and_escapes_it(self):
        response = self.client.get("/", {"start": '"><script>', "finish": "Dallas, TX"})
        self.assertContains(response, 'value="Dallas, TX"')
        self.assertContains(response, 'value="&quot;&gt;&lt;script&gt;"')


class ResolveTests(TestCase):
    def setUp(self):
        cache.clear()
        Place.objects.create(
            key="bigcabin",
            state="OK",
            name="Big Cabin",
            latitude=36.54,
            longitude=-95.22,
        )

    def test_city_and_state_resolve_locally(self):
        with patch("planner.upstream.session.get") as get:
            for query in ("Big Cabin, OK", "big cabin, oklahoma"):
                location = resolve(query)
                self.assertEqual(
                    (location.name, location.lat), ("Big Cabin, OK", 36.54)
                )
        get.assert_not_called()

    @patch(
        "planner.upstream.geocode",
        return_value=("Boston, Massachusetts", 42.36, -71.06),
    )
    def test_anything_else_goes_to_the_geocoder_once(self, geocode):
        self.assertEqual(resolve("Boston").lat, 42.36)
        self.assertEqual(resolve("  boston ").lat, 42.36)
        self.assertEqual(geocode.call_count, 1)

    @patch("planner.upstream.geocode", return_value=None)
    def test_unknown_place(self, geocode):
        with self.assertRaises(LocationNotFound):
            resolve("Qwertyville")
