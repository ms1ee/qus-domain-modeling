"""Route query service: validates input, runs path search, and assembles results."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import NoPathError, ShortestPath


class RouteQueryError(Exception):
    """User-facing error raised for invalid or unsatisfiable queries."""


@dataclass
class RouteResult:
    """A fully computed route with fare and summary information."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    edges: list = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    fare_yuan: int = 0
    estimated_time_min: float = 0.0
    lines: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    segments: list = field(default_factory=list)


def analyze_route(names, edges, graph):
    """Derive transfers, line segments, and involved lines from a route.

    Args:
        names: Station names along the route (len = len(edges) + 1).
        edges: Edge objects between consecutive stations.
        graph: The Graph the route belongs to.

    Returns:
        tuple: (transfers, segments, lines)
    """
    transfers = []
    segments = []
    lines = []

    for i, edge in enumerate(edges):
        if edge.line not in lines:
            lines.append(edge.line)
        if i > 0 and edges[i - 1].line != edge.line:
            station = names[i]
            transfers.append({
                "station": station,
                "from_line": edges[i - 1].line,
                "to_line": edge.line,
                "lines_at_station": graph.lines_of(station),
            })
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = names[i + 1]
            seg["hops"] += 1
            seg["distance_m"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "start": names[i],
                "end": names[i + 1],
                "hops": 1,
                "distance_m": edge.distance,
            })
    return transfers, segments, lines


class RouteService:
    """Coordinates station resolution, path search, fare, and time estimation."""

    def __init__(self, network):
        self.network = network

    def resolve_station(self, raw_name, role):
        """Return the official station name for user input.

        Args:
            raw_name: The user-entered name.
            role: 'Starting' or 'Ending', used in error messages.

        Raises:
            RouteQueryError: If the station does not exist.
        """
        official = self.network.standardize_station(raw_name)
        if official is None:
            raise RouteQueryError(
                f"{role} station '{raw_name}' does not exist, please check the station name"
            )
        return official

    def find_route(self, start_raw, end_raw, config):
        """Compute the route between two stations.

        Args:
            start_raw: Starting station name as entered by the user.
            end_raw: Ending station name as entered by the user.
            config: PathfindingConfig for this query.

        Returns:
            RouteResult

        Raises:
            RouteQueryError: On validation, path, or fare failures.
        """
        start = self.resolve_station(start_raw, "Starting")
        end = self.resolve_station(end_raw, "Ending")
        if start == end:
            raise RouteQueryError("Starting station cannot be the same as the ending station")

        graph = self.network.graph
        src = graph.number_of(start)
        dst = graph.number_of(end)

        try:
            sp = ShortestPath(graph, src, config)
            if not sp.has_path_to(dst):
                raise NoPathError("unreachable")
            numbers, edges = sp.path_with_edges(dst)
            transfer_count = sp.get_transfer_count(dst)
        except NoPathError:
            limit = ""
            if config.max_transfers is not None:
                limit = f" within {config.max_transfers} transfer(s)"
            raise RouteQueryError(f"No route found from '{start}' to '{end}'{limit}")
        except (ValueError, KeyError) as exc:
            raise RouteQueryError(f"Path calculation failed: {exc}")

        names = [graph.name_of(n) for n in numbers]
        total_distance = sum(e.distance for e in edges)

        try:
            fare = Sum_money(total_distance)
            est_time = calculate_estimated_time(total_distance, transfer_count)
        except (ValueError, ArithmeticError) as exc:
            raise RouteQueryError(f"Fare calculation failed: {exc}")

        transfers, segments, lines = analyze_route(names, edges, graph)

        return RouteResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=list(config.preferred_lines),
            stations=names,
            edges=edges,
            total_distance_m=total_distance,
            transfer_count=transfer_count,
            fare_yuan=fare,
            estimated_time_min=est_time,
            lines=lines,
            transfers=transfers,
            segments=segments,
        )
