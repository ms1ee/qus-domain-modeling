"""Route query service: parses user input, validates stations, runs path search and fares."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from data_manager import SubwayNetwork
from errors import (
    FareCalculationError,
    InputFormatError,
    PathNotFoundError,
    StationNotFoundError,
    SubwayError,
)
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import PathfindingConfig, ShortestPath

INPUT_SEPARATOR = ";"
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


@dataclass
class TransferInfo:
    """A transfer point on a route.

    Attributes:
        station: Name of the interchange station.
        from_line: Line the passenger arrives on.
        to_line: Line the passenger continues on.
    """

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
    line_preference: list[str]
    stations: list[str]
    segments: list[dict]
    lines: list[str]
    transfers: list[TransferInfo]
    distance_m: int
    fare: int
    estimated_minutes: float
    extra: dict = field(default_factory=dict)

    @property
    def transfer_count(self) -> int:
        """Number of transfers on the route."""
        return len(self.transfers)


class SubwayFareService:
    """Coordinates parsing, validation, path search, fare calculation and result assembly."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    @staticmethod
    def parse_query(text: object) -> tuple[str, str]:
        """Split a 'Starting Station; Ending Station' query into its two raw names.

        Raises:
            InputFormatError: If the separator is missing or a name is empty.
        """
        if not isinstance(text, str) or text.count(INPUT_SEPARATOR) != 1:
            raise InputFormatError(INPUT_FORMAT_MESSAGE)
        start_raw, end_raw = (part.strip() for part in text.split(INPUT_SEPARATOR))
        if not start_raw or not end_raw:
            raise InputFormatError(INPUT_FORMAT_MESSAGE)
        return start_raw, end_raw

    def resolve_stations(self, start_raw: str, end_raw: str) -> tuple[str, str]:
        """Standardize both station names and apply logical validation.

        Raises:
            StationNotFoundError: If a station does not exist.
            SubwayError: If the start and end stations are identical.
        """
        start = self.network.find_station(start_raw)
        if start is None:
            raise StationNotFoundError(
                f"Starting station '{start_raw}' does not exist, please check the station name"
            )
        end = self.network.find_station(end_raw)
        if end is None:
            raise StationNotFoundError(
                f"Ending station '{end_raw}' does not exist, please check the station name"
            )
        if start == end:
            raise SubwayError("Starting station cannot be the same as the ending station")
        return start, end

    @staticmethod
    def _summarize_path(names: list[str], edges: list[Edge]) -> tuple[list[dict], list[TransferInfo], list[str]]:
        """Group a path into line segments, transfer records and the list of involved lines."""
        segments: list[dict] = []
        transfers: list[TransferInfo] = []
        lines: list[str] = []
        if not edges:
            return segments, transfers, lines

        current = {"line": edges[0].line, "stations": [names[0], names[1]]}
        for index in range(1, len(edges)):
            edge = edges[index]
            if edge.line == current["line"]:
                current["stations"].append(names[index + 1])
            else:
                segments.append(current)
                transfers.append(TransferInfo(names[index], current["line"], edge.line))
                current = {"line": edge.line, "stations": [names[index], names[index + 1]]}
        segments.append(current)

        for segment in segments:
            if segment["line"] not in lines:
                lines.append(segment["line"])
        return segments, transfers, lines

    def query(self, text: str, config: Optional[PathfindingConfig] = None) -> RouteResult:
        """Run a complete fare query for ``text`` (format 'Start; End').

        Raises:
            InputFormatError, StationNotFoundError, SubwayError: For invalid input.
            PathNotFoundError: If no route satisfies the constraints.
            FareCalculationError: If the fare cannot be computed.
        """
        config = config if config is not None else PathfindingConfig()
        start_raw, end_raw = self.parse_query(text)
        start, end = self.resolve_stations(start_raw, end_raw)

        source = self.network.get_number(start)
        target = self.network.get_number(end)
        search = ShortestPath(self.network.graph, source, config)

        if not search.has_path_to(target):
            message = f"No route found from '{start}' to '{end}'"
            if config.max_transfers is not None:
                message += f" within {config.max_transfers} transfer(s)"
            raise PathNotFoundError(message)

        numbers, edges = search.path_with_edges(target)
        names = [self.network.get_name(number) for number in numbers]
        segments, transfers, lines = self._summarize_path(names, edges)
        distance = sum(edge.distance for edge in edges)

        try:
            fare = Sum_money(distance)
            minutes = calculate_estimated_time(distance, len(transfers))
        except FareCalculationError:
            raise

        return RouteResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=list(config.preferred_lines),
            stations=names,
            segments=segments,
            lines=lines,
            transfers=transfers,
            distance_m=distance,
            fare=fare,
            estimated_minutes=minutes,
        )
