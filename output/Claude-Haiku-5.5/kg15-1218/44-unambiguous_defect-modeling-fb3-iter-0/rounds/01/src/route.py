"""
Route planning: turns a shortest-path result into a route description.

A Route contains the ordered station names, traversed edges, total distance,
transfer details, line segments and involved lines.
"""

from dataclasses import dataclass

from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class Transfer:
    """A station where the passenger changes lines."""
    station_name: str
    line_names: list


@dataclass
class Segment:
    """A contiguous run of stations travelled on one line."""
    line_name: str
    station_names: list


@dataclass
class Route:
    """Complete journey description produced by plan_route."""
    start_name: str
    end_name: str
    mode: str
    station_sequence: list
    edges: list
    total_distance_meters: float
    transfer_count: int
    transfers: list
    segments: list
    involved_lines: list


def plan_route(network, start_name, end_name, config=None):
    """
    Compute the best route between two stations.

    Args:
        network: A SubwayNetwork instance.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: PathfindingConfig (defaults to comprehensive mode).

    Returns:
        Route: The planned route.

    Raises:
        ValueError: If start and end are identical.
        StationNotFoundError: If a station does not exist.
        NoRouteError: If no path satisfies the configuration.
    """
    config = config if config is not None else PathfindingConfig()
    start = network.get_station_number(start_name)
    end = network.get_station_number(end_name)
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    sp = ShortestPath(network.graph, start, config)
    numbers, edges = sp.path_with_edges(end)
    names = [network.get_station_name(n) for n in numbers]
    total = sum(edge.distance for edge in edges)

    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(Transfer(names[i], [edges[i - 1].line, edges[i].line]))

    segments = []
    segment_start = 0
    for i in range(len(edges)):
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edges[i].line:
            segments.append(Segment(edges[i].line, names[segment_start:i + 2]))
            segment_start = i + 1

    involved = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    return Route(
        start_name=start_name,
        end_name=end_name,
        mode=config.mode,
        station_sequence=names,
        edges=edges,
        total_distance_meters=total,
        transfer_count=len(transfers),
        transfers=transfers,
        segments=segments,
        involved_lines=involved,
    )
