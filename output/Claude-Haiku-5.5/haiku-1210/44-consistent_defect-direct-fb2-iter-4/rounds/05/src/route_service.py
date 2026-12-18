"""Route planning service: combines the path search, fare and time calculations."""

from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class PathNotFoundError(Exception):
    """Raised when no route exists between two stations under the given constraints."""


class RouteError(Exception):
    """Raised when path or fare calculation fails unexpectedly."""


@dataclass
class RouteSegment:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    stops: int
    distance_m: int


@dataclass
class TransferInfo:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """The complete result of a route query.

    ``stations`` is ordered from the starting station to the ending station.
    """

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time: float
    transfers: list
    segments: list
    lines: list


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    if not edges:
        return []
    segments = []
    seg_start = 0
    seg_line = edges[0].line
    for idx in range(1, len(edges) + 1):
        if idx == len(edges) or edges[idx].line != seg_line:
            distance = sum(e.distance for e in edges[seg_start:idx])
            segments.append(RouteSegment(
                line=seg_line,
                start=names[seg_start],
                end=names[idx],
                stops=idx - seg_start,
                distance_m=distance,
            ))
            if idx < len(edges):
                seg_start = idx
                seg_line = edges[idx].line
    return segments


def _build_transfers(names, edges):
    """Describe every line change along the route."""
    transfers = []
    for idx in range(1, len(edges)):
        if edges[idx - 1].line != edges[idx].line:
            transfers.append(TransferInfo(
                station=names[idx],
                from_line=edges[idx - 1].line,
                to_line=edges[idx].line,
            ))
    return transfers


def plan_route(network, start_name, end_name, config=None):
    """Compute the route, fare and travel estimates between two official station names.

    Args:
        network: a ``network.SubwayNetwork`` instance.
        start_name: official name of the starting station.
        end_name: official name of the ending station.
        config: optional ``PathfindingConfig``.

    Returns:
        RouteResult

    Raises:
        PathNotFoundError: if no route satisfies the constraints.
        RouteError: if path or fare calculation fails.
    """
    config = config if config is not None else PathfindingConfig()
    try:
        source = network.get_number(start_name)
        target = network.get_number(end_name)
    except KeyError as exc:
        raise RouteError(f"unknown station: {exc.args[0]}") from exc

    try:
        search = ShortestPath(network.graph, source, config)
        if not search.has_path(target):
            raise PathNotFoundError(
                f"no route found from '{start_name}' to '{end_name}' "
                f"under the current constraints"
            )
        numbers, edges = search.path_with_edges(target)
    except PathNotFoundError:
        raise
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise RouteError(f"path calculation failed: {exc}") from exc

    names = [network.station_name(n) for n in numbers]
    distance = sum(edge.distance for edge in edges)
    transfers = _build_transfers(names, edges)
    transfer_count = len(transfers)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"fare calculation failed: {exc}") from exc

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
        transfers=transfers,
        segments=_build_segments(names, edges),
        lines=lines,
    )
