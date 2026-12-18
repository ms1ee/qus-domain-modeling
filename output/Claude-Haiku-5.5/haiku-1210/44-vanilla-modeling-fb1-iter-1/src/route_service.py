"""Route query service: combines network, path search, fare and time estimation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from network import SubwayNetwork  # noqa: F401  (documented dependency)
from pathfinding import MODE_SHORTEST_DISTANCE, PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route cannot be computed or priced."""


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    line_preference: list
    station_names: list
    distance_m: int
    transfer_count: int
    fare: int
    estimated_time: float
    transfers: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    lines: list = field(default_factory=list)


def compute_route(network, start, end, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
    """Compute the best route between two official station names.

    Args:
        network: SubwayNetwork instance.
        start: Official starting station name.
        end: Official ending station name.
        mode: Query mode (shortest_distance, least_transfer, comprehensive).
        max_transfers: Optional transfer limit.
        preferred_lines: Optional list of preferred line names.

    Returns:
        RouteResult

    Raises:
        RouteError: On unknown stations, unreachable destinations, or pricing failures.
    """
    start_num = network.number_of(start)
    end_num = network.number_of(end)
    if start_num is None:
        raise RouteError(f"Starting station '{start}' does not exist, please check the station name")
    if end_num is None:
        raise RouteError(f"Ending station '{end}' does not exist, please check the station name")

    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred_lines)
        searcher = ShortestPath(network.graph, start_num, config)
    except ValueError as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not searcher.has_path_to(end_num):
        if max_transfers is not None:
            raise RouteError(f"No route found from '{start}' to '{end}' within {max_transfers} transfer(s)")
        raise RouteError(f"No route found from '{start}' to '{end}'")

    nodes, edges = searcher.path_with_edges(end_num)
    names = [network.name_of(n) for n in nodes]
    distance = sum(edge.distance for edge in edges)
    transfer_count = searcher.get_transfer_count(end_num)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except ValueError as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=max_transfers,
        line_preference=list(config.preferred_lines),
        station_names=names,
        distance_m=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time=estimated,
        transfers=_detect_transfers(names, edges),
        segments=_build_segments(names, edges),
        lines=_unique_lines(edges),
    )


def _detect_transfers(names, edges):
    """List the stations where the travelled line changes."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    i = 0
    while i < len(edges):
        line = edges[i].line
        j = i
        distance = 0
        while j < len(edges) and edges[j].line == line:
            distance += edges[j].distance
            j += 1
        segments.append({
            "line": line,
            "from": names[i],
            "to": names[j],
            "stops": j - i,
            "distance_m": distance,
        })
        i = j
    return segments


def _unique_lines(edges):
    """Return the lines used by the route, in order of first use."""
    seen = []
    for edge in edges:
        if edge.line not in seen:
            seen.append(edge.line)
    return seen
