"""Route planning service: combines the graph, shortest path search and fare calculation."""

from dataclasses import dataclass, field
from datetime import datetime

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class StationNotFoundError(Exception):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, role, name):
        self.role = role
        self.name = name
        super().__init__(f"{role} station '{name}' does not exist, please check the station name")


class FareCalculationError(Exception):
    """Raised when the fare or travel time cannot be calculated."""


@dataclass
class Query:
    """A passenger query.

    Attributes:
        start_station: standardized starting station name.
        end_station: standardized ending station name.
        mode: path query mode.
        max_transfers: maximum transfers, or None for no limit.
        line_preference: preferred line(s) as a string, or None.
        timestamp: time the query was made.
    """

    start_station: str
    end_station: str
    mode: str
    max_transfers: object
    line_preference: object
    timestamp: datetime


@dataclass
class TransferInfo:
    """A transfer event at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A contiguous part of the journey on one line."""

    line: str
    stations: list = field(default_factory=list)


@dataclass
class Route:
    """The computed route answering a query.

    Attributes:
        query: the Query this route answers.
        station_names: ordered station names from start to end.
        edges: ordered Edge objects traversed.
        total_distance_meters: total travelled distance.
        transfer_count: number of transfers.
        estimated_time_minutes: estimated travel time.
        fare_yuan: fare in yuan.
        lines: ordered unique line names involved.
        transfers: list of TransferInfo.
        segments: list of LineSegment.
    """

    query: Query
    station_names: list
    edges: list
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    lines: list
    transfers: list
    segments: list

    @property
    def start_station(self):
        return self.query.start_station

    @property
    def end_station(self):
        return self.query.end_station

    @property
    def total_distance_km(self):
        return self.total_distance_meters / 1000.0


def standardize_station_name(graph, raw_name):
    """Map user input to an official station name.

    Matching is tried in this order: exact match, case-insensitive match,
    case- and space-insensitive match. Returns None if no unique match exists.
    """
    if raw_name is None:
        return None
    cleaned = " ".join(str(raw_name).split())
    if not cleaned:
        return None
    names = graph.stations()
    if cleaned in graph.station_to_number:
        return cleaned

    folded = cleaned.casefold()
    matches = [name for name in names if name.casefold() == folded]
    if len(matches) == 1:
        return matches[0]

    compact = folded.replace(" ", "")
    matches = [name for name in names if name.casefold().replace(" ", "") == compact]
    if len(matches) == 1:
        return matches[0]
    return None


def _find_transfers(station_names, edges):
    """Identify the stations where the journey changes line."""
    transfers = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        current_line = edges[index].line
        if previous_line != current_line:
            transfers.append(TransferInfo(station_names[index], previous_line, current_line))
    return transfers


def _build_segments(station_names, edges):
    """Group consecutive edges by line into LineSegment objects."""
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    current_stations = [station_names[0], station_names[1]]
    for index in range(1, len(edges)):
        if edges[index].line == current_line:
            current_stations.append(station_names[index + 1])
        else:
            segments.append(LineSegment(current_line, current_stations))
            current_line = edges[index].line
            current_stations = [station_names[index], station_names[index + 1]]
    segments.append(LineSegment(current_line, current_stations))
    return segments


def plan_route(graph, start_raw, end_raw, config=None):
    """Compute the route, fare and summary information for a query.

    Args:
        graph: the subway Graph.
        start_raw: starting station name as typed by the user.
        end_raw: ending station name as typed by the user.
        config: PathfindingConfig, or None for defaults.

    Returns:
        Route: the complete route result.

    Raises:
        StationNotFoundError: if a station name is unknown.
        ValueError: if the start and end stations are identical.
        PathNotFoundError: if no path satisfies the constraints.
        FareCalculationError: if the fare cannot be computed.
    """
    config = config or PathfindingConfig()

    start = standardize_station_name(graph, start_raw)
    if start is None:
        raise StationNotFoundError("Starting", start_raw)
    end = standardize_station_name(graph, end_raw)
    if end is None:
        raise StationNotFoundError("Ending", end_raw)
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = graph.number_of(start)
    target = graph.number_of(end)
    shortest = ShortestPath(graph, source, config)
    numbers, edges = shortest.path_with_edges(target)
    transfer_count = shortest.get_transfer_count(target)

    station_names = [graph.name_of(number) for number in numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfers = _find_transfers(station_names, edges)
    segments = _build_segments(station_names, edges)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    try:
        fare_yuan = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except Exception as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines) or None,
        timestamp=datetime.now(),
    )
    return Route(
        query=query,
        station_names=station_names,
        edges=edges,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        fare_yuan=fare_yuan,
        lines=lines,
        transfers=transfers,
        segments=segments,
    )
