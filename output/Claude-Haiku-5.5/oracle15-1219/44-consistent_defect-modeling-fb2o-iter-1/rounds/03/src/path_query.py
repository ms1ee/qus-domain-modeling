"""Path query orchestration: input parsing, station resolution, path search and fare calculation."""

import re
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Base class for query errors shown to the user."""


class InputFormatError(QueryError):
    """Raised when the input does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """Raised when a station name cannot be resolved."""


class SameStationError(QueryError):
    """Raised when the start and end stations are identical."""


class PathNotFoundError(QueryError):
    """Raised when no path satisfies the query constraints."""


class FareCalculationError(QueryError):
    """Raised when the fare cannot be calculated."""


_SEPARATOR_PATTERN = re.compile(r"[;；,，]")


def parse_query_input(text):
    """Parse 'Starting Station; Ending Station' into two station names.

    Both ';' and ',' (including full-width forms) are accepted as separators.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if text is None or not text.strip():
        raise InputFormatError(message)
    parts = _SEPARATOR_PATTERN.split(text)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(message)
    return parts[0].strip(), parts[1].strip()


@dataclass
class TransferInfo:
    """A transfer point on the route."""

    station: str
    from_line: str
    to_line: str
    lines: list = field(default_factory=list)


@dataclass
class LineSegment:
    """A maximal run of consecutive stations travelled on one line."""

    line: str
    start_station: str
    end_station: str
    stations: list = field(default_factory=list)
    distance_m: float = 0.0


@dataclass
class QueryResult:
    """Complete result of a path query."""

    start_station: str
    end_station: str
    start_exact: bool
    end_exact: bool
    start_input: str
    end_input: str
    mode: str
    max_transfers: object
    line_preference: list
    stations: list
    distance_m: float
    fare_yuan: int
    transfer_count: int
    transfers: list
    segments: list
    estimated_time_minutes: float
    involved_lines: list


def _find_transfers(names, edges):
    """Identify transfer stations along a path."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            from_line = edges[i - 1].line
            to_line = edges[i].line
            transfers.append(TransferInfo(
                station=names[i],
                from_line=from_line,
                to_line=to_line,
                lines=sorted({from_line, to_line}),
            ))
    return transfers


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start_idx].line:
            seg_edges = edges[start_idx:i]
            segments.append(LineSegment(
                line=seg_edges[0].line,
                start_station=names[start_idx],
                end_station=names[i],
                stations=names[start_idx:i + 1],
                distance_m=sum(e.weight for e in seg_edges),
            ))
            start_idx = i
    return segments


class PathQueryService:
    """Runs path queries against a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def query(self, start_input, end_input, mode="shortest_distance",
              max_transfers=None, line_preference=None):
        """Execute a path query.

        Args:
            start_input: Starting station name as entered by the user.
            end_input: Ending station name as entered by the user.
            mode: Query mode (see PathfindingConfig.MODES).
            max_transfers: Maximum number of transfers, or None.
            line_preference: List of preferred line names, or None.

        Returns:
            QueryResult

        Raises:
            QueryError: For any user-facing query failure.
        """
        try:
            start, start_exact = self.network.resolve_station(start_input)
            end, end_exact = self.network.resolve_station(end_input)
        except ValueError as exc:
            raise StationNotFoundError(str(exc)) from exc

        if start == end:
            raise SameStationError("Starting station cannot be the same as the ending station")

        preferences = list(line_preference) if line_preference else []
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferences)
        try:
            config.validate()
        except ValueError as exc:
            raise QueryError(str(exc)) from exc

        try:
            source_no = self.network.get_station_number(start)
            target_no = self.network.get_station_number(end)
            search = ShortestPath(self.network.graph, source_no, config)
            if not search.has_path_to(target_no):
                if max_transfers is not None:
                    raise PathNotFoundError(
                        f"No path found from '{start}' to '{end}' within {max_transfers} transfer(s)"
                    )
                raise PathNotFoundError(f"No path found from '{start}' to '{end}'")
            numbers, edges = search.path_with_edges(target_no)
        except QueryError:
            raise
        except Exception as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        names = [self.network.get_station_name(n) for n in numbers]
        distance = sum(edge.weight for edge in edges)
        transfers = _find_transfers(names, edges)
        transfer_count = len(transfers)

        try:
            fare = Sum_money(distance)
        except Exception as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

        segments = _build_segments(names, edges)
        estimated = calculate_estimated_time(distance, transfer_count)
        involved = sorted({segment.line for segment in segments})

        return QueryResult(
            start_station=start,
            end_station=end,
            start_exact=start_exact,
            end_exact=end_exact,
            start_input=str(start_input).strip(),
            end_input=str(end_input).strip(),
            mode=mode,
            max_transfers=max_transfers,
            line_preference=preferences,
            stations=names,
            distance_m=distance,
            fare_yuan=fare,
            transfer_count=transfer_count,
            transfers=transfers,
            segments=segments,
            estimated_time_minutes=estimated,
            involved_lines=involved,
        )
