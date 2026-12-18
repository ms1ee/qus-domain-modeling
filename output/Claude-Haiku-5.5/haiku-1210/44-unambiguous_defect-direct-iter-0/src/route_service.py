"""Route query service.

Ties together station/line resolution, path search, fare calculation and
estimated travel time, returning a ``RouteResult`` for presentation.
"""

from fare_calculator import Sum_money, calculate_estimated_time
from network import LineNotFoundError, NetworkError, StationNotFoundError
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


class RouteResult:
    """Result of a successful route query.

    Attributes:
        start, end: official station names.
        mode: query mode used.
        max_transfers: transfer limit used (None means unlimited).
        line_preference: canonical preferred line name or None.
        stations: ordered list of station names along the route.
        distance_m: total travelled distance in metres.
        fare: fare in yuan.
        transfer_count: number of line changes.
        estimated_time_min: estimated travel time in minutes.
        segments: list of dicts describing consecutive same-line runs.
        transfers: list of dicts describing each transfer.
        lines: list of line names involved, in travel order.
    """

    def __init__(self, start, end, mode, max_transfers, line_preference, stations,
                 distance_m, fare, transfer_count, estimated_time_min, segments,
                 transfers, lines):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.line_preference = line_preference
        self.stations = stations
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min
        self.segments = segments
        self.transfers = transfers
        self.lines = lines


def _build_segments(stations, edges):
    """Group consecutive edges on the same line into segments and list transfers."""
    segments = []
    for index, edge in enumerate(edges):
        next_station = stations[index + 1]
        if segments and segments[-1]["line"] == edge.line:
            segment = segments[-1]
            segment["stations"].append(next_station)
            segment["distance_m"] += edge.weight
        else:
            segment = {
                "line": edge.line,
                "from": stations[index],
                "to": next_station,
                "stations": [stations[index], next_station],
                "distance_m": edge.weight,
            }
            segments.append(segment)
        segment["to"] = next_station

    transfers = []
    for k in range(1, len(segments)):
        previous = segments[k - 1]
        current = segments[k]
        transfers.append({
            "station": previous["to"],
            "from_line": previous["line"],
            "to_line": current["line"],
        })
    return segments, transfers


def query_route(network, start_query, end_query, mode="shortest_distance",
                max_transfers=None, line_preference=None):
    """Compute the best route between two stations.

    Args:
        network: a ``SubwayNetwork`` instance.
        start_query, end_query: station names (standardised automatically).
        mode: one of ``VALID_MODES``.
        max_transfers: optional maximum number of transfers.
        line_preference: optional line name to favour.

    Returns:
        RouteResult

    Raises:
        RouteError: for invalid input, unknown stations/lines, unreachable
            destinations, or calculation failures.
    """
    if mode not in VALID_MODES:
        raise RouteError(f"Unknown query mode '{mode}'")

    try:
        start = network.resolve_station(start_query)
        end = network.resolve_station(end_query)
    except StationNotFoundError as exc:
        raise RouteError(str(exc)) from exc

    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    preferred = []
    canonical_line = None
    if line_preference:
        try:
            canonical_line = network.resolve_line(line_preference)
        except LineNotFoundError as exc:
            raise RouteError(str(exc)) from exc
        preferred = [canonical_line]

    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        source_no = network.station_number(start)
        target_no = network.station_number(end)
        search = ShortestPath(network.graph, source_no, config)
    except (ValueError, NetworkError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(target_no):
        if max_transfers is not None:
            raise RouteError(
                f"No route from '{start}' to '{end}' within {max_transfers} transfer(s)"
            )
        raise RouteError(f"No route found from '{start}' to '{end}'")

    numbers, edges = search.path_with_edges(target_no)
    stations = [network.station_name(n) for n in numbers]
    distance = sum(edge.weight for edge in edges)
    transfer_count = search.get_transfer_count(target_no)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    segments, transfers = _build_segments(stations, edges)
    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return RouteResult(
        start=start,
        end=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=canonical_line,
        stations=stations,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        segments=segments,
        transfers=transfers,
        lines=lines,
    )
