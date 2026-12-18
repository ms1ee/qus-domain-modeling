"""Application service that turns a user query into a fully priced route."""

from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import LineSegment, Path, Query, TransferPoint
from pathfinding import PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork

FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATORS = (";", "；", ",", "，")


class RouteError(Exception):
    """Base class for route query errors."""


class InputFormatError(RouteError, ValueError):
    """The user input does not follow the 'Start; End' format."""


class StationNotFoundError(RouteError, ValueError):
    """A station name does not exist in the network."""


class SameStationError(RouteError, ValueError):
    """Starting and ending stations are identical."""


class NoRouteError(RouteError):
    """No route exists under the given constraints."""


class CalculationError(RouteError):
    """An unexpected error occurred during path or fare calculation."""


def parse_station_pair(text: str) -> Tuple[str, str]:
    """Split user input of the form 'Start; End' into two raw station names.

    Accepted separators: ';', '；', ',' and '，'.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    if not isinstance(text, str) or not text.strip():
        raise InputFormatError(FORMAT_HINT)
    parts: List[str] = []
    for sep in SEPARATORS:
        if sep in text:
            parts = [part.strip() for part in text.split(sep)]
            break
    else:
        raise InputFormatError(FORMAT_HINT)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(FORMAT_HINT)
    return parts[0], parts[1]


def resolve_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardize and validate the start and end station names.

    Raises:
        StationNotFoundError: If either station does not exist.
        SameStationError: If both stations are identical.
    """
    start = network.standardize_name(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_name(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise SameStationError("Starting station cannot be the same as the ending station")
    return start, end


def _build_segments(stations: List[str], edges: list) -> List[LineSegment]:
    """Group consecutive edges operated by the same line into segments."""
    segments: List[LineSegment] = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(LineSegment(line=edge.line, stations=[stations[index]]))
        segments[-1].stations.append(stations[index + 1])
    return segments


def _build_transfers(segments: List[LineSegment]) -> List[TransferPoint]:
    """Derive transfer points from boundaries between consecutive segments."""
    transfers: List[TransferPoint] = []
    for index in range(1, len(segments)):
        transfers.append(
            TransferPoint(
                station=segments[index].stations[0],
                from_line=segments[index - 1].line,
                to_line=segments[index].line,
            )
        )
    return transfers


def plan_route(
    network: SubwayNetwork,
    start_raw: str,
    end_raw: str,
    config: PathfindingConfig,
) -> Tuple[Query, Path]:
    """Compute the best route, its fare and its summary.

    Args:
        network: The loaded subway network.
        start_raw: Starting station name as typed by the user.
        end_raw: Ending station name as typed by the user.
        config: Path search configuration.

    Returns:
        A tuple (Query, Path).

    Raises:
        StationNotFoundError, SameStationError, NoRouteError, CalculationError.
    """
    start, end = resolve_stations(network, start_raw, end_raw)
    preferred: Optional[str] = ", ".join(config.preferred_lines) if config.preferred_lines else None
    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=preferred,
    )

    try:
        search = ShortestPath(network.graph, network.station_number(start), config)
        target = network.station_number(end)
        if not search.has_path_to(target):
            raise NoRouteError(
                f"No route found from '{start}' to '{end}'"
                + (
                    f" within {config.max_transfers} transfer(s)"
                    if config.max_transfers is not None
                    else ""
                )
            )
        numbers, edges = search.path_with_edges(target)
        transfer_count = search.get_transfer_count(target)
    except RouteError:
        raise
    except Exception as exc:  # noqa: BLE001 - convert any algorithm failure into a domain error
        raise CalculationError(f"Path calculation failed: {exc}") from exc

    try:
        stations = [network.station_name(number) for number in numbers]
        total_distance = float(sum(edge.distance for edge in edges))
        segments = _build_segments(stations, edges)
        transfers = _build_transfers(segments)
        involved: List[str] = []
        for segment in segments:
            if segment.line not in involved:
                involved.append(segment.line)
        fare = Sum_money(total_distance)
        estimated = calculate_estimated_time(total_distance, transfer_count)
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"Fare calculation failed: {exc}") from exc

    path = Path(
        station_sequence=stations,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated,
        involved_lines=involved,
        segments=segments,
        transfers=transfers,
        fare_yuan=fare,
    )
    return query, path
