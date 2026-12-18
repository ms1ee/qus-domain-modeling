"""Route query service: validates a query, runs the path finder and builds a Route."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
    find_transfers,
)


class QueryError(Exception):
    """Raised for invalid queries (unknown stations, bad options, fare errors)."""


class PathNotFoundError(QueryError):
    """Raised when no route satisfies the query."""


@dataclass
class Query:
    """A passenger query."""

    start: str
    end: str
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Segment:
    """A run of consecutive stations served by the same line."""

    line: str
    start_station: str
    end_station: str
    station_names: List[str]
    distance_m: float


@dataclass
class Route:
    """The computed route together with fare and summary information."""

    query: Query
    start_station: str
    end_station: str
    station_names: List[str]
    station_numbers: List[int]
    segments: List[Segment]
    transfers: List[Dict[str, str]]
    involved_lines: List[str]
    total_distance_m: float
    transfer_count: int
    fare: int
    estimated_time_min: float = field(default=0.0)


def _build_segments(names, edges):
    segments = []
    if not edges:
        return segments
    start_index = 0
    for i in range(len(edges)):
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edges[i].line:
            seg_names = names[start_index:i + 2]
            distance = sum(e.weight for e in edges[start_index:i + 1])
            segments.append(Segment(
                line=edges[i].line,
                start_station=seg_names[0],
                end_station=seg_names[-1],
                station_names=list(seg_names),
                distance_m=distance,
            ))
            start_index = i + 1
    return segments


def build_route(query, network, nodes, edges, transfer_count):
    """Create a Route from a station-number path and its edges."""
    names = [network.get_station_name(n) for n in nodes]
    total = sum(e.weight for e in edges)
    try:
        fare = Sum_money(total)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc
    try:
        estimated = calculate_estimated_time(total, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Time estimation failed: {exc}") from exc

    transfers = [
        {
            "station": network.get_station_name(t["station_number"]),
            "from_line": t["from_line"],
            "to_line": t["to_line"],
        }
        for t in find_transfers(nodes, edges)
    ]
    involved = list(dict.fromkeys(e.line for e in edges))

    return Route(
        query=query,
        start_station=names[0],
        end_station=names[-1],
        station_names=names,
        station_numbers=list(nodes),
        segments=_build_segments(names, edges),
        transfers=transfers,
        involved_lines=involved,
        total_distance_m=total,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_min=estimated,
    )


def run_query(network, query):
    """Validate the query, compute the optimal route and return a Route.

    Raises:
        QueryError: for invalid stations, identical stations or unknown options.
        PathNotFoundError: when no route exists (e.g. within the transfer limit).
    """
    if query.mode not in VALID_MODES:
        raise QueryError(f"Unknown mode '{query.mode}'")

    start = network.standardize_station_name(query.start)
    if start is None:
        raise QueryError(f"Starting station '{query.start}' does not exist, please check the station name")
    end = network.standardize_station_name(query.end)
    if end is None:
        raise QueryError(f"Ending station '{query.end}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    preferred = []
    if query.line_preference:
        line = network.find_line(query.line_preference)
        if line is None:
            raise QueryError(f"Line preference '{query.line_preference}' does not exist")
        preferred = [line]

    try:
        config = PathfindingConfig(query.mode, query.max_transfers, preferred)
    except ValueError as exc:
        raise QueryError(str(exc)) from exc

    source_number = network.get_station_number(start)
    target_number = network.get_station_number(end)
    search = ShortestPath(network.graph, source_number, config)

    if not search.has_path_to(target_number):
        if query.max_transfers is not None:
            raise PathNotFoundError(
                f"No route from '{start}' to '{end}' within {query.max_transfers} transfer(s)")
        raise PathNotFoundError(f"No route found from '{start}' to '{end}'")

    nodes, edges = search.path_with_edges(target_number)
    transfer_count = search.get_transfer_count(target_number)
    return build_route(query, network, nodes, edges, transfer_count)
