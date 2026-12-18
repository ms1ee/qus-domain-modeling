"""Path query service combining network data, pathfinding, fare and summary.

The service resolves user input to canonical station names, runs the
shortest-path search, derives line segments and transfers, and computes the
fare and estimated travel time.
"""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Base class for errors raised while answering a query."""


class StationNotFoundError(QueryError):
    """A starting or ending station does not exist."""


class PathNotFoundError(QueryError):
    """No path satisfies the query constraints."""


class PathCalculationError(QueryError):
    """An unexpected failure occurred during path computation."""


class FareCalculationError(QueryError):
    """The fare could not be calculated."""


@dataclass
class Transfer:
    """A line change at an interchange station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A contiguous ride on a single line."""

    line: str
    from_station: str
    to_station: str
    stop_count: int
    distance_m: float


@dataclass
class Path:
    """Result of a path query, including summary information."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    station_names: List[str]
    segments: List[LineSegment] = field(default_factory=list)
    transfers: List[Transfer] = field(default_factory=list)
    total_distance_m: float = 0.0
    fare: int = 0
    estimated_time_min: float = 0.0

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance_m / 1000.0

    @property
    def transfer_count(self) -> int:
        """Number of transfers required."""
        return len(self.transfers)

    @property
    def involved_lines(self) -> List[str]:
        """Unique line names in order of first use."""
        seen = []
        for segment in self.segments:
            if segment.line not in seen:
                seen.append(segment.line)
        return seen

    def summary(self) -> dict:
        """Return a dictionary with the key summary fields."""
        return {
            "total_distance_km": round(self.total_distance_km, 3),
            "fare": self.fare,
            "transfer_count": self.transfer_count,
            "estimated_time_minutes": self.estimated_time_min,
        }


class PathQueryService:
    """Answers route and fare queries using a DataManager."""

    def __init__(self, manager) -> None:
        self.manager = manager

    def query(self, start_name: str, end_name: str, config=None) -> Path:
        """Compute the path, fare and summary between two stations.

        Raises:
            StationNotFoundError: If a station name does not exist.
            QueryError: If the stations are identical or the line preference is unknown.
            PathNotFoundError: If no path satisfies the constraints.
            PathCalculationError: On unexpected pathfinding failures.
            FareCalculationError: If the fare cannot be computed.
        """
        config = config if config is not None else PathfindingConfig()

        start = self.manager.find_station(start_name)
        if start is None:
            raise StationNotFoundError(
                f"Starting station '{str(start_name).strip()}' does not exist, "
                "please check the station name")
        end = self.manager.find_station(end_name)
        if end is None:
            raise StationNotFoundError(
                f"Ending station '{str(end_name).strip()}' does not exist, "
                "please check the station name")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        preferences = []
        for line in config.preferred_lines:
            canonical = self.manager.find_line(line)
            if canonical is None:
                raise QueryError(f"Line preference '{line}' does not match any subway line")
            preferences.append(canonical)
        resolved = PathfindingConfig(config.mode, config.max_transfers, preferences)

        try:
            search = ShortestPath(self.manager.graph, self.manager.station_number(start), resolved)
            target = self.manager.station_number(end)
            if not search.is_reachable(target):
                limit = (f" within {resolved.max_transfers} transfer(s)"
                         if resolved.max_transfers is not None else "")
                raise PathNotFoundError(
                    f"No path found from '{start}' to '{end}'{limit}; "
                    "try raising the transfer limit")
            numbers, edges = search.path_with_edges(target)
        except QueryError:
            raise
        except Exception as exc:
            raise PathCalculationError(f"path calculation failed: {exc}") from exc

        names = [self.manager.station_name(n) for n in numbers]
        segments, transfers = self._build_segments(names, edges)
        total = sum(edge.weight for edge in edges)

        try:
            fare = Sum_money(total)
            minutes = calculate_estimated_time(total, len(transfers))
        except Exception as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        return Path(
            start=start,
            end=end,
            mode=resolved.mode,
            max_transfers=resolved.max_transfers,
            line_preference=", ".join(preferences) if preferences else None,
            station_names=names,
            segments=segments,
            transfers=transfers,
            total_distance_m=total,
            fare=fare,
            estimated_time_min=minutes,
        )

    @staticmethod
    def _build_segments(names, edges):
        """Group traversed edges into line segments and derive transfers."""
        segments = []
        transfers = []
        for index, edge in enumerate(edges):
            from_name = names[index]
            to_name = names[index + 1]
            if segments and segments[-1].line == edge.line:
                segment = segments[-1]
                segment.to_station = to_name
                segment.stop_count += 1
                segment.distance_m += edge.weight
            else:
                if segments:
                    transfers.append(Transfer(
                        station_name=from_name,
                        from_line=segments[-1].line,
                        to_line=edge.line,
                    ))
                segments.append(LineSegment(
                    line=edge.line,
                    from_station=from_name,
                    to_station=to_name,
                    stop_count=1,
                    distance_m=edge.weight,
                ))
        return segments, transfers
