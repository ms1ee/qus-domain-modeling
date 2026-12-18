"""Route building, path summaries and report rendering (console text and JSON)."""

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .fare_calculator import Sum_money, calculate_estimated_time
from .models import Query, Route, RouteSegment
from .network import SubwayNetwork
from .pathfinding import ShortestPath


def build_route(network: SubwayNetwork, shortest_path: ShortestPath, target_name: str) -> Optional[Route]:
    """Convert a computed shortest path into a Route with segments, fare and time.

    Returns None if the target station is unreachable under the current configuration.
    """
    target = network.number_of(target_name)
    if not shortest_path.has_path(target):
        return None

    numbers, edges = shortest_path.path_with_edges(target)
    names = [network.name_of(number) for number in numbers]

    # Group consecutive edges on the same line into segments.
    segments: List[RouteSegment] = []
    for i, edge in enumerate(edges):
        start_name, end_name = names[i], names[i + 1]
        if segments and segments[-1].line_name == edge.line:
            segments[-1].end_station = end_name
            segments[-1].distance_m += edge.weight
        else:
            segments.append(RouteSegment(edge.line, start_name, end_name, float(edge.weight)))

    # Transfer stations are the boundaries between consecutive segments.
    transfer_stations = [segments[i].start_station for i in range(1, len(segments))]
    lines: List[str] = []
    for segment in segments:
        if segment.line_name not in lines:
            lines.append(segment.line_name)

    total_distance = sum(segment.distance_m for segment in segments)
    transfer_count = shortest_path.get_transfer_count(target)
    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    return Route(
        station_names=names,
        segments=segments,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        transfer_stations=transfer_stations,
        lines=lines,
        fare_yuan=fare,
        estimated_time_min=estimated_time,
    )


def summarize(route: Route) -> Dict[str, Any]:
    """Extract the key figures of a route into a dictionary."""
    return {
        "total_distance_m": round(route.total_distance_m, 2),
        "total_distance_km": round(route.total_distance_km, 3),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(route.estimated_time_min, 1),
        "lines": list(route.lines),
        "transfer_stations": list(route.transfer_stations),
    }


def format_distance(distance_m: float) -> str:
    """Show short distances in meters and long distances in kilometers (both forms)."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def format_text(query: Query, route: Route) -> str:
    """Render a route as a human-readable console report."""
    max_transfers = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    preference = query.line_preference or "none"
    out: List[str] = []
    out.append("=" * 60)
    out.append(f"Route from {query.start_station} to {query.end_station}")
    out.append(f"Mode: {query.mode} | Max transfers: {max_transfers} | Line preference: {preference}")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(route.station_names)} stations):")
    out.append("  " + " -> ".join(route.station_names))
    out.append("")
    out.append("Line segments:")
    for i, segment in enumerate(route.segments, start=1):
        out.append(
            f"  {i}. {segment.line_name}: {segment.start_station} -> {segment.end_station} "
            f"({format_distance(segment.distance_m)})"
        )
    out.append("")
    out.append(f"Total distance: {format_distance(route.total_distance_m)}")
    out.append(f"Transfers: {route.transfer_count}")
    if route.transfer_count:
        out.append("Transfer details:")
        for i in range(1, len(route.segments)):
            prev_seg, seg = route.segments[i - 1], route.segments[i]
            out.append(f"  At {seg.start_station}: {prev_seg.line_name} -> {seg.line_name}")
    else:
        out.append("Transfer details: none")
    out.append("Lines involved: " + ", ".join(route.lines))
    out.append(f"Estimated time: {route.estimated_time_min:.1f} min")
    out.append(f"Fare: {route.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(query: Query, route: Route) -> str:
    """Render a route as a structured JSON document for programmatic use."""
    summary = summarize(route)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": list(route.station_names),
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare_yuan": summary["fare_yuan"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "transfer_stations": summary["transfer_stations"],
        "lines": summary["lines"],
        "segments": [
            {
                "line": seg.line_name,
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "distance_m": round(seg.distance_m, 2),
            }
            for seg in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(query: Query, route: Route, output_format: str) -> str:
    """Render a route in the requested format ("text" or "json")."""
    if output_format == "json":
        return format_json(query, route)
    return format_text(query, route)


@dataclass
class PathReport:
    """A rendered report and, optionally, the file it is exported to."""

    format: str
    content: str
    output_file_path: Optional[str] = None

    def save(self) -> str:
        """Write the report content to ``output_file_path`` (UTF-8). Returns the path."""
        if not self.output_file_path:
            raise ValueError("No output file path specified")
        directory = os.path.dirname(os.path.abspath(self.output_file_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.output_file_path, "w", encoding="utf-8") as handle:
            handle.write(self.content)
            handle.write("\n")
        return self.output_file_path
