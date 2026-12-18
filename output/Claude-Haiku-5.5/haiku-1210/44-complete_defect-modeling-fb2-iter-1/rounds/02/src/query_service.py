"""Query service: combines the network, path search and fare calculation."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from .fare_calculator import Sum_money, calculate_estimated_time
from .pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


class QueryError(Exception):
    """Raised for invalid queries (same start/end station, calculation failures)."""


@dataclass
class TransferInfo:
    """A station where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str
    station_lines: List[str] = field(default_factory=list)


@dataclass
class LineSegment:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    station_count: int
    distance_m: float


@dataclass
class PathSummary:
    """Key figures extracted from a query result."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class QueryResult:
    """Complete result of a single path and fare query."""

    start_station: str
    end_station: str
    timestamp: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    stations: List[str]
    total_distance_m: float
    fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
    transfers: List[TransferInfo]
    lines: List[str]
    segments: List[LineSegment]

    @property
    def total_distance_km(self):
        return self.total_distance_m / 1000.0

    def summary(self):
        """Return the key figures of this query as a PathSummary."""
        return PathSummary(
            total_distance_km=round(self.total_distance_km, 3),
            total_fare_yuan=self.fare_yuan,
            transfer_count=self.transfer_count,
            estimated_time_minutes=self.estimated_time_minutes,
        )

    def to_dict(self):
        """Return a JSON-serialisable representation of this query result."""
        return {
            "query": {
                "start_station": self.start_station,
                "end_station": self.end_station,
                "timestamp": self.timestamp,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": list(self.line_preference),
            },
            "path": list(self.stations),
            "distance_meters": round(self.total_distance_m, 1),
            "distance_km": round(self.total_distance_km, 3),
            "fare_yuan": self.fare_yuan,
            "estimated_time_minutes": self.estimated_time_minutes,
            "transfer_count": self.transfer_count,
            "lines": list(self.lines),
            "transfers": [
                {
                    "station": t.station,
                    "from_line": t.from_line,
                    "to_line": t.to_line,
                    "lines_at_station": list(t.station_lines),
                }
                for t in self.transfers
            ],
            "segments": [
                {
                    "line": s.line,
                    "start": s.start,
                    "end": s.end,
                    "station_count": s.station_count,
                    "distance_meters": round(s.distance_m, 1),
                }
                for s in self.segments
            ],
        }


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    if not edges:
        return segments
    current_line = edges[0].line
    start_index = 0
    distance = 0.0
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(LineSegment(
                line=current_line,
                start=names[start_index],
                end=names[index],
                station_count=index - start_index + 1,
                distance_m=distance,
            ))
            current_line = edge.line
            start_index = index
            distance = 0.0
        distance += edge.weight
    segments.append(LineSegment(
        line=current_line,
        start=names[start_index],
        end=names[len(edges)],
        station_count=len(edges) - start_index + 1,
        distance_m=distance,
    ))
    return segments


def _build_transfers(names, edges, network):
    """Identify transfer stations along the path."""
    transfers = []
    for index in range(1, len(edges)):
        previous, following = edges[index - 1], edges[index]
        if previous.line != following.line:
            station = names[index]
            transfers.append(TransferInfo(
                station=station,
                from_line=previous.line,
                to_line=following.line,
                station_lines=network.get_station_lines(station),
            ))
    return transfers


def _unique_lines(edges):
    """Return the lines used by the path, in order of first appearance."""
    result = []
    for edge in edges:
        if edge.line not in result:
            result.append(edge.line)
    return result


class QueryService:
    """Runs path and fare queries against a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def query(self, start, end, config=None):
        """Compute the route, distance, fare and time between two stations."""
        config = config if config is not None else PathfindingConfig()
        network = self.network

        start_name = network.resolve_station_name(start)
        end_name = network.resolve_station_name(end)
        if start_name == end_name:
            raise QueryError("Starting station cannot be the same as the ending station")

        source = network.get_station_number(start_name)
        target = network.get_station_number(end_name)

        try:
            search = ShortestPath(network.graph, source, config)
            if not search.has_path_to(target):
                raise PathNotFoundError(
                    f"No route found from '{start_name}' to '{end_name}' "
                    "under the current constraints"
                )
            nodes, edges = search.path_with_edges(target)
            transfer_count = search.get_transfer_count(target)
            distance = search.dist_to[target]
        except PathNotFoundError:
            raise
        except (ValueError, KeyError) as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        try:
            fare = Sum_money(distance)
        except ValueError as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        try:
            minutes = calculate_estimated_time(distance, transfer_count)
        except ValueError as exc:
            raise QueryError(f"Time estimation failed: {exc}") from exc

        names = [network.station_name(n) for n in nodes]
        return QueryResult(
            start_station=start_name,
            end_station=end_name,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=list(config.preferred_lines),
            stations=names,
            total_distance_m=round(distance, 1),
            fare_yuan=fare,
            transfer_count=transfer_count,
            estimated_time_minutes=minutes,
            transfers=_build_transfers(names, edges, network),
            lines=_unique_lines(edges),
            segments=_build_segments(names, edges),
        )
