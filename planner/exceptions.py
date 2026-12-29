from rest_framework import status
from rest_framework.exceptions import APIException


class LocationNotFound(Exception):
    pass


class RouteNotFound(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "No drivable route between these locations."
    default_code = "route_not_found"


class NoFuelPlan(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = (
        "This route cannot be driven on the fuel stations in the price list."
    )
    default_code = "no_fuel_plan"


class StationsNotLoaded(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "No fuel stations loaded. Run `manage.py load_fuel_prices`."
    default_code = "stations_not_loaded"


class UpstreamUnavailable(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The map service did not respond. Try again shortly."
    default_code = "upstream_unavailable"
