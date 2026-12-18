"""Route query service: connects station input, path search, fare and time estimation."""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork, SubwayNetworkError

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class RouteQueryError(Exception):
    """Raised for any user-facing failure while answering a route query."""


@dataclass
class Segment:
    """A continuous ride on one line."""

    line: str
    start_station: str
    end_station: str
    distance_m: int


@dataclass
class TransferPoint:
    """A station where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete answer to a route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    segments: List[Segment]
    transfers: List[TransferPoint]
    involved_lines: List[str] = field(default_factory=list)
    distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_minutes: float = 0.0


class RouteService:
    """Answers route queries against a SubwayNetwork."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    @staticmethod
    def parse_query(text: str) -> Tuple[str, str]:
        """Split 'Starting Station; Ending Station' into its two parts.

        Both ';' and the full-width '；' are accepted as separators.

        Raises:
            RouteQueryError: if the format is not valid.
        """
        if not isinstance(text, str):
            raise RouteQueryError(INPUT_FORMAT_MESSAGE)
        parts = text.replace("；", ";").split(";")
        if len(parts) != 2:
            raise RouteQueryError(INPUT_FORMAT_MESSAGE)
        start, end = parts[0].strip(), parts[1].strip()
        if not start or not end:
            raise RouteQueryError(INPUT_FORMAT_MESSAGE)
        return start, end

    def resolve_station(self, name: str, role: str = "Starting") -> str:
        """Return the official station name for user input.

        Raises:
            RouteQueryError: if the station does not exist.
        """
        canonical = self.network.canonical_station_name(name)
        if canonical is None:
            raise RouteQueryError(
                f"{role} station '{str(name).strip()}' does not exist, please check the station name")
        return canonical

    def query(self, start: str, end: str, config: Optional[PathfindingConfig] = None) -> RouteResult:
        """Compute the optimal route, fare and summary between two stations.

        Raises:
            RouteQueryError: for invalid input, unreachable routes, or calculation failures.
        """
        config = config or PathfindingConfig()
        start_name = self.resolve_station(start, "Starting")
        end_name = self.resolve_station(end, "Ending")
        if start_name == end_name:
            raise RouteQueryError("Starting station cannot be the same as the ending station")

        try:
            source = self.network.get_station_number(start_name)
            target = self.network.get_station_number(end_name)
            sp = ShortestPath(self.network.graph, source, config)
        except (ValueError, SubwayNetworkError) as exc:
            raise RouteQueryError(f"Path calculation failed: {exc}") from exc

        if not sp.has_path(target):
            limit = config.max_transfers
            hint = f" (maximum transfers: {limit})" if limit is not None else ""
            raise RouteQueryError(
                f"No route found from '{start_name}' to '{end_name}' under current settings{hint}")

        vertices, edges = sp.path_with_edges(target)
        names = [self.network.get_station_name(v) for v in vertices]
        distance = sum(edge.distance for edge in edges)
        transfer_count = sp.get_transfer_count(target)

        segments = self._build_segments(names, edges)
        transfers = self._build_transfers(names, edges)
        involved: List[str] = []
        for seg in segments:
            if seg.line not in involved:
                involved.append(seg.line)

        try:
            fare = Sum_money(distance)
            minutes = calculate_estimated_time(distance, transfer_count)
        except (TypeError, ValueError) as exc:
            raise RouteQueryError(f"Fare calculation failed: {exc}") from exc

        return RouteResult(
            start=start_name,
            end=end_name,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=list(config.preferred_lines),
            stations=names,
            segments=segments,
            transfers=transfers,
            involved_lines=involved,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_minutes=minutes,
        )

    @staticmethod
    def _build_segments(names: List[str], edges: list) -> List[Segment]:
        """Group consecutive edges on the same line into segments."""
        segments: List[Segment] = []
        if not edges:
            return segments
        seg_line = edges[0].line
        seg_begin = 0
        seg_distance = 0
        for i, edge in enumerate(edges):
            if edge.line != seg_line:
                segments.append(Segment(seg_line, names[seg_begin], names[i], seg_distance))
                seg_line = edge.line
                seg_begin = i
                seg_distance = 0
            seg_distance += edge.distance
        segments.append(Segment(seg_line, names[seg_begin], names[len(edges)], seg_distance))
        return segments

    @staticmethod
    def _build_transfers(names: List[str], edges: list) -> List[TransferPoint]:
        """Identify interchange stations where the line changes."""
        transfers: List[TransferPoint] = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                transfers.append(TransferPoint(names[i], edges[i - 1].line, edges[i].line))
        return transfers
