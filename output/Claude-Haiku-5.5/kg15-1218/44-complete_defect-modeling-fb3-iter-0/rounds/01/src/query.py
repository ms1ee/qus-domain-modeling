"""
Query service: validates user input, resolves stations, computes the route
and its fare, and assembles the ``Route`` result.
"""

import difflib
from datetime import datetime
from typing import List, Optional, Tuple

try:
    from .fare_calculator import Sum_money, calculate_estimated_time
    from .models import Query, Route, build_transfers, unique_lines
    from .network import SubwayNetwork
    from .pathfinding import PathfindingConfig, ShortestPath
except ImportError:  # executed when the file is run outside a package
    from fare_calculator import Sum_money, calculate_estimated_time
    from models import Query, Route, build_transfers, unique_lines
    from network import SubwayNetwork
    from pathfinding import PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Base class for all user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """A station name does not match any official station."""


class RouteNotFoundError(QueryError):
    """No route exists under the current settings."""


class PathCalculationError(QueryError):
    """An unexpected problem occurred while computing the path."""


class FareCalculationError(QueryError):
    """The fare could not be calculated for the route."""


INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def parse_query_text(text: str) -> Tuple[str, str]:
    """
    Split a query of the form ``Starting Station; Ending Station``.

    Both the ASCII semicolon and the full-width semicolon are accepted.

    Raises:
        InputFormatError: if the separator is missing or a side is empty.
    """
    normalized = text.replace("\uff1b", ";")
    if ";" not in normalized:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _not_found_message(role: str, raw: str, network: SubwayNetwork) -> str:
    """Build the nonexistent-station message with optional suggestions."""
    message = f"{role} station '{raw}' does not exist, please check the station name"
    suggestions = difflib.get_close_matches(raw.strip(), network.station_names(), n=3, cutoff=0.6)
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    return message


def plan_route(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """
    Compute the best route and its fare between two stations.

    Raises:
        StationNotFoundError: if a station name is unknown.
        QueryError: if both stations are the same.
        RouteNotFoundError: if no route satisfies the settings.
        PathCalculationError: on unexpected path search failures.
        FareCalculationError: if the fare cannot be computed.
    """
    config = config or PathfindingConfig()

    start = network.standardize_name(start_name)
    if start is None:
        raise StationNotFoundError(_not_found_message("Starting", start_name, network))
    end = network.standardize_name(end_name)
    if end is None:
        raise StationNotFoundError(_not_found_message("Ending", end_name, network))
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    source = network.number_of(start)
    target = network.number_of(end)

    try:
        search = ShortestPath(network.graph, source, config)
    except Exception as exc:  # defensive: report as a path calculation error
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(target):
        raise RouteNotFoundError(f"No route found from '{start}' to '{end}' with the current settings")

    numbers, edges = search.path_with_edges(target)
    names = [network.name_of(n) for n in numbers]
    distance = float(sum(edge.distance for edge in edges))
    transfers = build_transfers(names, edges)
    transfer_count = search.get_transfer_count(target)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (ValueError, TypeError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    return Route(
        station_numbers=numbers,
        station_names=names,
        edges=edges,
        total_distance=distance,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
        fare=fare,
        transfers=transfers,
        lines=unique_lines(edges),
    )


def build_query(route: Route, config: PathfindingConfig) -> Query:
    """Create a ``Query`` record describing a completed route request."""
    return Query(
        start_station=route.station_names[0],
        end_station=route.station_names[-1],
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=",".join(config.preferred_lines) if config.preferred_lines else None,
        timestamp=datetime.now(),
    )
