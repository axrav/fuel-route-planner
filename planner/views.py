from dataclasses import asdict
from urllib.parse import urlencode

from django.urls import reverse
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteQuerySerializer
from .trips import plan_trip


class RouteView(APIView):
    def get(self, request):
        query = RouteQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        start, finish = query.validated_data["start"], query.validated_data["finish"]
        trip = plan_trip(start, finish)

        asked = {field: request.query_params[field] for field in ("start", "finish")}
        map_url = request.build_absolute_uri(f"{reverse('home')}?{urlencode(asked)}")
        return Response(
            {
                "start": asdict(start),
                "finish": asdict(finish),
                "map_url": map_url,
                **trip,
            }
        )
