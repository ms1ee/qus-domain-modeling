"""Route query service: runs the path search and assembles route results."""

from dataclasses import dataclass
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from network import StationNotFoundError
from pathfinding import PathfindingConfig, ShortestPath


class RouteQueryError(Exception):
    """Base error for route queries."""


class NoRouteError(RouteQueryError):
    """Raised when no route satisfies the query constraints."""


class FareCalculationError(RouteQueryError):
    """Raised when the fare cannot be calculated for a route."""


@dataclass
class Segment:
    """A contiguous ride on a single line."""

    line: str
    stations: List[str]
    distance_m: float


@dataclass
class Transfer:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    segments: List[Segment]
    transfers: List[Transfer]
    lines: List[str]
    total_distance_m: float
    fare_yuan: int
    estimated_time_minutes: float

    @property
    def transfer_count(self):
        return len(self.transfers)

    def to_summary(self):
        """Return a PathSummary derived from this route."""
        return PathSummary(
            total_distance_km=self.total_distance_m / 1000.0,
            total_fare_yuan=self.fare_yuan,
            transfer_count=self.transfer_count,
            estimated_time_minutes=self.estimated_time_minutes,
        )


class RouteService:
    """Computes complete route results between two stations."""

    def __init__(self, network):
        self._network = network

    def find_route(self, start_name, end_name, config=None):
        """Compute the optimal route between two stations.

        Raises:
            RouteQueryError: On invalid stations, same start/end, path errors,
                or fare errors.
            NoRouteError: If no route satisfies the constraints.
        """
        config = config if config is not None else PathfindingConfig()
        if start_name == end_name:
            raise RouteQueryError("Starting station cannot be the same as the ending station")
        try:
            src = self._network.get_station_number(start_name)
            dst = self._network.get_station_number(end_name)
        except StationNotFoundError as exc:
            raise RouteQueryError(str(exc)) from exc

        try:
            finder = ShortestPath(self._network.graph, src, config)
        except ValueError as exc:
            raise RouteQueryError(f"Path calculation failed: {exc}") from exc

        if not finder.has_path_to(dst):
            raise NoRouteError(
                f"No route found from '{start_name}' to '{end_name}' under the given constraints"
            )

        numbers, edges = finder.path_with_edges(dst)
        names = [self._network.station_name(n) for n in numbers]
        segments = self._build_segments(names, edges)
        transfers = [
            Transfer(station=a.stations[-1], from_line=a.line, to_line=b.line)
            for a, b in zip(segments, segments[1:])
        ]
        lines = []
        for segment in segments:
            if segment.line not in lines:
                lines.append(segment.line)

        total = float(sum(edge.weight for edge in edges))
        try:
            fare = Sum_money(total)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc
        try:
            minutes = calculate_estimated_time(total, len(transfers))
        except (TypeError, ValueError) as exc:
            raise RouteQueryError(f"Time estimation failed: {exc}") from exc

        return RouteResult(
            start=start_name,
            end=end_name,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=list(config.preferred_lines),
            stations=names,
            segments=segments,
            transfers=transfers,
            lines=lines,
            total_distance_m=total,
            fare_yuan=fare,
            estimated_time_minutes=minutes,
        )

    @staticmethod
    def _build_segments(names, edges):
        """Group consecutive edges by line into segments."""
        segments = []
        index = 0
        while index < len(edges):
            line = edges[index].line
            end = index
            distance = 0.0
            while end < len(edges) and edges[end].line == line:
                distance += edges[end].weight
                end += 1
            segments.append(Segment(line=line, stations=names[index:end + 1], distance_m=distance))
            index = end
        return segments
