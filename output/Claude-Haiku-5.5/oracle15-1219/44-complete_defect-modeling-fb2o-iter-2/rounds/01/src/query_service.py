"""Query service: validates stations, computes routes, fares and summaries."""

from datetime import datetime
from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import (
    PathSummary,
    Query,
    QueryResult,
    Route,
    Segment,
    SubwayNetwork,
    TransferPoint,
)
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    ShortestPath,
)
from models import Edge


class QueryError(Exception):
    """Base class for query failures that should be reported to the user."""


class StationNotFoundError(QueryError):
    """A station name does not match any official station."""


class SameStationError(QueryError):
    """Starting and ending stations are identical."""


class NoRouteError(QueryError):
    """No route exists under the given constraints."""


class PathCalculationError(QueryError):
    """An unexpected failure occurred during path calculation."""


class FareCalculationError(QueryError):
    """An unexpected failure occurred during fare calculation."""


class QueryService:
    """Runs passenger queries against a SubwayNetwork."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def resolve_station(self, raw_name: str, role: str) -> str:
        """Standardize a station name entered by the user.

        Args:
            raw_name: user input.
            role: "Starting" or "Ending", used in error messages.

        Raises:
            StationNotFoundError: if the station does not exist.
        """
        official = self.network.resolve_station_name(raw_name)
        if official is None:
            raise StationNotFoundError(
                f"{role} station '{raw_name}' does not exist, please check the station name"
            )
        return official

    def run_query(
        self,
        start_name: str,
        end_name: str,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        line_preference: Optional[str] = None,
    ) -> QueryResult:
        """Compute the route, fare and summary for a journey.

        Raises:
            QueryError (or a subclass) describing the failure.
        """
        start = self.resolve_station(start_name, "Starting")
        end = self.resolve_station(end_name, "Ending")
        if start == end:
            raise SameStationError("Starting station cannot be the same as the ending station")

        preferred: List[str] = []
        if line_preference:
            if line_preference not in self.network.lines:
                raise QueryError(f"Line '{line_preference}' does not exist")
            preferred = [line_preference]

        try:
            config = PathfindingConfig(mode, max_transfers, preferred)
        except ValueError as exc:
            raise QueryError(str(exc)) from exc

        try:
            source_number = self.network.station_to_number[start]
            target_number = self.network.station_to_number[end]
            searcher = ShortestPath(self.network.graph, source_number, config)
            if not searcher.has_path_to(target_number):
                raise NoRouteError(
                    f"No route found between '{start}' and '{end}' under the current constraints"
                )
            numbers, edges = searcher.path_with_edges(target_number)
            transfer_count = searcher.get_transfer_count(target_number)
        except NoRouteError:
            raise
        except Exception as exc:  # defensive: unexpected algorithm failure
            raise PathCalculationError(f"Path calculation failed: {exc}") from exc

        route = self._build_route(numbers, edges, transfer_count)

        try:
            fare = Sum_money(route.total_distance_m)
            minutes = calculate_estimated_time(route.total_distance_m, route.transfer_count)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

        summary = PathSummary(
            total_distance_km=route.total_distance_m / 1000.0,
            total_fare=fare,
            transfer_count=route.transfer_count,
            estimated_time_minutes=minutes,
        )
        query = Query(
            start_station=start,
            end_station=end,
            mode=mode,
            max_transfers=max_transfers,
            line_preference=line_preference,
            timestamp=datetime.now().isoformat(timespec="seconds"),
        )
        return QueryResult(query=query, route=route, summary=summary)

    def _build_route(self, numbers: List[int], edges: List[Edge], transfer_count: int) -> Route:
        """Assemble the Route model: station names, line segments and transfers."""
        names = [self.network.number_to_name[number] for number in numbers]
        segments: List[Segment] = []
        transfers: List[TransferPoint] = []
        total = 0.0

        for index, edge in enumerate(edges):
            total += edge.distance
            if segments and segments[-1].line == edge.line:
                segment = segments[-1]
                segment.end_station = names[index + 1]
                segment.stop_count += 1
                segment.distance_m += edge.distance
            else:
                if segments:
                    transfers.append(
                        TransferPoint(names[index], segments[-1].line, edge.line)
                    )
                segments.append(
                    Segment(edge.line, names[index], names[index + 1], 1, edge.distance)
                )

        lines: List[str] = []
        for segment in segments:
            if segment.line not in lines:
                lines.append(segment.line)

        return Route(
            station_sequence=names,
            segments=segments,
            transfers=transfers,
            total_distance_m=total,
            transfer_count=transfer_count,
            lines=lines,
        )
