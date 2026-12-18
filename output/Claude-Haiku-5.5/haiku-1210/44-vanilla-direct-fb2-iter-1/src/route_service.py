"""Route planning service: input parsing, validation and route assembly."""
from dataclasses import dataclass
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for user-facing query errors."""


class StationNotFoundError(QueryError):
    """A station name does not exist in the system."""


class RouteNotFoundError(QueryError):
    """No route satisfies the query constraints."""


@dataclass
class RouteResult:
    """Result of a route query.

    Attributes:
        start / end: official station names.
        mode: path query mode used.
        max_transfers: transfer limit used (None if unlimited).
        line_preference: list of preferred lines used.
        station_names: ordered station names from start to end.
        edges: models.Edge objects along the path.
        segments: list of dicts {line, from, to, stations, distance_m} grouped by line.
        transfer_details: list of dicts {station, from_line, to_line}.
        lines: unique line names in order of appearance.
        total_distance: travelled distance in meters.
        transfer_count: number of transfers.
        fare: fare in yuan.
        estimated_time: estimated travel time in minutes.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: list
    station_names: list
    edges: list
    segments: list
    transfer_details: list
    lines: list
    total_distance: float
    transfer_count: int
    fare: int
    estimated_time: float


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names."""
    if not isinstance(text, str) or not text.strip():
        raise QueryError(INPUT_FORMAT_MESSAGE)
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    start = parts[0].strip()
    end = parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_query(network, text):
    """Parse and validate a query, returning the official (start, end) station names."""
    start_raw, end_raw = parse_query(text)

    start = network.standardize_station_name(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def _build_segments(station_names, edges):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    if not edges:
        return segments
    seg_start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[seg_start].line:
            seg_edges = edges[seg_start:i]
            segments.append(
                {
                    "line": edges[seg_start].line,
                    "from": station_names[seg_start],
                    "to": station_names[i],
                    "stations": station_names[seg_start:i + 1],
                    "distance_m": float(sum(e.distance for e in seg_edges)),
                }
            )
            seg_start = i
    return segments


def _build_transfers(segments):
    """Describe each transfer station between consecutive line segments."""
    transfers = []
    for k in range(1, len(segments)):
        transfers.append(
            {
                "station": segments[k]["from"],
                "from_line": segments[k - 1]["line"],
                "to_line": segments[k]["line"],
            }
        )
    return transfers


def plan_route(network, start, end, mode=MODE_SHORTEST_DISTANCE,
               max_transfers=None, line_preference=None) -> RouteResult:
    """Compute the optimal route between two stations and assemble the result.

    Raises:
        QueryError (or a subclass) for invalid input, missing stations, unreachable
        routes, or path/fare calculation failures.
    """
    if mode not in VALID_MODES:
        raise QueryError(f"Unknown query mode '{mode}'")
    if max_transfers is not None and max_transfers < 0:
        raise QueryError("Maximum transfer limit must be non-negative")
    preferred = list(line_preference or [])

    std_start = network.standardize_station_name(start)
    if std_start is None:
        raise StationNotFoundError(
            f"Starting station '{start}' does not exist, please check the station name"
        )
    std_end = network.standardize_station_name(end)
    if std_end is None:
        raise StationNotFoundError(
            f"Ending station '{end}' does not exist, please check the station name"
        )
    if std_start == std_end:
        raise QueryError("Starting station cannot be the same as the ending station")

    config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
    try:
        source = network.number_of(std_start)
        target = network.number_of(std_end)
        sp = ShortestPath(network.graph, source, config)
    except (KeyError, ValueError, IndexError, TypeError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(target):
        if max_transfers is not None:
            raise RouteNotFoundError(
                f"No route found between '{std_start}' and '{std_end}' "
                f"within {max_transfers} transfer(s)"
            )
        raise RouteNotFoundError(f"No route found between '{std_start}' and '{std_end}'")

    try:
        node_numbers, edges = sp.path_with_edges(target)
        station_names = [network.name_of(n) for n in node_numbers]
        segments = _build_segments(station_names, edges)
        transfer_details = _build_transfers(segments)
        lines = []
        for segment in segments:
            if segment["line"] not in lines:
                lines.append(segment["line"])
        total_distance = float(sum(e.distance for e in edges))
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    transfer_count = len(transfer_details)
    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=std_start,
        end=std_end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=preferred,
        station_names=station_names,
        edges=edges,
        segments=segments,
        transfer_details=transfer_details,
        lines=lines,
        total_distance=total_distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time=estimated_time,
    )
