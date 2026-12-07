from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import planner
from .errors import PlannerError
from .providers import geocode
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer


def _error(message: str, status: int) -> Response:
    return Response({"error": message}, status=status)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_view(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response({"results": []})
    try:
        return Response({"results": geocode.search(query[:200])})
    except PlannerError as exc:
        return _error(str(exc), exc.status)


@api_view(["POST"])
def plan_view(request):
    ser = PlanRequestSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data
    try:
        result = planner.plan_trip(
            origin=dict(data["origin"]),
            destination=dict(data["destination"]),
            departure=data["departure_time"],
            load_lb=data["load_weight_lb"],
            interval=data["interval_miles"],
        )
    except PlannerError as exc:
        return _error(str(exc), exc.status)
    return Response(result)


@api_view(["POST"])
def heatmap_view(request):
    ser = HeatmapRequestSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data
    try:
        result = planner.build_heatmap(
            points=[(lat, lng) for lat, lng in data["points"]],
            departure=data["departure_time"],
            load_lb=data["load_weight_lb"],
        )
    except PlannerError as exc:
        return _error(str(exc), exc.status)
    return Response(result)
