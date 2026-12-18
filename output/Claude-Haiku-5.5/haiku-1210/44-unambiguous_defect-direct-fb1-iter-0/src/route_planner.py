"""Route planning service.

Parses and validates user queries, runs the shortest path algorithm, and
assembles a ``RouteResult`` with segments, transfers, distance, fare and
estimated time.
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath

# Accepted separators between starting and ending station (ASCII and full-width).
_SEPARATOR_PATTERN = r"[;；,，]"


class QueryError(Exception):
    """Raised for invalid user input (format, unknown stations, same start/end)."""


class RouteError(Exception):
    """Raised when a route cannot be computed or priced."""


@dataclass
class RouteSegment:
    """A contiguous ride on a single line."""

    line: str
    stations: List[str] = field(default_factory=list)
    distance_m: int = 0


@dataclass
class TransferInfo:
    """A transfer station where the passenger changes lines."""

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
    preferred_lines: List[str]
    stations: List[str]
    segments: List[RouteSegment]
    transfers: List[TransferInfo]
    total_distance_m: int
    fare: int
    transfer_count: int
    involved_lines: List[str]
    estimated_time_min: float

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers (two decimals)."""
        return round(self.total_distance_m / 1000.0, 2)


def parse_query(text) -> tuple:
    """Split a 'Starting Station; Ending Station' string into two raw names.

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    parts = [p.strip() for p in re.split(_SEPARATOR_PATTERN, text or "")]
    if len(parts) != 2 or not all(parts):
        raise QueryError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def resolve_station(network, name, role) -> str:
    """Return the official station name for ``name`` or raise QueryError.

    Args:
        role: "Starting" or "Ending", used in error messages.
    """
    official = network.standardize_name(name)
    if official is None:
        raise QueryError(
            f"{role} station '{name}' does not exist, please check the station name"
        )
    return official


def validate_query(network, text) -> tuple:
    """Parse and validate a query string, returning official (start, end) names.

    Raises:
        QueryError: On format errors, unknown stations or identical endpoints.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def _build_segments(stations, edges) -> List[RouteSegment]:
    """Group consecutive edges by line into segments."""
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(RouteSegment(line=edge.line, stations=[stations[index]], distance_m=0))
        current = segments[-1]
        current.stations.append(stations[index + 1])
        current.distance_m += edge.distance
    return segments


def plan_route(network, start_name, end_name, config=None) -> RouteResult:
    """Compute the best route between two stations.

    Args:
        network: ``SubwayNetwork`` instance.
        start_name: Starting station name (lenient match allowed).
        end_name: Ending station name (lenient match allowed).
        config: ``PathfindingConfig`` (defaults to shortest-distance mode).

    Returns:
        A ``RouteResult``.

    Raises:
        QueryError: On invalid station names or identical endpoints.
        RouteError: If no route exists or fare/time calculation fails.
    """
    config = config if config is not None else PathfindingConfig()
    start = resolve_station(network, start_name, "Starting")
    end = resolve_station(network, end_name, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        sp = ShortestPath(network.graph, network.number_of(start), config)
    except ValueError as exc:
        raise RouteError(f"path calculation failed: {exc}") from exc

    target = network.number_of(end)
    if not sp.has_path_to(target):
        raise RouteError(
            f"no route found from '{start}' to '{end}' with the current constraints "
            "(check the transfer limit or line preference)"
        )

    vertices, edges = sp.path_with_edges(target)
    stations = [network.name_of(v) for v in vertices]
    segments = _build_segments(stations, edges)
    transfers = [
        TransferInfo(
            station=segments[i].stations[0],
            from_line=segments[i - 1].line,
            to_line=segments[i].line,
        )
        for i in range(1, len(segments))
    ]
    transfer_count = sp.get_transfer_count(target)
    total = sum(edge.distance for edge in edges)

    try:
        fare = Sum_money(total)
        estimated = calculate_estimated_time(total, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"fare calculation failed: {exc}") from exc

    involved = []
    for segment in segments:
        if segment.line not in involved:
            involved.append(segment.line)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        segments=segments,
        transfers=transfers,
        total_distance_m=int(total),
        fare=fare,
        transfer_count=transfer_count,
        involved_lines=involved,
        estimated_time_min=estimated,
    )
