"""Route query service: combines path calculation with fare and time estimation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be completed."""


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations travelled on one line."""

    line: str
    stations: list = field(default_factory=list)
    distance: int = 0

    @property
    def start(self):
        return self.stations[0]

    @property
    def end(self):
        return self.stations[-1]

    def to_dict(self):
        return {
            "line": self.line,
            "start": self.start,
            "end": self.end,
            "stations": list(self.stations),
            "distance": self.distance,
        }


@dataclass
class TransferDetail:
    """A line change at a transfer station."""

    station: str
    from_line: str
    to_line: str

    def to_dict(self):
        return {
            "station": self.station,
            "from_line": self.from_line,
            "to_line": self.to_line,
        }


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    segments: list
    transfers: list
    lines: list
    total_distance: int
    fare: int
    transfer_count: int
    estimated_time: float

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the result."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": list(self.preferred_lines),
            },
            "path": {
                "stations": list(self.stations),
                "segments": [segment.to_dict() for segment in self.segments],
            },
            "distance": {
                "meters": self.total_distance,
                "kilometers": round(self.total_distance / 1000.0, 3),
            },
            "fare": self.fare,
            "estimated_time_minutes": round(self.estimated_time, 1),
            "transfer_count": self.transfer_count,
            "transfers": [transfer.to_dict() for transfer in self.transfers],
            "lines": list(self.lines),
        }


def _build_segments(stations, edges):
    """Group consecutive edges by line into segments."""
    segments = []
    for index, edge in enumerate(edges):
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.stations.append(stations[index + 1])
            segment.distance += edge.distance
        else:
            segments.append(
                RouteSegment(
                    line=edge.line,
                    stations=[stations[index], stations[index + 1]],
                    distance=edge.distance,
                )
            )
    return segments


def _build_transfers(segments):
    """Derive transfer details from consecutive segments."""
    transfers = []
    for index in range(1, len(segments)):
        transfers.append(
            TransferDetail(
                station=segments[index].start,
                from_line=segments[index - 1].line,
                to_line=segments[index].line,
            )
        )
    return transfers


def query_route(network, start, end, config=None):
    """Compute the route, fare and summary between two official station names.

    Args:
        network: A ``data_manager.SubwayNetwork`` instance.
        start: Official starting station name.
        end: Official ending station name.
        config: ``PathfindingConfig`` instance (defaults to shortest distance).

    Returns:
        RouteResult: The full route information.

    Raises:
        RouteError: If the stations are unknown, identical, unreachable under the
            constraints, or the fare/time calculation fails.
    """
    config = config if config is not None else PathfindingConfig()

    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")
    if not network.has_station(start):
        raise RouteError(f"Starting station '{start}' does not exist")
    if not network.has_station(end):
        raise RouteError(f"Ending station '{end}' does not exist")

    source_number = network.get_number(start)
    target_number = network.get_number(end)

    try:
        finder = ShortestPath(network.graph, source_number, config)
        numbers, edges = finder.path_with_edges(target_number)
        transfer_count = finder.get_transfer_count(target_number)
    except PathNotFoundError as exc:
        raise RouteError(str(exc)) from exc
    except ValueError as exc:
        raise RouteError(f"path calculation failed: {exc}") from exc

    stations = [network.get_name(number) for number in numbers]
    segments = _build_segments(stations, edges)
    transfers = _build_transfers(segments)
    total_distance = sum(edge.distance for edge in edges)

    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"fare calculation failed: {exc}") from exc

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance=total_distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
    )
