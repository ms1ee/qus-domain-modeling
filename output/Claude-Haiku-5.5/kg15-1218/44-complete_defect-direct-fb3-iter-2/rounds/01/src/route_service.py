"""Query service: input parsing, station validation, route and fare computation."""

from __future__ import annotations

import difflib
from typing import Any, Dict, List, Tuple

from src.fare_calculator import Sum_money, calculate_estimated_time
from src.models import SubwayNetwork
from src.pathfinding import PathfindingConfig, ShortestPath

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for all user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """A station name does not exist in the network."""


class LogicError(QueryError):
    """The query is logically invalid (e.g. identical start and end)."""


class PathNotFoundError(QueryError):
    """No route satisfies the query constraints."""


class CalculationError(QueryError):
    """An unexpected failure occurred during path or fare calculation."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two raw station names.

    Both ASCII ';' and full-width '；' are accepted as separators.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    normalized = text.replace("\uff1b", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


def resolve_station(network: SubwayNetwork, raw_name: str, role: str) -> str:
    """Standardize a station name against official names.

    Accepts an exact name, or the name with a trailing '站' suffix removed.

    Args:
        network: The subway network.
        raw_name: Name entered by the user.
        role: 'Starting' or 'Ending', used in error messages.

    Raises:
        StationNotFoundError: If no official station matches.
    """
    name = raw_name.strip()
    if network.has_station(name):
        return name
    if name.endswith("站") and network.has_station(name[:-1]):
        return name[:-1]

    suggestions = difflib.get_close_matches(name, network.all_stations(), n=3, cutoff=0.6)
    message = f"{role} station '{raw_name}' does not exist, please check the station name"
    if suggestions:
        message += f" (did you mean: {', '.join(suggestions)}?)"
    raise StationNotFoundError(message)


def run_query(network: SubwayNetwork, text: str, config: PathfindingConfig) -> Dict[str, Any]:
    """Parse, validate and answer one query.

    Returns:
        A result dictionary as produced by ``compute_route``.

    Raises:
        QueryError: On any user-facing error.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise LogicError("Starting station cannot be the same as the ending station")
    return compute_route(network, start, end, config)


def build_segments(names: List[str], edges: List[Any]) -> List[Dict[str, Any]]:
    """Group consecutive edges served by the same line into segments."""
    segments: List[Dict[str, Any]] = []
    current: Dict[str, Any] = {}
    for index, edge in enumerate(edges):
        if not current or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": names[index],
                "to": names[index + 1],
                "stations": [names[index], names[index + 1]],
            }
            segments.append(current)
        else:
            current["to"] = names[index + 1]
            current["stations"].append(names[index + 1])
    return segments


def build_transfer_details(segments: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Describe each transfer: station and the lines changed between."""
    transfers: List[Dict[str, str]] = []
    for index in range(1, len(segments)):
        transfers.append(
            {
                "station": segments[index]["from"],
                "from_line": segments[index - 1]["line"],
                "to_line": segments[index]["line"],
            }
        )
    return transfers


def compute_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: PathfindingConfig,
) -> Dict[str, Any]:
    """Compute the route, fare and summary between two official station names.

    Returns:
        Dictionary with keys: query, path, distance_m, distance_km, fare,
        transfer_count, transfer_stations, lines, segments, estimated_time_min.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
        CalculationError: If path or fare calculation fails unexpectedly.
    """
    try:
        source = network.get_number(start)
        target = network.get_number(end)
        sp = ShortestPath(network.graph, source, config)
    except Exception as exc:  # defensive: wrap unexpected failures
        raise CalculationError(f"path calculation failed: {exc}") from exc

    if not sp.has_path_to(target):
        raise PathNotFoundError(
            f"no route found between '{start}' and '{end}' with the given constraints"
        )

    try:
        numbers, edges = sp.path_with_edges(target)
        names = [network.get_name(n) for n in numbers]
        distance = sum(edge.weight for edge in edges)
        transfer_count = sp.get_transfer_count(target)
        segments = build_segments(names, edges)
        transfer_details = build_transfer_details(segments)
        lines_involved: List[str] = []
        for segment in segments:
            if segment["line"] not in lines_involved:
                lines_involved.append(segment["line"])
    except Exception as exc:
        raise CalculationError(f"path processing failed: {exc}") from exc

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise CalculationError(f"fare calculation failed: {exc}") from exc

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "transfer_count": transfer_count,
        "transfer_stations": transfer_details,
        "lines": lines_involved,
        "segments": segments,
        "estimated_time_min": round(estimated, 1),
    }
