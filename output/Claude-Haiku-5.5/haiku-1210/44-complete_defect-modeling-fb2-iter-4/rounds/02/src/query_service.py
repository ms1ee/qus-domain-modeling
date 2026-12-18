"""Query orchestration: input parsing, validation, path and fare computation."""
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath
from subway_network import normalize_station_name

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for all user-facing query errors."""


class InputFormatError(QueryError):
    """The raw query text does not match 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """A station name is not part of the official network."""


class InvalidQueryError(QueryError):
    """Logically invalid query (e.g. identical start and end)."""


class PathNotFoundError(QueryError):
    """No route exists under the given constraints."""


class PathCalculationError(QueryError):
    """Unexpected failure inside the path calculation."""


class FareCalculationError(QueryError):
    """Unexpected failure inside the fare calculation."""


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two normalised names."""
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = str(text).replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start = normalize_station_name(parts[0])
    end = normalize_station_name(parts[1])
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


@dataclass
class RouteResult:
    """Complete result of a successful path query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: object
    line_preference: object
    station_names: list
    edges: list
    total_distance_m: float
    transfer_count: int
    fare_yuan: int
    estimated_time_minutes: float
    _extra: dict = field(default_factory=dict, repr=False)

    @property
    def total_distance_km(self):
        return self.total_distance_m / 1000.0

    @property
    def lines(self):
        """Unique line names used along the route, in order of first use."""
        seen = []
        for edge in self.edges:
            if edge.line not in seen:
                seen.append(edge.line)
        return seen

    @property
    def transfer_details(self):
        """List of transfers: {"station", "from_line", "to_line"}."""
        details = []
        for i in range(1, len(self.edges)):
            previous_line = self.edges[i - 1].line
            current_line = self.edges[i].line
            if previous_line != current_line:
                details.append({
                    "station": self.station_names[i],
                    "from_line": previous_line,
                    "to_line": current_line,
                })
        return details


class PathQueryService:
    """Validates queries and produces RouteResult objects."""

    def __init__(self, network):
        self.network = network

    def resolve_station(self, raw_name, role):
        """Standardise and verify a station name; ``role`` is 'Starting' or 'Ending'."""
        name = normalize_station_name(raw_name)
        if not self.network.has_station(name):
            raise StationNotFoundError(
                f"{role} station '{name}' does not exist, please check the station name")
        return name

    def query(self, start_name, end_name, config=None):
        """Compute the route, distance, transfers, fare and time between two stations."""
        config = config if config is not None else PathfindingConfig()
        start = self.resolve_station(start_name, "Starting")
        end = self.resolve_station(end_name, "Ending")
        if start == end:
            raise InvalidQueryError("Starting station cannot be the same as the ending station")
        for line in config.preferred_lines:
            if line not in self.network.line_names():
                raise InvalidQueryError(
                    f"line '{line}' does not exist, please check the line name")

        try:
            source = self.network.get_station_number(start)
            target = self.network.get_station_number(end)
            path = ShortestPath(self.network.graph, source, config)
            node_numbers, edges = path.path_with_edges(target)
            transfer_count = path.get_transfer_count(target)
        except (ValueError, KeyError) as exc:
            raise PathCalculationError(f"path calculation failed: {exc}") from exc

        if not node_numbers:
            raise PathNotFoundError(
                f"No route found from '{start}' to '{end}' under the given constraints")

        station_names = [self.network.get_station_name(n) for n in node_numbers]
        total_distance = float(sum(edge.distance for edge in edges))

        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, transfer_count)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        return RouteResult(
            start_station=start,
            end_station=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=config.preferred_lines[0] if config.preferred_lines else None,
            station_names=station_names,
            edges=edges,
            total_distance_m=total_distance,
            transfer_count=transfer_count,
            fare_yuan=fare,
            estimated_time_minutes=estimated,
        )
