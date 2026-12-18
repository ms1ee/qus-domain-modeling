"""Query orchestration: input parsing, validation, routing, and fare results."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from models import (
    InvalidQueryError,
    NoPathError,
    StationNotFoundError,
    SubwayError,
    SubwayNetwork,
)
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath

FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
_SEPARATORS = re.compile(r"[;\uff1b,\uff0c]")


@dataclass
class LineSegment:
    """A run of consecutive stations travelled on one line."""

    line: str
    start: str
    end: str
    stops: int


@dataclass
class TransferInfo:
    """A station where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str
    station_lines: list = field(default_factory=list)


@dataclass
class QueryResult:
    """Full result of a single route query."""

    start: str
    end: str
    mode: str
    max_transfers: int | None
    line_preference: list
    stations: list
    distance_meters: float
    transfer_count: int
    fare: int
    estimated_time_minutes: float
    lines: list
    transfers: list
    segments: list

    @property
    def distance_km(self) -> float:
        """Total distance in kilometers, rounded to two decimals."""
        return round(self.distance_meters / 1000.0, 2)


def parse_query_input(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' string into two names.

    Accepts ';' (also full-width) or ',' (also full-width) as separators.

    Raises:
        InvalidQueryError: if the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InvalidQueryError(FORMAT_ERROR_MESSAGE)
    parts = [part.strip() for part in _SEPARATORS.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InvalidQueryError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(text, network: SubwayNetwork) -> list:
    """Validate a comma-separated list of preferred line names.

    Accepts exact or case-insensitive line names, and bare numbers such as
    ``"1"`` which are interpreted as ``"Line 1"``.

    Raises:
        InvalidQueryError: if any line is unknown.
    """
    if text is None or not str(text).strip():
        return []
    known = network.line_names()
    folded = {name.casefold(): name for name in known}
    result = []
    for raw in str(text).split(","):
        candidate = raw.strip()
        if not candidate:
            continue
        match = folded.get(candidate.casefold())
        if match is None and candidate.isdigit():
            match = folded.get(f"line {candidate}".casefold())
        if match is None:
            raise InvalidQueryError(f"Unknown line '{candidate}'")
        if match not in result:
            result.append(match)
    return result


def run_query(network: SubwayNetwork, start_raw, end_raw,
              mode: str = "shortest_distance", max_transfers=None,
              line_preference=None) -> QueryResult:
    """Validate the query, compute the route, and assemble the result.

    Raises:
        StationNotFoundError: if a station name cannot be resolved.
        InvalidQueryError: for logical or configuration errors.
        NoPathError: if no route satisfies the constraints.
        SubwayError: for fare or path calculation failures.
    """
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")
    if mode not in VALID_MODES:
        raise InvalidQueryError(
            f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")

    preferred = parse_line_preference(line_preference, network)
    config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                               preferred_lines=preferred)

    try:
        source = network.number_of(start)
        target = network.number_of(end)
        solver = ShortestPath(network.graph, source, config)
        numbers, edges = solver.path_with_edges(target)
        transfer_count = solver.get_transfer_count(target)
    except SubwayError:
        raise
    except Exception as exc:
        raise SubwayError(f"Path calculation failed: {exc}") from exc

    if not numbers:
        if max_transfers is not None:
            raise NoPathError(
                f"No route from '{start}' to '{end}' within {max_transfers} transfer(s)")
        raise NoPathError(f"No route found from '{start}' to '{end}'")

    stations = [network.name_of(number) for number in numbers]
    distance = sum(edge.weight for edge in edges)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except Exception as exc:
        raise SubwayError(f"Fare calculation failed: {exc}") from exc

    lines: list[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    segments: list[LineSegment] = []
    transfers: list[TransferInfo] = []
    if edges:
        seg_start = 0
        for i in range(1, len(edges) + 1):
            if i == len(edges) or edges[i].line != edges[seg_start].line:
                seg_line = edges[seg_start].line
                segments.append(LineSegment(seg_line, stations[seg_start],
                                            stations[i], i - seg_start))
                if i < len(edges):
                    station = stations[i]
                    transfers.append(TransferInfo(
                        station=station,
                        from_line=seg_line,
                        to_line=edges[i].line,
                        station_lines=network.lines_of(station),
                    ))
                seg_start = i

    return QueryResult(
        start=start,
        end=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=preferred,
        stations=stations,
        distance_meters=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_minutes=estimated,
        lines=lines,
        transfers=transfers,
        segments=segments,
    )
