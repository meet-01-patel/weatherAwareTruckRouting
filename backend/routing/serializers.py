"""Request validation for the routing API."""

from datetime import UTC, datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from .services.geocoding import Place
from .services.sampler import ALLOWED_INTERVALS_MILES

MAX_LOAD_LBS = 200_000
DEPARTURE_PAST_TOLERANCE = timedelta(hours=1)
DEPARTURE_MAX_AHEAD = timedelta(days=10)  # keeps the whole trip inside the 16-day forecast
MAX_CORRIDORS = 5
MAX_CORRIDOR_POINTS = 2_000
MAX_BBOX_SPAN_DEG = 30


def validate_departure(value: datetime) -> datetime:
    value = value.astimezone(UTC)
    now = timezone.now()
    if value < now - DEPARTURE_PAST_TOLERANCE:
        raise serializers.ValidationError("Departure time must not be in the past.")
    if value > now + DEPARTURE_MAX_AHEAD:
        raise serializers.ValidationError("Departure time must be within the next 10 days (forecast horizon).")
    return value


class LocationField(serializers.Field):
    """An address string to geocode, or a ``{label, lat, lon}`` object chosen from autocomplete."""

    default_error_messages = {
        "invalid": "Expected an address string or an object with 'lat' and 'lon'.",
        "too_short": "Address is too short.",
        "out_of_range": "Coordinates are out of range.",
    }

    def to_internal_value(self, data):
        if isinstance(data, str):
            text = " ".join(data.split())
            if len(text) < 2:
                self.fail("too_short")
            return text
        if isinstance(data, dict):
            try:
                lat, lon = float(data["lat"]), float(data["lon"])
            except (KeyError, TypeError, ValueError):
                self.fail("invalid")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                self.fail("out_of_range")
            label = str(data.get("label") or f"{lat:.4f}, {lon:.4f}")
            return Place(label=label, lat=lat, lon=lon)
        self.fail("invalid")

    def to_representation(self, value):
        return value.to_dict() if isinstance(value, Place) else value


class CorridorsField(serializers.Field):
    """A list of ``[[lon, lat], …]`` lines, checked by hand (thousands of points, so no nested fields)."""

    def to_internal_value(self, data):
        if not isinstance(data, list) or not 1 <= len(data) <= MAX_CORRIDORS:
            raise serializers.ValidationError(f"Expected 1–{MAX_CORRIDORS} lines of [lon, lat] points.")
        lines = []
        for line in data:
            if not isinstance(line, list) or not 2 <= len(line) <= MAX_CORRIDOR_POINTS:
                raise serializers.ValidationError(f"Each line needs 2–{MAX_CORRIDOR_POINTS} points.")
            coords = []
            for point in line:
                try:
                    lon, lat = float(point[0]), float(point[1])
                except (TypeError, ValueError, IndexError, KeyError):
                    raise serializers.ValidationError("Each point must be [lon, lat].") from None
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise serializers.ValidationError("Coordinates are out of range.")
                coords.append((lon, lat))
            lines.append(coords)
        return lines

    def to_representation(self, value):
        return value


class AnalyzeRequestSerializer(serializers.Serializer):
    origin = LocationField()
    destination = LocationField()
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS)
    sample_interval_miles = serializers.ChoiceField(choices=ALLOWED_INTERVALS_MILES)

    def validate_departure_time(self, value):
        return validate_departure(value)


class HeatmapRequestSerializer(serializers.Serializer):
    corridors = CorridorsField(required=False)
    bbox = serializers.ListField(child=serializers.FloatField(), min_length=4, max_length=4, required=False)
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS, default=0)
    hours = serializers.IntegerField(min_value=1, max_value=48, default=48)

    def validate_departure_time(self, value):
        return validate_departure(value)

    def validate_bbox(self, value):
        min_lon, min_lat, max_lon, max_lat = value
        if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
            raise serializers.ValidationError("Expected [minLon, minLat, maxLon, maxLat].")
        if max_lon - min_lon > MAX_BBOX_SPAN_DEG or max_lat - min_lat > MAX_BBOX_SPAN_DEG:
            raise serializers.ValidationError(f"Bounding box may span at most {MAX_BBOX_SPAN_DEG}°.")
        return tuple(value)

    def validate(self, attrs):
        if bool(attrs.get("corridors")) == bool(attrs.get("bbox")):
            raise serializers.ValidationError("Provide exactly one of 'corridors' or 'bbox'.")
        return attrs
