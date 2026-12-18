"""Route query service: validates input, runs pathfinding, prices the trip and
assembles the ``Path`` result used by the reporting layer.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Path, Query
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath
from subway_network import StationNotFoundError, SubwayNetwork


class QueryError(Exception):
    """User-facing error raised while validating or answering a query."""


def validate_query(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Resolve and validate the start and end station names.

    Returns:
        The official ``(start, end)`` station names.

    Raises:
        QueryError: If a name is empty or unknown, or both stations are equal.
    """
    start_text = (start_raw or "").strip()
    end_text = (end_raw or "").strip()
    if not start_text:
        raise QueryError("Starting station cannot be empty")
    if not end_text:
        raise QueryError("Ending station cannot be empty")
    try:
        start = network.resolve_station(start_text)
    except StationNotFoundError:
        raise QueryError(
            f"Starting station '{start_text}' does not exist, please check the station name"
        ) from None
    try:
        end = network.resolve_station(end_text)
    except StationNotFoundError:
        raise QueryError(f"Ending station '{end_text}' does not exist, please check the station name") from None
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def _build_segments(names: Sequence[str], edges: Sequence[Edge]) -> List[Dict[str, object]]:
    """Group consecutive edges that share a line into riding segments."""
    segments: List[Dict[str, object]] = []
    current: Dict[str, object] = {}
    for index, edge in enumerate(edges):
        if not current or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from_station": names[index],
                "to_station": names[index + 1],
                "hops": 0,
                "distance_meters": 0.0,
            }
            segments.append(current)
        current["to_station"] = names[index + 1]
        current["hops"] = int(current["hops"]) + 1
        current["distance_meters"] = float(current["distance_meters"]) + edge.weight
    return segments


def run_query(network: SubwayNetwork, query: Query) -> Path:
    """Answer a route query and return a fully populated ``Path``.

    Raises:
        QueryError: For invalid input, unreachable destinations, or calculation failures.
    """
    start, end = validate_query(network, query.start_station, query.end_station)
    preferred = [query.line_preference] if query.line_preference else []
    try:
        config = PathfindingConfig(
            mode=query.mode,
            max_transfers=query.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        raise QueryError(f"Invalid query settings: {exc}") from exc

    source_number = network.number_of(start)
    target_number = network.number_of(end)
    try:
        search = ShortestPath(network.graph, source_number, config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(target_number):
        if query.max_transfers is not None:
            raise QueryError(
                f"No route found from '{start}' to '{end}' within {query.max_transfers} transfer(s)"
            )
        raise QueryError(f"No route found from '{start}' to '{end}'")

    try:
        numbers, edges = search.path_with_edges(target_number)
        transfer_count = search.get_transfer_count(target_number)
        transfer_points = search.get_transfer_points(target_number)
    except PathNotFoundError as exc:
        raise QueryError(str(exc)) from exc

    distance = float(sum(edge.weight for edge in edges))
    try:
        fare = Sum_money(distance)
        eta = calculate_estimated_time(distance, transfer_count)
    except ValueError as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    names = [network.name_of(number) for number in numbers]
    involved: List[str] = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    transfers = [
        {"station": network.name_of(number), "from_line": from_line, "to_line": to_line}
        for number, from_line, to_line in transfer_points
    ]

    return Path(
        station_sequence=names,
        total_distance_meters=distance,
        total_distance_km=round(distance / 1000.0, 3),
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_minutes=round(eta, 1),
        involved_lines=involved,
        transfer_points=transfers,
        segments=_build_segments(names, edges),
    )
