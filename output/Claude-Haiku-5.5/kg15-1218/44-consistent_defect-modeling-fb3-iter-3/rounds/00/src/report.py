"""
Path visualization and export module.

Produces console text and JSON reports from a :class:`models.Route`, builds
the path summary, and appends reports to output files.
"""

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class Report:
    """
    A generated report.

    Attributes:
        format: "text" or "json".
        content: Rendered report content.
        output_file: Path the report was written to, or None.
    """

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers (plus meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(route: Route) -> PathSummary:
    """Extract the key figures of a route, including the fare."""
    fare = Sum_money(route.total_distance_meters)
    minutes = calculate_estimated_time(route.total_distance_meters, route.transfer_count)
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare_yuan=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=minutes,
    )


def build_segments(route: Route) -> List[Dict[str, Any]]:
    """Group consecutive edges on the same line into journey segments."""
    segments: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for index, edge in enumerate(route.edges):
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": route.station_names[index],
                "to": route.station_names[index + 1],
                "stops": 0,
                "distance_meters": 0.0,
            }
            segments.append(current)
        current["to"] = route.station_names[index + 1]
        current["stops"] += 1
        current["distance_meters"] += edge.weight
    return segments


def build_transfers(route: Route) -> List[Dict[str, Any]]:
    """Describe each transfer station with the lines involved."""
    transfers: List[Dict[str, Any]] = []
    for index in range(1, len(route.edges)):
        before = route.edges[index - 1]
        after = route.edges[index]
        if before.line != after.line:
            transfers.append(
                {
                    "station": route.station_names[index],
                    "lines": [before.line, after.line],
                }
            )
    return transfers


def render_text(
    route: Route,
    summary: PathSummary,
    origin: str,
    destination: str,
    mode: str,
) -> str:
    """Render a console-formatted text report."""
    out: List[str] = []
    out.append("=" * 60)
    out.append(f"Route query: {origin} -> {destination}")
    out.append(f"Mode: {mode}")
    out.append("-" * 60)

    out.append("Station sequence (destination -> origin):")
    ordered = list(reversed(route.station_names))
    for position, name in enumerate(ordered, 1):
        out.append(f"  {position:>3}. {name}")
    out.append("")

    out.append(f"Total distance: {format_distance(summary.total_distance_meters)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min")
    out.append(f"Lines involved: {', '.join(route.lines) if route.lines else 'none'}")
    out.append("")

    out.append("Journey segments (origin -> destination):")
    for segment in build_segments(route):
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['stops']} stops, {format_distance(segment['distance_meters'])})"
        )
    out.append("")

    transfers = build_transfers(route)
    out.append("Transfer stations:")
    if not transfers:
        out.append("  None")
    for item in transfers:
        out.append(f"  - {item['station']} ({item['lines'][0]} -> {item['lines'][1]})")
    out.append("")

    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(
    route: Route,
    summary: PathSummary,
    origin: str,
    destination: str,
    mode: str,
    max_transfers: Optional[int] = None,
    line_preference: Optional[List[str]] = None,
) -> str:
    """Render a structured JSON report."""
    payload = {
        "query": {
            "origin": origin,
            "destination": destination,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": list(line_preference or []),
        },
        "path": list(reversed(route.station_names)),
        "distance_meters": round(summary.total_distance_meters, 1),
        "distance_km": round(summary.total_distance_meters / 1000.0, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 1),
        "transfer_count": summary.transfer_count,
        "transfer_stations": list(route.transfer_stations),
        "transfers": build_transfers(route),
        "lines": list(route.lines),
        "segments": build_segments(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(
    route: Route,
    origin: str,
    destination: str,
    mode: str,
    fmt: str = "text",
    max_transfers: Optional[int] = None,
    line_preference: Optional[List[str]] = None,
) -> Report:
    """
    Build a report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}', expected one of {SUPPORTED_FORMATS}")
    summary = build_summary(route)
    if fmt == "json":
        content = render_json(route, summary, origin, destination, mode, max_transfers, line_preference)
    else:
        content = render_text(route, summary, origin, destination, mode)
    return Report(format=fmt, content=content, output_file=None)


def write_report(report: Report, path: str) -> None:
    """
    Append a report to a file, creating parent directories as needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n" if report.format == "text" else "\n")
    report.output_file = path
