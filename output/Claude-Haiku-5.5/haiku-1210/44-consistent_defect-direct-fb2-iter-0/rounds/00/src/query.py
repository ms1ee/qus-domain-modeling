"""Query service: resolves stations, computes the route, fare and summary.

This module ties together the network model, the path calculation, the fare
calculation and the time estimate into a single QueryResult object that the
report module can render.
"""

from dataclasses import dataclass, field

from errors import LogicValidationError, NoPathError, StationNotFoundError, SubwayError
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class QueryResult:
    """Complete result of a single origin-destination query.

    Attributes:
        origin_input / destination_input: Raw user input.
        origin / destination: Official station names.
        mode: Query mode used.
        max_transfers: Transfer limit used (None = unlimited).
        preferred_lines: Preferred lines used.
        stations: Station names from origin to destination.
        edges: Traversed Edge objects.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfers: Number of transfers.
        estimated_minutes: Estimated travel time in minutes.
        lines: All lines involved, in travel order without duplicates.
        segments: List of {"line": str, "stations": [str]} for each line segment.
        transfer_details: List of {"station", "from_line", "to_line"} dicts.
        notes: Informational notes (e.g. fuzzy station matching).
    """

    origin_input: str
    destination_input: str
    origin: str
    destination: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    edges: list
    distance_m: int
    fare: int
    transfers: int
    estimated_minutes: float
    lines: list
    segments: list
    transfer_details: list
    notes: list = field(default_factory=list)


def _resolve(network, raw, side, notes):
    """Resolve a user-entered station name, recording notes for fuzzy matches."""
    try:
        official, exact = network.resolve_station(raw)
    except StationNotFoundError as exc:
        text = str(raw).strip() if raw is not None else ""
        raise StationNotFoundError(
            f"{side} station '{text}' does not exist, please check the station name"
        ) from exc
    if not exact:
        notes.append(
            f"{side} station '{str(raw).strip()}' not found; matched to nearest station '{official}'"
        )
    return official


def _build_segments(stations, edges):
    """Group consecutive edges of the same line into segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[i - 1].line:
            segments.append({"line": edges[start].line, "stations": stations[start:i + 1]})
            start = i
    return segments


def _build_transfers(segments):
    """Derive transfer stations from consecutive segments."""
    transfers = []
    for k in range(1, len(segments)):
        transfers.append({
            "station": segments[k]["stations"][0],
            "from_line": segments[k - 1]["line"],
            "to_line": segments[k]["line"],
        })
    return transfers


def run_query(network, origin_input, destination_input, config=None):
    """Execute a full fare and route query.

    Args:
        network: network.SubwayNetwork instance.
        origin_input: Starting station name as entered by the user.
        destination_input: Ending station name as entered by the user.
        config: PathfindingConfig (defaults to shortest_distance).

    Returns:
        QueryResult

    Raises:
        StationNotFoundError: If a station cannot be resolved.
        LogicValidationError: If start and end are the same station.
        NoPathError: If no route exists under the configuration.
        SubwayError: If path or fare calculation fails unexpectedly.
    """
    config = config if config is not None else PathfindingConfig()
    notes = []
    origin = _resolve(network, origin_input, "Starting", notes)
    destination = _resolve(network, destination_input, "Ending", notes)

    if origin == destination:
        raise LogicValidationError("Starting station cannot be the same as the ending station")

    src = network.station_number(origin)
    dst = network.station_number(destination)

    try:
        search = ShortestPath(network.graph, src, config)
        node_ids, edges = search.path_with_edges(dst)
        transfer_count = search.get_transfer_count(dst)
    except SubwayError:
        raise
    except Exception as exc:
        raise SubwayError(f"Path calculation failed: {exc}") from exc

    if not node_ids:
        raise NoPathError(
            f"No route found from '{origin}' to '{destination}' under the current settings"
        )

    try:
        distance = sum(edge.distance for edge in edges)
        fare = Sum_money(distance)
        minutes = calculate_estimated_time(distance, transfer_count)
    except (ValueError, TypeError) as exc:
        raise SubwayError(f"Fare calculation failed: {exc}") from exc

    stations = [network.station_name(n) for n in node_ids]
    segments = _build_segments(stations, edges)
    transfer_details = _build_transfers(segments)
    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return QueryResult(
        origin_input=str(origin_input).strip(),
        destination_input=str(destination_input).strip(),
        origin=origin,
        destination=destination,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        distance_m=int(round(distance)),
        fare=fare,
        transfers=transfer_count,
        estimated_minutes=minutes,
        lines=lines,
        segments=segments,
        transfer_details=transfer_details,
        notes=notes,
    )
