"""Query orchestration: input parsing, station resolution, path search, fare and summary."""

import re
from dataclasses import dataclass, field
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import MODE_COMPREHENSIVE, PathfindingConfig, ShortestPath

# Accepts the comma separator from the specification as well as ';' and full-width variants.
_SEPARATOR_PATTERN = re.compile(r"[,;，；]")


class InputFormatError(ValueError):
    """Raised when the query text is not in 'Starting Station; Ending Station' format."""


class PathCalculationError(RuntimeError):
    """Raised when the path computation fails unexpectedly."""


class FareCalculationError(RuntimeError):
    """Raised when the fare computation fails unexpectedly."""


@dataclass
class QueryResult:
    """Result of one fare/path query."""

    origin: str
    destination: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    found: bool = False
    station_names: list = field(default_factory=list)   # origin -> destination
    edges: list = field(default_factory=list)           # travel order
    distance_m: float = 0.0
    fare: Optional[int] = None
    transfer_count: int = 0
    transfers: list = field(default_factory=list)       # dicts: station, from_line, to_line
    segments: list = field(default_factory=list)        # dicts: line, stations
    lines: list = field(default_factory=list)
    estimated_time_min: float = 0.0
    notes: list = field(default_factory=list)


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two raw station names.

    Raises:
        InputFormatError: if the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError("empty input")
    parts = _SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError("expected exactly one separator")
    origin, destination = parts[0].strip(), parts[1].strip()
    if not origin or not destination:
        raise InputFormatError("station name missing")
    return origin, destination


def run_query(network, origin_raw, destination_raw, mode=MODE_COMPREHENSIVE,
              max_transfers=None, line_preference=None):
    """Execute a single fare/path query.

    Raises:
        ValueError: for logical errors such as identical start and end stations.
        PathCalculationError: if the path search fails.
        FareCalculationError: if the fare computation fails.
    """
    origin, origin_exact = network.resolve_station(origin_raw)
    destination, destination_exact = network.resolve_station(destination_raw)

    notes = []
    if not origin_exact:
        notes.append(
            f"Starting station '{origin_raw}' does not exist exactly; "
            f"matched to nearest station '{origin}'"
        )
    if not destination_exact:
        notes.append(
            f"Ending station '{destination_raw}' does not exist exactly; "
            f"matched to nearest station '{destination}'"
        )
    if origin == destination:
        raise ValueError("Starting station cannot be the same as the ending station")

    preferred = [line_preference] if line_preference else []
    config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
    result = QueryResult(
        origin=origin,
        destination=destination,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=line_preference,
        notes=notes,
    )

    try:
        source_number = network.station_to_number[origin]
        target_number = network.station_to_number[destination]
        search = ShortestPath(network.graph, source_number, config)
        backtrack_nodes, backtrack_edges = search.path_with_edges(target_number)
        transfer_count = search.get_transfer_count(target_number)
    except Exception as exc:  # noqa: BLE001 - convert any search failure into a domain error
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    if not backtrack_nodes:
        notes.append(f"No route found from '{origin}' to '{destination}'")
        return result

    # Path search returns target-first order; convert to travel order (origin first).
    nodes = list(reversed(backtrack_nodes))
    edges = list(reversed(backtrack_edges))
    names = [network.number_to_station[number] for number in nodes]
    distance = sum(edge.distance for edge in edges)

    try:
        fare = Sum_money(distance)
    except Exception as exc:  # noqa: BLE001
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    transfers = []
    for index in range(1, len(edges)):
        previous, current = edges[index - 1], edges[index]
        if previous.line != current.line:
            transfers.append(
                {
                    "station": names[index],
                    "from_line": previous.line,
                    "to_line": current.line,
                }
            )

    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({"line": edge.line, "stations": [names[index]]})
        segments[-1]["stations"].append(names[index + 1])

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    result.found = True
    result.station_names = names
    result.edges = edges
    result.distance_m = distance
    result.fare = fare
    result.transfer_count = transfer_count
    result.transfers = transfers
    result.segments = segments
    result.lines = lines
    result.estimated_time_min = calculate_estimated_time(distance, transfer_count)
    return result
