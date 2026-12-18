"""High-level route query service.

Combines the subway network, the path finder and the fare calculator to
answer a single query from a starting station to an ending station.
"""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base class for route query errors."""


class StationNotFoundError(RouteError):
    """Raised when a queried station does not exist."""


class NoRouteError(RouteError):
    """Raised when no path satisfies the query constraints."""


@dataclass
class RouteSegment:
    """A continuous ride on one line.

    Attributes:
        line: Line name.
        stations: Station names traveled on this line, in order.
        distance_m: Distance traveled on this line in meters.
    """

    line: str
    stations: list = field(default_factory=list)
    distance_m: float = 0.0


@dataclass
class TransferRecord:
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
    path: list
    segments: list
    transfers: list
    lines: list
    distance_m: float
    transfer_count: int
    fare: int
    estimated_time: float

    @property
    def distance_km(self):
        """Total distance in kilometers."""
        return self.distance_m / 1000.0


class RouteService:
    """Answers route queries against a ``SubwayNetwork``."""

    def __init__(self, network, config=None):
        self.network = network
        self.config = config if config is not None else PathfindingConfig()

    def query(self, start_name, end_name):
        """Compute the route, fare and summary between two stations.

        Args:
            start_name: Starting station name (any accepted spelling).
            end_name: Ending station name.

        Returns:
            RouteResult: The computed route.

        Raises:
            StationNotFoundError: If either station does not exist.
            RouteError: If the stations are identical or the path calculation fails.
            NoRouteError: If no path satisfies the constraints (e.g. transfer limit).
        """
        start = self.network.resolve_station(start_name)
        if start is None:
            raise StationNotFoundError(
                f"Starting station '{start_name}' does not exist, please check the station name"
            )
        end = self.network.resolve_station(end_name)
        if end is None:
            raise StationNotFoundError(
                f"Ending station '{end_name}' does not exist, please check the station name"
            )
        if start == end:
            raise RouteError("Starting station cannot be the same as the ending station")

        src_num = self.network.get_station_number(start)
        dst_num = self.network.get_station_number(end)
        try:
            finder = ShortestPath(self.network.graph, src_num, self.config)
        except ValueError as exc:
            raise RouteError(f"path calculation failed: {exc}") from exc

        if not finder.has_path_to(dst_num):
            if self.config.max_transfers is not None:
                raise NoRouteError(
                    f"No route from '{start}' to '{end}' within {self.config.max_transfers} transfer(s)"
                )
            raise NoRouteError(f"No route found from '{start}' to '{end}'")

        nodes, edges = finder.path_with_edges(dst_num)
        names = [self.network.get_station_name(n) for n in nodes]
        segments, transfers, lines = self._build_segments(names, edges)
        distance = float(sum(edge.weight for edge in edges))
        transfer_count = len(transfers)
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)

        return RouteResult(
            start=start,
            end=end,
            mode=self.config.mode,
            max_transfers=self.config.max_transfers,
            preferred_lines=list(self.config.preferred_lines),
            path=names,
            segments=segments,
            transfers=transfers,
            lines=lines,
            distance_m=distance,
            transfer_count=transfer_count,
            fare=fare,
            estimated_time=estimated,
        )

    @staticmethod
    def _build_segments(names, edges):
        """Group path edges into line segments and identify transfer stations.

        Args:
            names: Station names along the path (length = edges + 1).
            edges: Edges traversed along the path.

        Returns:
            tuple: ``(segments, transfers, lines)``.
        """
        segments = []
        transfers = []
        for index, edge in enumerate(edges):
            if not segments or segments[-1].line != edge.line:
                if segments:
                    transfers.append(
                        TransferRecord(
                            station=names[index],
                            from_line=segments[-1].line,
                            to_line=edge.line,
                        )
                    )
                segments.append(RouteSegment(line=edge.line, stations=[names[index]], distance_m=0.0))
            segment = segments[-1]
            segment.stations.append(names[index + 1])
            segment.distance_m += edge.weight

        lines = []
        for segment in segments:
            if segment.line not in lines:
                lines.append(segment.line)
        return segments, transfers, lines
