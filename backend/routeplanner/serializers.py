from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .geo import haversine_miles
from .providers.openmeteo import MAX_FORECAST_DAYS

INTERVAL_CHOICES = (10, 25, 50)
MAX_LOAD_LB = 200_000
PAST_GRACE = timedelta(hours=1)


class LocationSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=300, default="")


def _validate_departure(value):
    now = timezone.now()
    if value < now - PAST_GRACE:
        raise serializers.ValidationError("Departure time is in the past; weather forecasts only look forward.")
    # Leave a day of headroom: the trip itself must also end inside the forecast.
    if value > now + timedelta(days=MAX_FORECAST_DAYS - 2):
        raise serializers.ValidationError(f"Departure must be within {MAX_FORECAST_DAYS - 2} days (forecast range).")
    return value


class PlanRequestSerializer(serializers.Serializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_time = serializers.DateTimeField(validators=[_validate_departure])
    load_weight_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
    interval_miles = serializers.ChoiceField(choices=INTERVAL_CHOICES, default=25)

    def validate_interval_miles(self, value):
        return int(value)

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if haversine_miles((o["lat"], o["lng"]), (d["lat"], d["lng"])) < 1:
            raise serializers.ValidationError("Origin and destination are the same place.")
        return attrs


class HeatmapRequestSerializer(serializers.Serializer):
    points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        min_length=1,
        max_length=600,
    )
    departure_time = serializers.DateTimeField(validators=[_validate_departure])
    load_weight_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_points(self, value):
        for lat, lng in value:
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise serializers.ValidationError("Coordinates out of range.")
        return value
