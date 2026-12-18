"""Query orchestration: validates stations, runs the search and builds results.

The result is a plain dictionary so that it can be rendered as text or JSON
by ``report``.
"""

from __future__ import annotations

import difflib
from typing import Any, Dict, List, Optional

from .fare_calculator import Sum_money, calculate_estimated_time
from .models import SubwayNetwork
from .pathfinding import NoPathError, PathfindingConfig, ShortestPath

__all__ = [
    "QueryError",
    "StationNotFoundError",
    "SameStationError",
    "standardize_station",
    "format_distance",
    "run_query",
]


class QueryError(Exception):
    """Base class for query related errors shown to the user."""


class StationNotFoundError(QueryError):
    """Raised when a station name does not match any official station."""


class SameStationError(QueryError):
    """Raised when the starting and ending stations are identical."""


def standardize_station(name: str, network: SubwayNetwork, role: str = "Starting station") -> str:
    """Map user input to the official station name.

    Matching is whitespace-insensitive and case-insensitive.

    Raises:
        StationNotFoundError: With close-match suggestions when available.
    """
    stripped = name.strip()
    if stripped in network.station_to_number:
        return stripped
    lowered = {n.lower(): n for n in network.station_to_number}
    if stripped.lower() in lowered:
        return lowered[stripped.lower()]
    suggestions = difflib.get_close_matches(stripped, list(network.station_to_number), n=3, cutoff=0.6)
    message = f"{role} '{stripped}' does not exist, please check the station name"
    if suggestions:
        message += f" (did you mean: {', '.join(suggestions)}?)"
    raise StationNotFoundError(message)


def format_distance(distance_m: int) -> str:
    """Meters for short distances, kilometres (with meters) for long ones."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def _segments(names: List[str], edges: List[Any]) -> List[Dict[str, Any]]:
    """Group consecutive stations travelled on the same line."""
    if not edges:
        return []
    segments: List[Dict[str, Any]] = []
    current = {"line": edges[0].line, "stations": [names[0], names[1]]}
    for i in range(1, len(edges)):
        if edges[i].line != current["line"]:
            segments.append(current)
            current = {"line": edges[i].line, "stations": [names[i]]}
        current["stations"].append(names[i + 1])
    segments.append(current)
    return segments


def _transfers(names: List[str], edges: List[Any], network: SubwayNetwork) -> List[Dict[str, Any]]:
    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            station = names[i]
            transfers.append(
                {
                    "station": station,
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                    "station_lines": network.graph.get_station_lines(station),
                }
            )
    return transfers


def _unique(values: List[str]) -> List[str]:
    out: List[str] = []
    for v in values:
        if v not in out:
            out.append(v)
    return out


def run_query(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: Optional[PathfindingConfig] = None,
) -> Dict[str, Any]:
    """Compute the optimal route, fare, and summary between two stations.

    Raises:
        StationNotFoundError: If either station name is unknown.
        SameStationError: If start and end are the same station.
        NoPathError: If no route satisfies the configuration.
        QueryError: For invalid configuration values.
    """
    config = config or PathfindingConfig()
    start_name = standardize_station(start, network, "Starting station")
    end_name = standardize_station(end, network, "Ending station")
    if start_name == end_name:
        raise SameStationError("Starting station cannot be the same as the ending station")

    try:
        sp = ShortestPath(network.graph, network.station_to_number[start_name], config)
    except ValueError as exc:
        raise QueryError(f"invalid query configuration: {exc}") from exc

    target = network.station_to_number[end_name]
    if not sp.has_path_to(target):
        raise NoPathError(
            f"no route found from '{start_name}' to '{end_name}' under the current configuration"
        )

    stations, edges = sp.path_with_edges(target)
    distance = sp.dist_to[target]
    transfer_count = sp.get_transfer_count(target)
    fare = Sum_money(distance)
    est_time = calculate_estimated_time(distance, transfer_count)
    names = [network.number_to_station[n] for n in stations]
    lines_involved = _unique([e.line for e in edges])

    summary = {
        "total_distance_km": round(distance / 1000, 2),
        "total_fare_yuan": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": est_time,
        "station_count": len(names),
    }

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "segments": _segments(names, edges),
        "transfers": _transfers(names, edges, network),
        "distance_m": distance,
        "distance_km": round(distance / 1000, 2),
        "distance_text": format_distance(distance),
        "fare": fare,
        "estimated_time_min": est_time,
        "transfer_count": transfer_count,
        "lines": lines_involved,
        "summary": summary,
    }
