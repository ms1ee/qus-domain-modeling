"""Route planning: combines pathfinding and fare/time calculation into a result dict."""

from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
from pathfinding import PathNotFoundError, ShortestPath


def _build_segments(names, edges):
    """Group consecutive edges of the same line into route segments."""
    segments = []
    for index, edge in enumerate(edges):
        if segments and segments[-1]["line"] == edge.line:
            segment = segments[-1]
            segment["to"] = names[index + 1]
            segment["stations"].append(names[index + 1])
            segment["distance"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "from": names[index],
                "to": names[index + 1],
                "stations": [names[index], names[index + 1]],
                "distance": edge.distance,
            })
    return segments


def _build_transfers(segments):
    """Derive transfer details from the boundaries between segments."""
    transfers = []
    for index in range(len(segments) - 1):
        transfers.append({
            "station": segments[index]["to"],
            "from_line": segments[index]["line"],
            "to_line": segments[index + 1]["line"],
        })
    return transfers


def plan_route(network, start, end, config):
    """Compute the best route between two official station names.

    Returns:
        dict with keys: query, path, distance_m, distance_km, fare,
        estimated_time_min, transfer_count, lines, transfers, segments.

    Raises:
        PathNotFoundError: if no route satisfies the constraints.
        FareCalculationError: if the fare cannot be computed.
    """
    source = network.number_of_station(start)
    target = network.number_of_station(end)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path_to(target):
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' with the given constraints"
        )

    station_numbers, edges = search.path_with_edges(target)
    names = [network.station_name(number) for number in station_numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target)

    segments = _build_segments(names, edges)
    transfers = _build_transfers(segments)
    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    try:
        fare = Sum_money(total_distance)
    except FareCalculationError:
        raise
    except Exception as exc:  # defensive: unexpected fare failure
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    estimated = calculate_estimated_time(total_distance, transfer_count)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance_m": total_distance,
        "distance_km": round(total_distance / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": round(estimated, 1),
        "transfer_count": transfer_count,
        "lines": lines,
        "transfers": transfers,
        "segments": segments,
    }
