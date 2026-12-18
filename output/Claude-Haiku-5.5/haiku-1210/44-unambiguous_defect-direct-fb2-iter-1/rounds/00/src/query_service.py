"""High-level route query: path search, fare, time and transfer details."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath
from subway_network import UnknownStationError


class QueryError(Exception):
    """Base class for user-facing query failures."""


class NoPathError(QueryError):
    """Raised when no route satisfies the constraints."""


class FareCalculationError(QueryError):
    """Raised when the fare or time cannot be calculated."""


@dataclass
class RouteSegment:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    stations: list = field(default_factory=list)
    distance: int = 0

    @property
    def stop_count(self):
        """Number of stop-to-stop hops in this segment."""
        return max(len(self.stations) - 1, 0)


@dataclass
class TransferInfo:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class QueryResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    segments: list
    transfers: list
    total_distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float
    lines: list


def _decompose(names, edges):
    """Split a path into line segments and transfer records."""
    segments = []
    transfers = []
    current_line = None
    seg_stations = [names[0]]
    seg_dist = 0

    for index, edge in enumerate(edges):
        if edge.is_transfer():
            if current_line is not None:
                if len(seg_stations) > 1:
                    segments.append(RouteSegment(
                        current_line, seg_stations[0], seg_stations[-1],
                        list(seg_stations), seg_dist,
                    ))
                transfers.append(TransferInfo(names[index], current_line, edge.line))
            current_line = edge.line
            seg_stations = [names[index]]
            seg_dist = 0
        else:
            if current_line is None:
                current_line = edge.line
            seg_stations.append(names[index + 1])
            seg_dist += edge.distance

    if current_line is not None and len(seg_stations) > 1:
        segments.append(RouteSegment(
            current_line, seg_stations[0], seg_stations[-1], list(seg_stations), seg_dist,
        ))

    # Collapse consecutive duplicates (interchange stations) into one entry.
    unique_stations = [names[0]]
    for name in names[1:]:
        if name != unique_stations[-1]:
            unique_stations.append(name)

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)
    return unique_stations, segments, transfers, lines


class SubwayRouter:
    """Answers route queries against a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def query(self, start_name, end_name, config=None):
        """Compute the route between two stations.

        Args:
            start_name: starting station (any accepted spelling).
            end_name: ending station (any accepted spelling).
            config: PathfindingConfig; defaults to comprehensive mode.

        Returns:
            QueryResult.

        Raises:
            QueryError: for invalid stations, identical stations or invalid options.
            NoPathError: if no route satisfies the constraints.
            FareCalculationError: if fare or time calculation fails.
        """
        config = config if config is not None else PathfindingConfig()
        try:
            start = self.network.resolve_station(start_name)
        except UnknownStationError as exc:
            raise QueryError(
                f"Starting station '{start_name}' does not exist, please check the station name"
            ) from exc
        try:
            end = self.network.resolve_station(end_name)
        except UnknownStationError as exc:
            raise QueryError(
                f"Ending station '{end_name}' does not exist, please check the station name"
            ) from exc
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        source = self.network.station_to_number[start]
        target = self.network.station_to_number[end]
        try:
            search = ShortestPath(self.network.graph, source, config)
        except ValueError as exc:
            raise QueryError(f"path calculation failed: {exc}") from exc
        if not search.has_path_to(target):
            raise NoPathError(
                f"No route from '{start}' to '{end}' satisfies the current constraints"
            )

        numbers, edges = search.path_with_edges(target)
        names = [self.network.find_station_name(number) for number in numbers]
        stations, segments, transfers, lines = _decompose(names, edges)
        total = sum(edge.distance for edge in edges)

        try:
            fare = Sum_money(total)
            estimated = calculate_estimated_time(total, len(transfers))
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        return QueryResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=list(config.preferred_lines),
            stations=stations,
            segments=segments,
            transfers=transfers,
            total_distance_m=int(total),
            fare=fare,
            transfer_count=len(transfers),
            estimated_time_min=estimated,
            lines=lines,
        )

    def shortest_distance(self, start_name, end_name):
        """Shortest-distance path."""
        return self.query(start_name, end_name, PathfindingConfig(mode="shortest_distance"))

    def least_transfer(self, start_name, end_name, max_transfers=None):
        """Minimum-transfer path."""
        return self.query(
            start_name, end_name,
            PathfindingConfig(mode="least_transfer", max_transfers=max_transfers),
        )

    def comprehensive(self, start_name, end_name):
        """Comprehensive optimal path."""
        return self.query(start_name, end_name, PathfindingConfig(mode="comprehensive"))
