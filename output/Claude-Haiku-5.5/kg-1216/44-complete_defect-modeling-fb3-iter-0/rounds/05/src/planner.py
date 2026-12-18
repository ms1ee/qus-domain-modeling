"""Route planning: combines path search, fare calculation and summaries."""

from dataclasses import dataclass, field

import fare_calculator
from pathfinding import PathfindingConfig, ShortestPath  # noqa: F401  (re-exported for callers)


class NoRouteError(Exception):
    """Raised when no route exists between two stations under the given constraints."""


class FareError(Exception):
    """Raised when fare or time estimation fails for a route."""


@dataclass
class TransferDetail:
    """A transfer at a station from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteSegment:
    """A contiguous part of the route travelled on a single line."""

    line: str
    stations: list = field(default_factory=list)

    @property
    def edge_count(self):
        """Number of track segments in this part of the route."""
        return max(len(self.stations) - 1, 0)


@dataclass
class RouteResult:
    """Full answer to a fare query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    edges: list
    total_distance_m: float
    transfers: list
    segments: list
    involved_lines: list
    fare_yuan: int
    estimated_minutes: float

    @property
    def transfer_count(self):
        """Number of line transfers on the route."""
        return len(self.transfers)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_minutes: float


def _build_segments(names, edges):
    """Group consecutive edges by line into route segments."""
    segments = []
    if not edges:
        return segments
    start_index = 0
    for i, edge in enumerate(edges):
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edge.line:
            segments.append(RouteSegment(edge.line, names[start_index:i + 2]))
            start_index = i + 1
    return segments


def plan_route(network, start, end, config=None):
    """Compute the optimal route between two official station names.

    Raises:
        ValueError: if a station name is unknown.
        NoRouteError: if no route satisfies the constraints.
        FareError: if the fare or time estimation fails.
    """
    if config is None:
        config = PathfindingConfig()
    if not network.has_station(start):
        raise ValueError(f"Station '{start}' does not exist")
    if not network.has_station(end):
        raise ValueError(f"Station '{end}' does not exist")

    source_number = network.get_station_number(start)
    target_number = network.get_station_number(end)
    search = ShortestPath(network.graph, source_number, config)
    if not search.is_reachable(target_number):
        raise NoRouteError(
            f"No route found between '{start}' and '{end}' under the current constraints"
        )

    numbers, edges = search.path_with_edges(target_number)
    names = [network.get_station_name(number) for number in numbers]
    total_distance = float(sum(edge.weight for edge in edges))

    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append(TransferDetail(names[i], edges[i - 1].line, edges[i].line))

    segments = _build_segments(names, edges)
    involved = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    try:
        fare = fare_calculator.Sum_money(total_distance)
        minutes = fare_calculator.calculate_estimated_time(total_distance, len(transfers))
    except (TypeError, ValueError) as exc:
        raise FareError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        edges=edges,
        total_distance_m=total_distance,
        transfers=transfers,
        segments=segments,
        involved_lines=involved,
        fare_yuan=fare,
        estimated_minutes=minutes,
    )


def summarize(result):
    """Extract the key figures of a route into a PathSummary."""
    return PathSummary(
        total_distance_km=result.total_distance_m / 1000.0,
        total_fare_yuan=result.fare_yuan,
        transfer_count=result.transfer_count,
        estimated_minutes=result.estimated_minutes,
    )
