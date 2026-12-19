"""Route planning: combines the network, path search and fare calculation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath
from subway_network import PathNotFoundError, SubwayNetworkError


@dataclass
class RouteResult:
    """Complete result of a route query.

    Attributes:
        start: Official starting station name.
        end: Official ending station name.
        mode: Path query mode used.
        max_transfers: Transfer limit used (or None).
        preferred_lines: Line preferences used.
        path: Station names ordered from end to start (backtracking order).
        segments: Line segments in travel order. Each segment is a dict with
            ``line``, ``from``, ``to``, ``stations`` and ``distance``.
        total_distance: Total physical distance in meters.
        transfer_count: Number of line transfers.
        transfer_stations: Transfer details in travel order. Each item is a
            dict with ``station``, ``from_line`` and ``to_line``.
        lines: All subway lines involved, in travel order without repeats.
        fare: Fare in yuan.
        estimated_time: Estimated travel time in minutes.
        notes: Informational messages (e.g. fuzzy station matches).
    """

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    path: list
    segments: list
    total_distance: int
    transfer_count: int
    transfer_stations: list
    lines: list
    fare: int
    estimated_time: float
    notes: list = field(default_factory=list)


def plan_route(network, start_input, end_input, config=None):
    """Compute the best route between two stations.

    Args:
        network: A ``SubwayNetwork`` instance.
        start_input: Starting station name as typed by the user.
        end_input: Ending station name as typed by the user.
        config: Optional ``PathfindingConfig``.

    Returns:
        RouteResult: The computed route with fare and summary data.

    Raises:
        StationNotFoundError: If a station name cannot be resolved.
        ValueError: If start and end are the same station.
        PathNotFoundError: If no route satisfies the constraints.
        SubwayNetworkError: On unexpected path or fare calculation errors.
    """
    config = config or PathfindingConfig()
    notes = []

    start, start_fuzzy = network.resolve_station(start_input, "Starting station")
    end, end_fuzzy = network.resolve_station(end_input, "Ending station")
    if start_fuzzy:
        notes.append(f"Starting station '{str(start_input).strip()}' matched to nearest station '{start}'")
    if end_fuzzy:
        notes.append(f"Ending station '{str(end_input).strip()}' matched to nearest station '{end}'")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    src = network.station_to_number[start]
    dst = network.station_to_number[end]

    try:
        sp = ShortestPath(network.graph, src, config)
    except Exception as exc:
        raise SubwayNetworkError(f"Path calculation failed: {exc}") from exc
    if not sp.has_path_to(dst):
        raise PathNotFoundError(f"No route found from '{start}' to '{end}' under the given constraints")

    ids, edges = sp.path_with_edges(dst)
    travel_ids = list(reversed(ids))
    travel_edges = list(reversed(edges))
    names = [network.number_to_station[i] for i in travel_ids]

    segments = []
    transfers = []
    current = None
    for idx, edge in enumerate(travel_edges):
        if current is None or edge.line != current["line"]:
            if current is not None:
                transfers.append({
                    "station": names[idx],
                    "from_line": current["line"],
                    "to_line": edge.line,
                })
            current = {
                "line": edge.line,
                "from": names[idx],
                "to": names[idx + 1],
                "stations": [names[idx], names[idx + 1]],
                "distance": edge.distance,
            }
            segments.append(current)
        else:
            current["to"] = names[idx + 1]
            current["stations"].append(names[idx + 1])
            current["distance"] += edge.distance

    total_distance = int(round(sum(e.distance for e in travel_edges)))
    transfer_count = len(transfers)

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    try:
        fare = Sum_money(total_distance)
    except (TypeError, ValueError) as exc:
        raise SubwayNetworkError(f"Fare calculation failed: {exc}") from exc
    estimated = calculate_estimated_time(total_distance, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        path=list(reversed(names)),
        segments=segments,
        total_distance=total_distance,
        transfer_count=transfer_count,
        transfer_stations=transfers,
        lines=lines,
        fare=fare,
        estimated_time=estimated,
        notes=notes,
    )
