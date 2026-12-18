"""Query processing: input parsing, validation, path and fare computation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for all query-related errors."""


class InputFormatError(QueryError):
    """The user input does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """A station name does not match any official station."""


class LogicValidationError(QueryError):
    """The query is logically invalid (e.g., identical start and end)."""


class PathNotFoundError(QueryError):
    """No route satisfies the query constraints."""


class PathCalculationError(QueryError):
    """An unexpected error occurred during path calculation."""


class FareCalculationError(QueryError):
    """An error occurred while computing the fare."""


@dataclass
class RouteResult:
    """Complete result of a single route query."""

    start: str
    end: str
    config: PathfindingConfig
    stations: list = field(default_factory=list)
    edge_lines: list = field(default_factory=list)
    edge_distances: list = field(default_factory=list)
    distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_time_min: float = 0.0
    lines: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    segments: list = field(default_factory=list)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into its two parts.

    Returns:
        (start_text, end_text) with surrounding whitespace removed.

    Raises:
        InputFormatError: if the format is wrong.
    """
    if not isinstance(text, str):
        raise InputFormatError(FORMAT_MESSAGE)
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


def resolve_station(network, name, role):
    """Standardize a station name against the official list.

    Args:
        role: "Starting" or "Ending" (used in error messages).

    Raises:
        StationNotFoundError: if the station does not exist.
    """
    canonical = network.find_station(name)
    if canonical is None:
        message = f"{role} station '{name}' does not exist, please check the station name"
        hints = network.suggest_stations(name)
        if hints:
            message += f" (did you mean: {', '.join(hints)}?)"
        raise StationNotFoundError(message)
    return canonical


def _build_segments(stations, edge_lines, edge_distances):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    for i, line in enumerate(edge_lines):
        if segments and segments[-1]["line"] == line:
            seg = segments[-1]
            seg["to"] = stations[i + 1]
            seg["hops"] += 1
            seg["distance_m"] += edge_distances[i]
        else:
            segments.append({
                "line": line,
                "from": stations[i],
                "to": stations[i + 1],
                "hops": 1,
                "distance_m": edge_distances[i],
            })
    return segments


def _build_transfers(stations, edge_lines):
    """Identify stations where the travelling line changes."""
    transfers = []
    for i in range(1, len(edge_lines)):
        if edge_lines[i] != edge_lines[i - 1]:
            transfers.append({
                "station": stations[i],
                "from_line": edge_lines[i - 1],
                "to_line": edge_lines[i],
            })
    return transfers


def _unique(values):
    return list(dict.fromkeys(values))


def query_route(network, start_text, end_text, config=None):
    """Execute a route query and compute distance, fare and time.

    Args:
        network: SubwayNetwork instance.
        start_text: user-entered starting station name.
        end_text: user-entered ending station name.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Returns:
        RouteResult describing the optimal route.

    Raises:
        QueryError subclasses on any validation, path or fare failure.
    """
    config = config if config is not None else PathfindingConfig()
    start = resolve_station(network, start_text, "Starting")
    end = resolve_station(network, end_text, "Ending")
    if start == end:
        raise LogicValidationError("Starting station cannot be the same as the ending station")

    src = network.get_number(start)
    dst = network.get_number(end)

    try:
        finder = ShortestPath(network.graph, src, config)
    except Exception as exc:  # pragma: no cover - defensive
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    if not finder.has_path_to(dst):
        raise PathNotFoundError(
            f"no route found from '{start}' to '{end}' under the current settings")

    try:
        numbers, edges = finder.path_with_edges(dst)
        transfer_count = finder.get_transfer_count(dst)
        stations = [network.get_name(n) for n in numbers]
        edge_lines = [e.line for e in edges]
        edge_distances = [e.distance for e in edges]
    except Exception as exc:
        raise PathCalculationError(f"path reconstruction failed: {exc}") from exc

    distance = sum(edge_distances)
    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except Exception as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start,
        end=end,
        config=config,
        stations=stations,
        edge_lines=edge_lines,
        edge_distances=edge_distances,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
        lines=_unique(edge_lines),
        transfers=_build_transfers(stations, edge_lines),
        segments=_build_segments(stations, edge_lines, edge_distances),
    )
