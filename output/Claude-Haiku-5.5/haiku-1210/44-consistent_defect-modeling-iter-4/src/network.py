"""Network construction and route planning.

Builds the weighted directed Graph from the raw dataset, resolves user-entered
station names and produces fully described Route objects.
"""

import difflib

try:
    from .models import Edge, Graph, LineSegment, Route, TransferDetail
    from .pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath
    from .fare_calculator import Sum_money, calculate_estimated_time
except ImportError:  # executed when src/ is on sys.path directly
    from models import Edge, Graph, LineSegment, Route, TransferDetail
    from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath
    from fare_calculator import Sum_money, calculate_estimated_time


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to any known station."""


def normalize_name(name) -> str:
    """Collapse whitespace and strip a station or line name."""
    return " ".join(str(name).split())


def _ensure_station(graph, raw_name, line):
    """Return the number of a station, registering it (on ``line``) if unknown."""
    name = normalize_name(raw_name)
    if not graph.has_station(name):
        graph.add_station(name, graph.station_count)
        graph.set_station_lines(name, [line])
    return graph.number_of(name)


def build_graph(data) -> Graph:
    """Build the weighted directed graph from a dataset dict.

    Station numbers are assigned sequentially in the order stations appear.
    Every connection is added only in its listed direction.
    """
    graph = Graph()
    for entry in data.get("stations", []):
        name = normalize_name(entry.get("name", ""))
        if not name:
            continue
        if not graph.has_station(name):
            graph.add_station(name, graph.station_count)
        merged = list(graph.station_lines.get(name, []))
        merged.extend(str(line) for line in entry.get("lines", []))
        graph.set_station_lines(name, merged)

    for conn in data.get("connections", []):
        line = str(conn["line"]).strip()
        source = _ensure_station(graph, conn["source"], line)
        dest = _ensure_station(graph, conn["dest"], line)
        graph.add_edge(Edge(source, dest, int(conn["distance"]), line))
    return graph


def resolve_station(graph, raw_name, role="Starting"):
    """Standardise a user-entered station name.

    Returns ``(official_name, exact_match)``. Names that do not match exactly
    (ignoring case and extra whitespace) are matched to the closest official
    name; ``exact_match`` is then False. Raises StationNotFoundError if nothing
    is close enough.
    """
    cleaned = normalize_name(raw_name)
    if not cleaned:
        raise StationNotFoundError(f"{role} station name must not be empty")
    if graph.has_station(cleaned):
        return cleaned, True

    lowered = {name.lower(): name for name in graph.station_names()}
    key = cleaned.lower()
    if key in lowered:
        return lowered[key], True

    matches = difflib.get_close_matches(key, list(lowered), n=1, cutoff=0.5)
    if matches:
        return lowered[matches[0]], False
    raise StationNotFoundError(
        f"{role} station '{cleaned}' does not exist, please check the station name")


def _build_transfers(graph, names, edges):
    transfers = []
    for index in range(len(edges) - 1):
        prev_line = edges[index].line
        next_line = edges[index + 1].line
        if prev_line != next_line:
            station = names[index + 1]
            involved = [prev_line, next_line]
            for line in graph.station_lines.get(station, []):
                if line not in involved:
                    involved.append(line)
            transfers.append(TransferDetail(station_name=station, involved_lines=involved))
    return transfers


def _build_segments(names, edges):
    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end = index
        distance = 0.0
        while end < len(edges) and edges[end].line == line:
            distance += edges[end].distance
            end += 1
        segments.append(LineSegment(
            line=line,
            start_station=names[index],
            end_station=names[end],
            station_count=end - index + 1,
            distance=distance,
        ))
        index = end
    return segments


def plan_route(graph, start_name, end_name, config=None) -> Route:
    """Compute the best route between two official station names.

    Raises StationNotFoundError for unknown stations and PathNotFoundError if
    no route satisfies the configured constraints.
    """
    config = config if config is not None else PathfindingConfig()
    if not graph.has_station(start_name):
        raise StationNotFoundError(f"Starting station '{start_name}' does not exist")
    if not graph.has_station(end_name):
        raise StationNotFoundError(f"Ending station '{end_name}' does not exist")

    source = graph.number_of(start_name)
    target = graph.number_of(end_name)
    search = ShortestPath(graph, source, config)
    if not search.has_path(target):
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' under the current settings")

    numbers, edges = search.path_with_edges(target)
    names = [graph.name_of(number) for number in numbers]
    total_distance = float(sum(edge.distance for edge in edges))
    transfer_count = search.get_transfer_count(target)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return Route(
        station_names=names,
        station_numbers=numbers,
        edges=edges,
        total_distance=total_distance,
        transfer_count=transfer_count,
        transfers=_build_transfers(graph, names, edges),
        segments=_build_segments(names, edges),
        lines=lines,
        fare=Sum_money(total_distance),
        estimated_time=calculate_estimated_time(total_distance, transfer_count),
    )
