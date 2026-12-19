"""
Query service: input parsing, validation, and route + fare computation.
"""

import re

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import ShortestPath
from report import build_result

# Accepted separators between the starting and ending station (comma or semicolon, ASCII or full-width).
SEPARATOR_PATTERN = re.compile(r"[,，;；]")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised when a query cannot be answered; the message is user-facing."""


def parse_query_input(text):
    """
    Split a user query line into (starting station, ending station).

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    if text is None:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return start, end


def execute_query(network, start_input, end_input, config) -> dict:
    """
    Resolve stations, compute the optimal route, its fare and time estimate.

    Args:
        network: The ``Network`` to query.
        start_input: Starting station name as entered by the user.
        end_input: Ending station name as entered by the user.
        config: ``PathfindingConfig`` with mode, transfer limit and preferences.

    Returns:
        The result dictionary produced by ``report.build_result``.

    Raises:
        QueryError: For any validation, path or fare failure.
    """
    try:
        config.validate()
    except ValueError as exc:
        raise QueryError(str(exc)) from exc

    messages = []
    start_name, start_message = network.resolve_name(start_input)
    if start_name is None:
        raise QueryError(f"Starting station '{start_input}' does not exist, please check the station name")
    if start_message:
        messages.append(start_message)

    end_name, end_message = network.resolve_name(end_input)
    if end_name is None:
        raise QueryError(f"Ending station '{end_input}' does not exist, please check the station name")
    if end_message:
        messages.append(end_message)

    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        source = network.station_to_number[start_name]
        target = network.station_to_number[end_name]
        finder = ShortestPath(network.graph, source, config)
        if not finder.has_path(target):
            raise QueryError(f"No route found between '{start_name}' and '{end_name}'")
        nodes, edges = finder.path_with_edges(target)
        transfers = finder.get_transfer_count(target)
    except QueryError:
        raise
    except Exception as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if config.max_transfers is not None and transfers > config.max_transfers:
        raise QueryError(f"No route found within the transfer limit of {config.max_transfers}")

    try:
        distance = sum(edge.distance for edge in edges)
        fare = Sum_money(distance)
        minutes = calculate_estimated_time(distance, transfers)
    except Exception as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    return build_result(network, start_name, end_name, config, nodes, edges,
                        transfers, fare, minutes, messages)
