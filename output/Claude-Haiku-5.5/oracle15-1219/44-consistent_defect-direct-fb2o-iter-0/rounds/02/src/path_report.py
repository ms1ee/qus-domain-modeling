"""Route computation summary, visualization and export (text and JSON).

compute_route() combines the shortest path search, transfer analysis, fare
calculation and time estimation into a RouteInfo object. The format_* helpers
turn it into console text or structured JSON.
"""

import json
from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from network import StationNotFoundError
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath

METERS_PER_KM = 1000


class RouteError(Exception):
    """Raised when a route cannot be computed or priced."""


@dataclass
class RouteInfo:
    """Result of a route query.

    Attributes:
        start, end: Official station names.
        mode, max_transfers, preferred_lines: The query configuration.
        stations: Station names from start to end.
        edges: Edge objects traversed in start-to-end order (internal use).
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of line changes.
        estimated_time: Estimated minutes.
        lines: Line names used, in order of first use.
        segments: Consecutive same-line sections.
        transfer_stations: Transfer station details.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    edges: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time: float
    lines: List[str]
    segments: List[dict] = field(default_factory=list)
    transfer_stations: List[dict] = field(default_factory=list)


def build_segments(stations, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append(
                {
                    "line": edge.line,
                    "from": stations[index],
                    "to": stations[index + 1],
                    "distance_m": edge.distance,
                    "stops": 1,
                }
            )
        else:
            segments[-1]["to"] = stations[index + 1]
            segments[-1]["distance_m"] += edge.distance
            segments[-1]["stops"] += 1
    return segments


def build_transfer_stations(network, stations, edges):
    """Return details of every station where the line changes."""
    transfers = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        next_line = edges[index].line
        if previous_line != next_line:
            name = stations[index]
            transfers.append(
                {
                    "station": name,
                    "from_line": previous_line,
                    "to_line": next_line,
                    "lines": network.lines_of(name),
                }
            )
    return transfers


def compute_route(network, start_name, end_name, config=None):
    """Compute the route, fare and summary between two official station names.

    Args:
        network: A network.SubwayNetwork instance.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: Optional PathfindingConfig.

    Returns:
        RouteInfo: The complete route description (start-to-end order).

    Raises:
        RouteError: If the route cannot be found, or the fare/time cannot be computed.
    """
    config = config if config is not None else PathfindingConfig()
    if start_name == end_name:
        raise RouteError("Starting station cannot be the same as the ending station")
    try:
        start_number = network.number_of(start_name)
        end_number = network.number_of(end_name)
    except StationNotFoundError as exc:
        raise RouteError(f"Station '{exc}' does not exist") from exc

    try:
        searcher = ShortestPath(network.graph, start_number, config)
        numbers, edges = searcher.path_with_edges(end_number)
        transfer_count = searcher.get_transfer_count(end_number)
    except PathNotFoundError as exc:
        raise RouteError(
            f"No route found from '{start_name}' to '{end_name}' with the given constraints"
        ) from exc

    # path_with_edges backtracks from the end station; convert to start-to-end order.
    numbers = list(reversed(numbers))
    edges = list(reversed(edges))

    stations = [network.name_of(number) for number in numbers]
    distance = sum(edge.distance for edge in edges)
    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteInfo(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
        lines=lines,
        segments=build_segments(stations, edges),
        transfer_stations=build_transfer_stations(network, stations, edges),
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < METERS_PER_KM:
        return f"{meters} m"
    return f"{meters / METERS_PER_KM:.2f} km ({meters} m)"


def build_summary(route):
    """Return the key figures of a route as a dict."""
    return {
        "total_distance_m": route.distance_m,
        "fare": route.fare,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time, 1),
    }


def format_text(route):
    """Render a RouteInfo as console-formatted text."""
    out = []
    out.append("=" * 50)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 50)
    out.append(f"Start: {route.start}")
    out.append(f"End: {route.end}")
    out.append(f"Mode: {route.mode}")
    if route.max_transfers is not None:
        out.append(f"Max transfers: {route.max_transfers}")
    if route.preferred_lines:
        out.append(f"Preferred lines: {', '.join(route.preferred_lines)}")
    out.append("")
    out.append(f"Route ({len(route.stations)} stations):")
    out.append("  " + " -> ".join(route.stations))
    out.append("")
    out.append("Line segments:")
    for segment in route.segments:
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['stops']} stops, {format_distance(segment['distance_m'])})"
        )
    out.append("")
    out.append("Transfers:")
    if not route.transfer_stations:
        out.append("  None (direct trip)")
    else:
        for transfer in route.transfer_stations:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
                f" (lines at station: {', '.join(transfer['lines'])})"
            )
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(route.distance_m)}")
    out.append(f"Transfers: {route.transfer_count}")
    out.append(f"Estimated time: {route.estimated_time:.1f} minutes")
    out.append(f"Fare: {route.fare} yuan")
    return "\n".join(out)


def to_json_dict(route):
    """Return the route as a JSON-serializable dict."""
    return {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "preferred_lines": route.preferred_lines,
        },
        "path": route.stations,
        "distance_m": route.distance_m,
        "distance_km": round(route.distance_m / METERS_PER_KM, 2),
        "fare": route.fare,
        "estimated_time_minutes": round(route.estimated_time, 1),
        "transfer_count": route.transfer_count,
        "lines": route.lines,
        "segments": route.segments,
        "transfer_stations": route.transfer_stations,
        "summary": build_summary(route),
    }


def to_json_text(route, indent=2):
    """Render a RouteInfo as a JSON string (indent=None gives one compact line)."""
    return json.dumps(to_json_dict(route), ensure_ascii=False, indent=indent)


def format_route(route, fmt="text", indent=2):
    """Render a RouteInfo in the requested format ('text' or 'json').

    Raises:
        ValueError: If fmt is not supported.
    """
    if fmt == "text":
        return format_text(route)
    if fmt == "json":
        return to_json_text(route, indent)
    raise ValueError(f"Unsupported output format: {fmt}")
