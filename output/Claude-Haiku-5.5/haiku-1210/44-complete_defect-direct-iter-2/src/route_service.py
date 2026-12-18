"""Route query service: combines path calculation, fare and time estimation.

The service works on a network object (see network.SubwayNetwork) and
produces a RouteResult that the reporting module renders.
"""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class SubwayError(Exception):
    """Base class for all query-level errors."""


class QueryError(SubwayError):
    """Invalid user input (format, unknown station, same start and end)."""


class RouteError(SubwayError):
    """Failure while computing a route."""


class PathNotFoundError(RouteError):
    """No route satisfies the query constraints."""


class FareCalculationError(RouteError):
    """The fare could not be calculated for the route."""


@dataclass
class Segment:
    """A run of consecutive stations served by the same line."""
    line: str
    start: str
    end: str
    stations: list = field(default_factory=list)


@dataclass
class TransferInfo:
    """A line change at a station."""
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
    lines: list
    segments: list
    transfers: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float


def _unique(items):
    """Return items without duplicates, preserving first-seen order."""
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _find_transfers(stations, edges):
    """Identify transfer stations: where the arriving and departing lines differ."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(
                TransferInfo(
                    station=stations[i],
                    from_line=edges[i - 1].line,
                    to_line=edges[i].line,
                )
            )
    return transfers


def _build_segments(stations, edges):
    """Group the path into line segments."""
    segments = []
    for i, edge in enumerate(edges):
        if i == 0 or edge.line != segments[-1].line:
            segments.append(
                Segment(
                    line=edge.line,
                    start=stations[i],
                    end=stations[i + 1],
                    stations=[stations[i], stations[i + 1]],
                )
            )
        else:
            segments[-1].end = stations[i + 1]
            segments[-1].stations.append(stations[i + 1])
    return segments


def compute_route(network, start_name, end_name, config=None):
    """Compute the route, fare and summary between two official station names.

    Args:
        network: SubwayNetwork instance.
        start_name: official name of the starting station.
        end_name: official name of the ending station.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Returns:
        RouteResult

    Raises:
        QueryError: unknown stations or identical start and end.
        PathNotFoundError: no route satisfies the constraints.
        FareCalculationError: fare or time estimation failed.
    """
    config = config if config is not None else PathfindingConfig()

    start_no = network.number_of(start_name)
    end_no = network.number_of(end_name)
    if start_no is None:
        raise QueryError(f"Starting station '{start_name}' does not exist, please check the station name")
    if end_no is None:
        raise QueryError(f"Ending station '{end_name}' does not exist, please check the station name")
    if start_no == end_no:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        finder = ShortestPath(network.graph, start_no, config)
    except (ValueError, KeyError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not finder.has_path_to(end_no):
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' under the given constraints"
        )

    numbers, edges = finder.path_with_edges(end_no)
    if not edges:
        raise RouteError("Path calculation returned an empty route")
    stations = [network.name_of(n) for n in numbers]
    distance = sum(edge.distance for edge in edges)
    transfers = _find_transfers(stations, edges)
    transfer_count = len(transfers)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        lines=_unique(edge.line for edge in edges),
        segments=_build_segments(stations, edges),
        transfers=transfers,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
    )
