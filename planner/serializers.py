from rest_framework import serializers

from .exceptions import LocationNotFound
from .locations import resolve


def locate(value):
    try:
        return resolve(value)
    except LocationNotFound as error:
        raise serializers.ValidationError(str(error)) from error


class RouteQuerySerializer(serializers.Serializer):
    start = serializers.CharField(max_length=200)
    finish = serializers.CharField(max_length=200)

    def validate_start(self, value):
        return locate(value)

    def validate_finish(self, value):
        return locate(value)

    def validate(self, attrs):
        start, finish = attrs["start"], attrs["finish"]
        if (start.lat, start.lng) == (finish.lat, finish.lng):
            raise serializers.ValidationError("Start and finish are the same place.")
        return attrs
