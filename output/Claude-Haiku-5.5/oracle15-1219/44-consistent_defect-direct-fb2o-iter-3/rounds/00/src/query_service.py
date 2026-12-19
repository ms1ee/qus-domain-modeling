"""
Query service: parses user input, resolves stations, computes the route,
fare and summary information, and packages everything in a QueryResult.
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import NoPathError, PathfindingConfig, ShortestPath
from subway_network import StationNotFoundError

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accepts ';' as the documented separator; ',' and full-width forms are also accepted.
_SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")


class InputFormatError(ValueError):
    """Raised when the query text does not match the expected format."""


class QueryError(ValueError):
    """Raised for logical or path-related query failures."""


def parse_query_input(text):
    """
    Split 'Starting Station; Ending Station' into its two parts.

    Returns:
        tuple: (start_text, end_text)

    Raises:
        InputFormatError: If the text is not two non-empty parts.
    """
    if text is None:
        raise InputFormatError(FORMAT_MESSAGE)
    parts = _SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


@dataclass
class QueryResult:
    """All information produced by one path query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    path: List[str]
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float
    lines: List[str]
    segments: List[dict]
    transfers: List[dict]
    notes: List[str] = field(default_factory=list)


def _resolve(network, text, role):
    """Resolve user text to an official station name, returning (name, fuzzy)."""
    return network.resolve_station(text, role)


def _split_segments(names, edges):
    """Group the path into per-line segments and list the transfer stations."""
    segments = []
    transfers = []
    current = [names[0]]
    for index, edge in enumerate(edges):
        current.append(names[index + 1])
        if index + 1 < len(edges) and edges[index + 1].line != edge.line:
            segments.append({"line": edge.line, "stations": current})
            transfers.append({
                "station": names[index + 1],
                "from_line": edge.line,
                "to_line": edges[index + 1].line,
            })
            current = [names[index + 1]]
    segments.append({"line": edges[-1].line, "stations": current})
    return segments, transfers


def run_query(network, start_input, end_input, config=None):
    """
    Compute the route, fare and summary between two stations.

    Args:
        network: subway_network.SubwayNetwork instance.
        start_input: Starting station text (may be approximate).
        end_input: Ending station text (may be approximate).
        config: Optional PathfindingConfig.

    Returns:
        QueryResult

    Raises:
        StationNotFoundError: If a station cannot be resolved.
        QueryError: For identical endpoints, unreachable targets, or
            calculation failures.
    """
    config = config or PathfindingConfig()
    notes = []

    start_name, start_fuzzy = _resolve(network, start_input, "Starting")
    end_name, end_fuzzy = _resolve(network, end_input, "Ending")
    if start_fuzzy:
        notes.append(f"Starting station '{str(start_input).strip()}' matched to nearest station '{start_name}'")
    if end_fuzzy:
        notes.append(f"Ending station '{str(end_input).strip()}' matched to nearest station '{end_name}'")

    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        source = network.number_of(start_name)
        target = network.number_of(end_name)
        shortest = ShortestPath(network.graph, source, config)
    except (KeyError, ValueError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not shortest.has_path_to(target):
        raise QueryError(
            f"No route found between '{start_name}' and '{end_name}' under the current constraints"
        )

    try:
        nodes, edges = shortest.path_with_edges(target)
        distance = shortest.dist_to[target]
        transfer_count = shortest.get_transfer_count(target)
    except NoPathError as exc:
        raise QueryError(str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    names = [network.name_of(n) for n in nodes]
    segments, transfers = _split_segments(names, edges)
    for transfer in transfers:
        transfer["lines"] = network.lines_of(transfer["station"])

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return QueryResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        path=names,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        lines=lines,
        segments=segments,
        transfers=transfers,
        notes=notes,
    )
