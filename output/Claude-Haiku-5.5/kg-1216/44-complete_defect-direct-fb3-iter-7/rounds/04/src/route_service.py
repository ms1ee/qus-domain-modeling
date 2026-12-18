"""Route query service: combines path search, fare and time estimation."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base class for route query errors."""


class InvalidStationError(RouteError):
    """Raised when a station name does not match any official station."""

    def __init__(self, role, name):
        super().__init__(f"{role} station '{name}' does not exist, please check the station name")
        self.role = role
        self.station_name = name


class SameStationError(RouteError):
    """Raised when the starting and ending stations are the same."""


class RouteNotFoundError(RouteError):
    """Raised when no path exists under the current constraints."""


class FareCalculationError(RouteError):
    """Raised when the fare or time cannot be calculated."""


@dataclass
class LineSegment:
    """A contiguous ride on one line: ``stations`` runs from boarding to alighting."""
    line: str
    stations: List[str]


@dataclass
class TransferInfo:
    """A transfer at ``station`` from ``from_line`` to ``to_line``."""
    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete result of a route query."""
    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    segments: List[LineSegment]
    transfers: List[TransferInfo]
    distance_m: float
    fare: int
    transfer_count: int
    estimated_time_min: float
    _extra: dict = field(default_factory=dict, repr=False)

    @property
    def involved_lines(self):
        """Unique line names in the order they are used."""
        result = []
        for segment in self.segments:
            if segment.line not in result:
                result.append(segment.line)
        return result


def build_segments(names, edges):
    """Group a station sequence and its edges into per-line segments."""
    segments = []
    if not edges:
        return segments
    current = [names[0]]
    for idx, edge in enumerate(edges):
        current.append(names[idx + 1])
        next_line = edges[idx + 1].line if idx + 1 < len(edges) else None
        if next_line is not None and next_line != edge.line:
            segments.append(LineSegment(edge.line, current))
            current = [names[idx + 1]]
    segments.append(LineSegment(edges[-1].line, current))
    return segments


def find_transfers(names, edges):
    """Return the transfer points where consecutive edges use different lines."""
    transfers = []
    for idx in range(len(edges) - 1):
        if edges[idx].line != edges[idx + 1].line:
            transfers.append(TransferInfo(names[idx + 1], edges[idx].line, edges[idx + 1].line))
    return transfers


class RouteService:
    """Answers route queries against a ``SubwayNetwork``."""

    def __init__(self, network):
        self.network = network

    def resolve_station(self, name, role):
        """Standardize a station name or raise ``InvalidStationError``."""
        std = self.network.standardize_station(name)
        if std is None:
            raise InvalidStationError(role, name)
        return std

    def query(self, start_name, end_name, config=None):
        """Compute the optimal route between two stations.

        Args:
            start_name: Starting station name (case-insensitive, whitespace-tolerant).
            end_name: Ending station name.
            config: ``PathfindingConfig`` (defaults to shortest distance, no limits).

        Returns:
            RouteResult: The computed route with fare and summary information.

        Raises:
            InvalidStationError, SameStationError, RouteNotFoundError,
            FareCalculationError: On the corresponding failure.
        """
        config = config or PathfindingConfig()
        start = self.resolve_station(start_name, "Starting")
        end = self.resolve_station(end_name, "Ending")
        if start == end:
            raise SameStationError("Starting station cannot be the same as the ending station")

        source = self.network.get_station_number(start)
        target = self.network.get_station_number(end)
        shortest = ShortestPath(self.network.graph, source, config)
        if target not in shortest.dist_to:
            raise RouteNotFoundError(
                f"No route found between '{start}' and '{end}' under the current constraints")

        vertex_ids, edges = shortest.path_with_edges(target)
        names = [self.network.get_station_name(v) for v in vertex_ids]
        segments = build_segments(names, edges)
        transfers = find_transfers(names, edges)
        distance = shortest.dist_to[target]
        transfer_count = shortest.get_transfer_count(target)

        try:
            fare = Sum_money(distance)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation error: {exc}") from exc
        try:
            estimated = calculate_estimated_time(distance, transfer_count)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Time estimation error: {exc}") from exc

        return RouteResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=list(config.preferred_lines),
            stations=names,
            segments=segments,
            transfers=transfers,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_time_min=estimated,
        )
