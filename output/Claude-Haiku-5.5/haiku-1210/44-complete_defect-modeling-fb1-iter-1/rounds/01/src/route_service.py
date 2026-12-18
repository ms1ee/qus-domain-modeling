"""Query service: validates station queries, computes routes, fares and summaries."""

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

try:
    from .data_loader import SubwayNetwork
    from .fare_calculator import Sum_money, calculate_estimated_time
    from .models import Edge, PathSummary, Route
    from .pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath
except ImportError:
    from data_loader import SubwayNetwork
    from fare_calculator import Sum_money, calculate_estimated_time
    from models import Edge, PathSummary, Route
    from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


class QueryError(Exception):
    """Raised for invalid queries, unknown stations, or unreachable destinations."""


@dataclass
class QueryResult:
    """Complete result of a single fare query."""

    start_station: str
    end_station: str
    config: PathfindingConfig
    route: Route
    fare_yuan: int
    summary: PathSummary


def build_path_summary(route: Route, fare_yuan: int) -> PathSummary:
    """Extract the key figures of a route into a ``PathSummary``."""
    return PathSummary(
        total_distance_km=round(route.total_distance_meters / 1000.0, 3),
        total_fare_yuan=fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


class RouteService:
    """Runs path and fare queries against a loaded subway network."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def query(self, start_name: str, end_name: str,
              config: Optional[PathfindingConfig] = None) -> QueryResult:
        """Compute the optimal route and fare between two stations.

        Raises:
            QueryError: On unknown stations, identical stations, unreachable
                destinations, or when the transfer limit cannot be met.
        """
        config = config or PathfindingConfig()
        if start_name == end_name:
            raise QueryError("Starting station cannot be the same as the ending station")

        source = self._number(start_name, "Starting")
        target = self._number(end_name, "Ending")

        shortest = ShortestPath(self.network.graph, source, config)
        try:
            stations, edges = shortest.path_with_edges(target)
        except PathNotFoundError as exc:
            raise QueryError(
                f"No route found between '{start_name}' and '{end_name}' under the current settings"
            ) from exc

        route = self._build_route(stations, edges)
        if config.max_transfers is not None and route.transfer_count > config.max_transfers:
            raise QueryError(
                f"No route found within {config.max_transfers} transfer(s); "
                f"the best route needs {route.transfer_count}"
            )

        fare = Sum_money(route.total_distance_meters)
        summary = build_path_summary(route, fare)
        return QueryResult(
            start_station=start_name,
            end_station=end_name,
            config=config,
            route=route,
            fare_yuan=fare,
            summary=summary,
        )

    def _number(self, name: str, label: str) -> int:
        """Translate a station name into its graph number."""
        try:
            return self.network.number_of(name)
        except KeyError as exc:
            raise QueryError(
                f"{label} station '{name}' does not exist, please check the station name"
            ) from exc

    def _build_route(self, stations: Sequence[int], edges: Sequence[Edge]) -> Route:
        """Build the human-facing route description from station numbers and edges."""
        names = [self.network.name_of(number) for number in stations]
        total_distance = sum(edge.weight for edge in edges)

        segments: List[Tuple[str, List[str]]] = []
        transfers: List[Tuple[str, str, str]] = []
        if edges:
            current_line = edges[0].line
            segment_stations = [names[0]]
            for index, edge in enumerate(edges):
                if edge.line != current_line:
                    segments.append((current_line, segment_stations))
                    transfers.append((names[index], current_line, edge.line))
                    current_line = edge.line
                    segment_stations = [names[index]]
                segment_stations.append(names[index + 1])
            segments.append((current_line, segment_stations))

        involved: List[str] = []
        for line, _ in segments:
            if line not in involved:
                involved.append(line)

        transfer_count = len(transfers)
        return Route(
            station_sequence=names,
            total_distance_meters=total_distance,
            transfer_count=transfer_count,
            estimated_time_minutes=calculate_estimated_time(total_distance, transfer_count),
            involved_lines=involved,
            segments=segments,
            transfer_stations=transfers,
        )
