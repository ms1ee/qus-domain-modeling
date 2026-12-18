"""Route construction, summary generation and report formatting."""

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import SubwayNetwork
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


@dataclass
class RouteSegment:
    """A run of consecutive stations travelled on one line."""

    line_name: str
    distance_meters: float
    station_names: List[str]

    @property
    def start_name(self) -> str:
        return self.station_names[0]

    @property
    def end_name(self) -> str:
        return self.station_names[-1]


@dataclass
class TransferInfo:
    """A transfer between two lines at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A computed journey."""

    start_name: str
    end_name: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    station_names: List[str]
    total_distance_meters: float
    transfer_count: int
    segments: List[RouteSegment] = field(default_factory=list)
    transfers: List[TransferInfo] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def build_route(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """Compute the route between two stations.

    Raises:
        KeyError: If a station name is unknown.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    start_num = network.station_number(start_name)
    end_num = network.station_number(end_name)

    search = ShortestPath(network.graph, start_num, config)
    if not search.has_path_to(end_num):
        limit = "" if config.max_transfers is None else f" with at most {config.max_transfers} transfer(s)"
        raise PathNotFoundError(f"no route found between '{start_name}' and '{end_name}'{limit}")

    nodes, edges = search.path_with_edges(end_num)
    names = [network.station_name(node) for node in nodes]

    segments: List[RouteSegment] = []
    transfers: List[TransferInfo] = []
    for index, edge in enumerate(edges):
        from_name = names[index]
        to_name = names[index + 1]
        if segments and segments[-1].line_name == edge.line:
            segment = segments[-1]
            segment.station_names.append(to_name)
            segment.distance_meters += edge.distance
        else:
            if segments:
                transfers.append(
                    TransferInfo(station_name=from_name, from_line=segments[-1].line_name, to_line=edge.line)
                )
            segments.append(RouteSegment(edge.line, float(edge.distance), [from_name, to_name]))

    lines: List[str] = []
    for segment in segments:
        if segment.line_name not in lines:
            lines.append(segment.line_name)

    total_distance = float(sum(edge.distance for edge in edges))
    return Route(
        start_name=start_name,
        end_name=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        station_names=names,
        total_distance_meters=total_distance,
        transfer_count=search.get_transfer_count(end_num),
        segments=segments,
        transfers=transfers,
        lines=lines,
    )


def summarize_route(route: Route) -> PathSummary:
    """Extract total distance, fare, transfers and estimated time from a route."""
    meters = route.total_distance_meters
    return PathSummary(
        total_distance_km=round(meters / 1000.0, 3),
        total_fare=Sum_money(meters),
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(calculate_estimated_time(meters, route.transfer_count), 2),
    )


def format_distance(meters: float) -> str:
    """Show short distances in meters and long distances in kilometers."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text_report(route: Route, summary: PathSummary) -> str:
    """Render a human-readable console report."""
    separator = "=" * 60
    max_text = "unlimited" if route.max_transfers is None else str(route.max_transfers)
    pref_text = ", ".join(route.preferred_lines) if route.preferred_lines else "none"
    out: List[str] = [
        separator,
        "Beijing Subway Fare Query",
        separator,
        f"Start station : {route.start_name}",
        f"End station   : {route.end_name}",
        f"Mode          : {route.mode}",
        f"Max transfers : {max_text}",
        f"Line preference: {pref_text}",
        "-" * 60,
        f"Station sequence ({len(route.station_names)} stations):",
        "  " + " -> ".join(route.station_names),
        "",
        "Line segments:",
    ]
    if not route.segments:
        out.append("  (no travel required: start and end are the same station)")
    for index, segment in enumerate(route.segments, start=1):
        stops = len(segment.station_names) - 1
        out.append(
            f"  {index}. {segment.line_name}: {segment.start_name} -> {segment.end_name} "
            f"({stops} stop(s), {format_distance(segment.distance_meters)})"
        )
    out.append("")
    out.append("Transfers:")
    if not route.transfers:
        out.append("  None")
    for transfer in route.transfers:
        out.append(f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
    out.append("")
    out.append(f"Lines involved: {', '.join(route.lines) if route.lines else 'none'}")
    out.append("-" * 60)
    out.append(f"Total distance      : {format_distance(route.total_distance_meters)}")
    out.append(f"Number of transfers : {summary.transfer_count}")
    out.append(f"Estimated time      : {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append(separator)
    return "\n".join(out)


def build_json_payload(route: Route, summary: PathSummary) -> Dict:
    """Build a JSON-serialisable dictionary describing the query and result."""
    return {
        "query": {
            "start": route.start_name,
            "end": route.end_name,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.preferred_lines,
        },
        "path": route.station_names,
        "distance": {
            "meters": round(route.total_distance_meters, 2),
            "kilometers": summary.total_distance_km,
        },
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": route.lines,
        "segments": [
            {
                "line": segment.line_name,
                "from": segment.start_name,
                "to": segment.end_name,
                "stations": segment.station_names,
                "distance_meters": round(segment.distance_meters, 2),
            }
            for segment in route.segments
        ],
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
    }


def format_json_report(route: Route, summary: PathSummary) -> str:
    """Render the report as a JSON document."""
    return json.dumps(build_json_payload(route, summary), ensure_ascii=False, indent=2)


def write_report_file(content: str, path: str) -> str:
    """Write report content to ``path`` (UTF-8), creating parent directories if needed.

    Returns:
        The absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return absolute
