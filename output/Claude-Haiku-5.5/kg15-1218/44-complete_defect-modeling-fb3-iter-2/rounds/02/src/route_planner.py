"""Route planning service: combines the network, path search, fare and summary."""

from fare_calculator import Sum_money, calculate_estimated_time
from models import Route, Segment, TransferPoint
from pathfinding import PathNotFoundError, ShortestPath


class RouteError(Exception):
    """Raised when a route cannot be planned or priced."""


def build_segments(names, edges):
    """Split a station sequence into per-line segments and transfer points.

    Args:
        names: Station names along the path (length = len(edges) + 1).
        edges: Edges traversed, in order.

    Returns:
        (list of Segment, list of TransferPoint)
    """
    segments = []
    transfers = []
    if not edges:
        return segments, transfers

    seg_start = 0
    current_line = edges[0].line
    seg_distance = 0.0

    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(
                Segment(
                    line=current_line,
                    start_station=names[seg_start],
                    end_station=names[index],
                    distance_m=seg_distance,
                    station_count=index - seg_start + 1,
                )
            )
            transfers.append(
                TransferPoint(
                    station=names[index],
                    from_line=current_line,
                    to_line=edge.line,
                )
            )
            seg_start = index
            current_line = edge.line
            seg_distance = 0.0
        seg_distance += edge.distance

    segments.append(
        Segment(
            line=current_line,
            start_station=names[seg_start],
            end_station=names[len(edges)],
            distance_m=seg_distance,
            station_count=len(edges) - seg_start + 1,
        )
    )
    return segments, transfers


def plan_route(network, start_name, end_name, config):
    """Compute the optimal route, fare and summary between two stations.

    Args:
        network: SubwayNetwork with canonical station names.
        start_name: Canonical starting station name.
        end_name: Canonical ending station name.
        config: PathfindingConfig describing the query mode and constraints.

    Returns:
        A Route describing the path, distance, transfers, time and fare.

    Raises:
        RouteError: for unknown stations or fare/time calculation failures.
        PathNotFoundError: if no path satisfies the constraints.
    """
    try:
        source = network.number_of(start_name)
        target = network.number_of(end_name)
    except KeyError as exc:
        raise RouteError(f"unknown station {exc}") from exc

    search = ShortestPath(network.graph, source, config)
    if not search.has_path(target):
        raise PathNotFoundError(
            f"No route found between '{start_name}' and '{end_name}' with the current settings"
        )

    numbers, edges = search.path_with_edges(target)
    names = [network.name_of(number) for number in numbers]
    total_distance = float(sum(edge.distance for edge in edges))
    transfer_count = search.get_transfer_count(target)
    segments, transfer_points = build_segments(names, edges)

    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"fare calculation failed: {exc}") from exc

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    return Route(
        start_station=start_name,
        end_station=end_name,
        station_names=names,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        fare=fare,
        lines=lines,
        segments=segments,
        transfers=transfer_points,
    )
