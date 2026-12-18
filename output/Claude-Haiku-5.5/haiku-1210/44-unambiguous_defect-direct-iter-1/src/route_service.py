"""Route query service combining the network, path search and fare calculation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from network import StationNotFoundError
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations travelled on one line."""
    line: str
    stations: list = field(default_factory=list)
    distance_m: int = 0


@dataclass
class TransferInfo:
    """A line change at an interchange station."""
    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete result of a route query."""
    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    distance_m: int
    fare: int
    transfer_count: int
    transfers: list
    lines: list
    segments: list
    estimated_time_min: float


def _build_segments(stations, edges):
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(RouteSegment(edge.line, [stations[i]], 0))
        segment = segments[-1]
        segment.stations.append(stations[i + 1])
        segment.distance_m += edge.distance
    return segments


def _build_transfers(segments):
    transfers = []
    for previous, following in zip(segments, segments[1:]):
        transfers.append(TransferInfo(previous.stations[-1], previous.line, following.line))
    return transfers


def query_route(network, start, end, config=None):
    """Compute the route, distance, fare and time between two stations.

    Args:
        network: A ``SubwayNetwork`` instance.
        start: Starting station name (standardised automatically).
        end: Ending station name (standardised automatically).
        config: ``PathfindingConfig``; defaults to shortest-distance mode.

    Returns:
        RouteResult

    Raises:
        StationNotFoundError: If a station name does not exist.
        RouteError: If the names are identical, no route exists, or calculation fails.
    """
    config = config or PathfindingConfig()
    start_name = network.resolve_station_name(start)
    end_name = network.resolve_station_name(end)
    if start_name == end_name:
        raise RouteError("Starting station cannot be the same as the ending station")

    source = network.get_station_number(start_name)
    target = network.get_station_number(end_name)
    try:
        sp = ShortestPath(network.graph, source, config)
    except ValueError as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(target):
        if config.max_transfers is not None:
            raise RouteError(f"No route found from '{start_name}' to '{end_name}' within "
                             f"{config.max_transfers} transfer(s); try increasing --max_transfers")
        raise RouteError(f"No route found from '{start_name}' to '{end_name}'")

    node_ids, edges = sp.path_with_edges(target)
    stations = [network.get_station_name(n) for n in node_ids]
    segments = _build_segments(stations, edges)
    transfers = _build_transfers(segments)
    distance = sum(edge.distance for edge in edges)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, len(transfers))
    except ValueError as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        distance_m=distance,
        fare=fare,
        transfer_count=len(transfers),
        transfers=transfers,
        lines=lines,
        segments=segments,
        estimated_time_min=estimated,
    )


__all__ = ["RouteError", "RouteSegment", "TransferInfo", "RouteResult", "query_route", "StationNotFoundError"]
