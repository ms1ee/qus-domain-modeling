"""Query handling: input parsing, station validation, and route computation.

QueryService resolves station names, runs the shortest-path search, derives
transfers, line segments, distance, fare, and estimated time, and returns a
RouteResult that the report module renders.
"""

from dataclasses import dataclass, field
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import SHORTEST_DISTANCE, PathfindingConfig, ShortestPath

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for all user-facing query errors."""


class InputFormatError(QueryError):
    """The raw input text does not follow the 'Start; End' format."""


class InvalidStationError(QueryError):
    """A station name does not exist in the network."""


class LogicalQueryError(QueryError):
    """The query is logically invalid (e.g. identical start and end stations)."""


class PathNotFoundError(QueryError):
    """No path satisfies the query constraints."""


class PathCalculationError(QueryError):
    """An unexpected failure occurred during path calculation."""


class FareCalculationError(QueryError):
    """The fare could not be calculated for the route."""


@dataclass
class Query:
    """A passenger query."""

    start_station: str
    end_station: str
    mode: str = SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: list = field(default_factory=list)


@dataclass
class TransferInfo:
    """A transfer event: the station where the passenger changes from one line to another."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """The complete answer to a query."""

    query: Query
    station_names: list
    edges: list
    total_distance_m: float
    transfer_count: int
    transfers: list
    lines: list
    fare_yuan: int
    estimated_time_min: float


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        InputFormatError: if the separator count or empty parts are wrong.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = str(text).split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


class QueryService:
    """Runs passenger queries against a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def resolve_station(self, raw, role):
        """Standardize a station name; ``role`` is 'Starting' or 'Ending' for messages."""
        name = self.network.resolve_station_name(raw)
        if name is None:
            raise InvalidStationError(
                f"{role} station '{raw}' does not exist, please check the station name"
            )
        return name

    def run(self, query):
        """Compute the route, fare, and summary for a query.

        Raises:
            QueryError subclasses describing the failure.
        """
        start = self.resolve_station(query.start_station, "Starting")
        end = self.resolve_station(query.end_station, "Ending")
        if start == end:
            raise LogicalQueryError("Starting station cannot be the same as the ending station")

        try:
            config = PathfindingConfig(
                mode=query.mode,
                max_transfers=query.max_transfers,
                preferred_lines=query.line_preference,
            )
        except ValueError as exc:
            raise QueryError(str(exc)) from exc

        try:
            sp = ShortestPath(self.network.graph, self.network.number_of(start), config)
            target = self.network.number_of(end)
            if not sp.has_path_to(target):
                raise PathNotFoundError(
                    f"No route found from '{start}' to '{end}' under the given constraints"
                )
            numbers, edges = sp.path_with_edges(target)
        except QueryError:
            raise
        except Exception as exc:
            raise PathCalculationError(f"Path calculation failed: {exc}") from exc

        station_names = [self.network.name_of(number) for number in numbers]
        total_distance = sum(edge.weight for edge in edges)

        transfers = []
        for index in range(1, len(edges)):
            if edges[index].line != edges[index - 1].line:
                transfers.append(
                    TransferInfo(station_names[index], edges[index - 1].line, edges[index].line)
                )

        lines = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, len(transfers))
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

        resolved = Query(
            start_station=start,
            end_station=end,
            mode=query.mode,
            max_transfers=query.max_transfers,
            line_preference=list(query.line_preference),
        )
        return RouteResult(
            query=resolved,
            station_names=station_names,
            edges=edges,
            total_distance_m=total_distance,
            transfer_count=len(transfers),
            transfers=transfers,
            lines=lines,
            fare_yuan=fare,
            estimated_time_min=estimated,
        )
