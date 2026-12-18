"""Query service: input parsing, name standardization, path and fare computation.

This module glues the graph, the shortest-path algorithm, the fare calculator
and the reporting layer together for a single user query.
"""

import difflib
import re
from dataclasses import dataclass, field

from fare_calculator import FareError, Sum_money, calculate_estimated_time
from pathfinding import NoPathError, PathfindingConfig, ShortestPath

INPUT_SEPARATOR = ";"
FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)


class QueryError(Exception):
    """Base class for query-related errors shown to the user."""


class InputFormatError(QueryError):
    """Raised when the query text does not match 'Start; End'."""


class UnknownStationError(QueryError):
    """Raised when a station name cannot be matched to an official name."""


class SameStationError(QueryError):
    """Raised when start and end stations are identical."""


@dataclass
class Transfer:
    """A line change at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class PathSummary:
    """Key figures extracted from a computed path."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Segment:
    """A contiguous ride on one line."""

    line: str
    from_station: str
    to_station: str
    stations: list = field(default_factory=list)
    distance_m: float = 0.0


@dataclass
class Path:
    """Result of a route query."""

    station_names: list
    edges: list
    total_distance_m: float
    transfer_count: int
    transfers: list
    involved_lines: list
    fare: int
    estimated_time_minutes: float
    summary: PathSummary

    def segments(self):
        """Group consecutive edges by line into Segment objects."""
        result = []
        names = self.station_names
        index = 0
        while index < len(self.edges):
            line = self.edges[index].line
            end = index
            distance = 0.0
            while end < len(self.edges) and self.edges[end].line == line:
                distance += self.edges[end].distance
                end += 1
            result.append(
                Segment(
                    line=line,
                    from_station=names[index],
                    to_station=names[end],
                    stations=names[index : end + 1],
                    distance_m=distance,
                )
            )
            index = end
        return result


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        InputFormatError: If the separator is missing/duplicated or a name is empty.
    """
    if not isinstance(text, str) or text.count(INPUT_SEPARATOR) != 1:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    parts = [part.strip() for part in text.split(INPUT_SEPARATOR, 1)]
    if not parts[0] or not parts[1]:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def _normalize(name):
    """Normalize a name for lenient matching (ignores whitespace and case)."""
    return re.sub(r"\s+", "", name).lower()


class RouteService:
    """Answers route queries over a subway Graph."""

    def __init__(self, graph):
        self.graph = graph
        self._official_names = graph.station_names()
        self._official_set = set(self._official_names)
        self._lookup = {_normalize(name): name for name in self._official_names}

    def standardize(self, raw_name, label):
        """Map user input to an official station name.

        Args:
            raw_name: The name typed by the user.
            label: 'Starting' or 'Ending', used in error messages.

        Raises:
            UnknownStationError: If no official name matches.
        """
        if raw_name in self._official_set:
            return raw_name
        normalized = _normalize(raw_name)
        if normalized in self._lookup:
            return self._lookup[normalized]
        message = f"{label} station '{raw_name}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(
            raw_name, self._official_names, n=3, cutoff=0.5
        )
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise UnknownStationError(message)

    def _find_transfers(self, names, edges):
        transfers = []
        for index in range(len(edges) - 1):
            if edges[index].line != edges[index + 1].line:
                transfers.append(
                    Transfer(
                        station_name=names[index + 1],
                        from_line=edges[index].line,
                        to_line=edges[index + 1].line,
                    )
                )
        return transfers

    def query(self, start_raw, end_raw, config=None):
        """Compute the route and fare between two stations.

        Raises:
            InputFormatError, UnknownStationError, SameStationError: On bad input.
            NoPathError: If no route satisfies the constraints.
            QueryError: If path or fare computation fails.
        """
        start = self.standardize(start_raw, "Starting")
        end = self.standardize(end_raw, "Ending")
        if start == end:
            raise SameStationError(
                "Starting station cannot be the same as the ending station"
            )

        config = config or PathfindingConfig()
        source_number = self.graph.station_to_number[start]
        target_number = self.graph.station_to_number[end]

        try:
            finder = ShortestPath(self.graph, source_number, config)
            if not finder.has_path(target_number):
                raise NoPathError(f"no path from '{start}' to '{end}'")
            node_numbers, edges = finder.path_with_edges(target_number)
            transfer_count = finder.get_transfer_count(target_number)
        except NoPathError:
            raise
        except (KeyError, ValueError) as exc:
            raise QueryError(f"path calculation failed: {exc}") from exc

        names = [self.graph.number_to_station[n] for n in node_numbers]
        total_distance = float(sum(edge.distance for edge in edges))
        transfers = self._find_transfers(names, edges)

        involved_lines = []
        for edge in edges:
            if edge.line not in involved_lines:
                involved_lines.append(edge.line)

        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, transfer_count)
        except FareError as exc:
            raise QueryError(f"fare calculation failed: {exc}") from exc

        summary = PathSummary(
            total_distance_km=round(total_distance / 1000.0, 3),
            total_fare=fare,
            transfer_count=transfer_count,
            estimated_time_minutes=estimated,
        )
        return Path(
            station_names=names,
            edges=edges,
            total_distance_m=total_distance,
            transfer_count=transfer_count,
            transfers=transfers,
            involved_lines=involved_lines,
            fare=fare,
            estimated_time_minutes=estimated,
            summary=summary,
        )
