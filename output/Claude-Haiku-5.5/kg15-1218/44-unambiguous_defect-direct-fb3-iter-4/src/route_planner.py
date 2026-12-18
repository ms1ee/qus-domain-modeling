"""Route planning service combining path search, fare and time estimation.

``plan_route`` returns a plain dictionary that the report module renders as
text or JSON.
"""

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class PathNotFoundError(ValueError):
    """Raised when no route satisfies the query constraints."""


def _build_segments(stations, edges):
    """Group consecutive edges on the same line into segments and detect transfers."""
    segments = []
    for i, edge in enumerate(edges):
        start = stations[i]
        end = stations[i + 1]
        if segments and segments[-1]["line"] == edge.line:
            segment = segments[-1]
            segment["to"] = end
            segment["stations"].append(end)
            segment["distance_m"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "from": start,
                "to": end,
                "stations": [start, end],
                "distance_m": edge.distance,
            })

    transfers = []
    for prev_seg, next_seg in zip(segments, segments[1:]):
        transfers.append({
            "station": prev_seg["to"],
            "from_line": prev_seg["line"],
            "to_line": next_seg["line"],
        })
    return segments, transfers


def plan_route(network, origin, destination, config=None):
    """Compute the best route between two official station names.

    Args:
        network: ``network.SubwayNetwork`` instance.
        origin: Official name of the starting station.
        destination: Official name of the ending station.
        config: ``pathfinding.PathfindingConfig`` (defaults to comprehensive mode).

    Returns:
        dict: Route information with keys ``query``, ``path``, ``distance_m``,
        ``distance_km``, ``fare``, ``estimated_time_min``, ``transfer_count``,
        ``lines``, ``segments`` and ``transfers``.

    Raises:
        ValueError: If origin and destination are the same station.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    if origin == destination:
        raise ValueError("Starting station cannot be the same as the ending station")

    source_number = network.number_of(origin)
    target_number = network.number_of(destination)

    search = ShortestPath(network.graph, source_number, config)
    if not search.has_path_to(target_number):
        raise PathNotFoundError(
            f"No route found from '{origin}' to '{destination}' under the current constraints")

    numbers, edges = search.path_with_edges(target_number)
    stations = [network.name_of(number) for number in numbers]
    segments, transfers = _build_segments(stations, edges)

    distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target_number)
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return {
        "query": {
            "origin": origin,
            "destination": destination,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": stations,
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
    }
