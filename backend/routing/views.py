from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .serializers import AnalyzeRequestSerializer, HeatmapRequestSerializer
from .services import analysis, corridor, geocoding
from .services.http import routing_provider_name, run_async

MIN_AUTOCOMPLETE_CHARS = 3


class ApiIndexView(APIView):
    """GET /api/ (and / redirects here): what this service is and its endpoints."""

    def get(self, request):
        return Response(
            {
                "service": "Weather-Aware Truck Routing API",
                "endpoints": {
                    "health": "GET /api/health/",
                    "autocomplete": "GET /api/geocode/autocomplete/?q=…",
                    "analyze": "POST /api/routes/analyze/",
                    "corridor_heatmap": "POST /api/weather/corridor-heatmap/",
                },
            }
        )


class HealthView(APIView):
    def get(self, request):
        return Response(
            {"status": "ok", "routing_provider": routing_provider_name(), "weather_provider": "open-meteo"}
        )


class GeocodeAutocompleteView(APIView):
    """GET /api/geocode/autocomplete/?q=chic → {results: [{label, lat, lon}]}"""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "geocode"

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if len(query) < MIN_AUTOCOMPLETE_CHARS:
            return Response({"results": []})
        places = run_async(geocoding.autocomplete(query))
        return Response({"results": [place.to_dict() for place in places]})


class AnalyzeRoutesView(APIView):
    """POST /api/routes/analyze/: up to 3 routes, risk-assessed and ranked."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "analysis"

    def post(self, request):
        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = run_async(
            analysis.analyze_trip(
                origin=data["origin"],
                destination=data["destination"],
                departure=data["departure_time"],
                load_lbs=data["load_weight_lbs"],
                interval_miles=data["sample_interval_miles"],
            )
        )
        return Response(result)


class CorridorHeatmapView(APIView):
    """POST /api/weather/corridor-heatmap/: risk intensity frames for hours 0–48 over the corridor."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "analysis"

    def post(self, request):
        serializer = HeatmapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = run_async(
            corridor.corridor_heatmap(
                departure=data["departure_time"],
                load_lbs=data["load_weight_lbs"],
                lines=data.get("corridors"),
                bbox=data.get("bbox"),
                hours=data["hours"],
            )
        )
        return Response(result)
