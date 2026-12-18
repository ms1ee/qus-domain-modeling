"""Path visualization and export.

Supports:
    - console text reports (station sequence, segments, transfers, fare)
    - JSON reports for programmatic integration
    - path summaries (distance in km, fare, transfers, estimated time)
    - appending reports to an output file
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .errors import SubwayError
from .models import IntegrityReport, PathSummary, Report, Route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)

#: Distances below this value are shown primarily in meters.
SHORT_DISTANCE_THRESHOLD_M = 1000.0

_SEPARATOR = "=" * 56


def format_distance(meters: float) -> str:
    """Format a distance: meters for short trips, kilometers for long ones.

    Examples:
        ``format_distance(850)``   -> ``'850 m (0.85 km)'``
        ``format_distance(12350)`` -> ``'12.35 km (12350 m)'``
    """
    if meters < SHORT_DISTANCE_THRESHOLD_M:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_summary(route: Route) -> PathSummary:
    """Extract the key figures of a route into a ``PathSummary``."""
    return PathSummary(
        total_distance_km=round(route.total_distance_m / 1000.0, 3),
        total_fare_yuan=route.fare.amount_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_min,
    )


def render_text(route: Route) -> str:
    """Render a route as a human-readable console report."""
    query = route.query
    lines: List[str] = [
        _SEPARATOR,
        "Beijing Subway Route Query",
        _SEPARATOR,
        f"From: {query.start_station}",
        f"To: {query.end_station}",
        f"Mode: {query.mode}",
        f"Queried at: {query.timestamp:%Y-%m-%d %H:%M:%S}",
        "",
        f"Station sequence ({len(route.stations)} stations):",
    ]
    for position, name in enumerate(route.stations, start=1):
        lines.append(f"  {position:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    for segment in route.segments:
        stops = len(segment.stations) - 1
        lines.append(f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
                     f"({stops} stop(s), {format_distance(segment.distance_m)})")

    lines.append("")
    if route.transfers:
        lines.append("Transfer stations:")
        for transfer in route.transfers:
            lines.append(f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("Transfer stations: none")
    lines.append(f"Lines involved: {', '.join(route.involved_lines)}")

    lines.append("")
    lines.append(f"Total distance: {format_distance(route.total_distance_m)}")
    lines.append(f"Transfers: {route.transfer_count}")
    lines.append(f"Estimated time: {route.estimated_time_min:.1f} minutes")
    lines.append(f"Fare: {route.fare.amount_yuan} yuan")
    lines.append(_SEPARATOR)
    return "\n".join(lines)


def route_to_dict(route: Route) -> Dict[str, Any]:
    """Convert a route into a JSON-serializable dictionary."""
    query = route.query
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": list(route.stations),
        "distance_m": round(route.total_distance_m, 2),
        "distance_km": round(route.total_distance_m / 1000.0, 3),
        "fare_yuan": route.fare.amount_yuan,
        "estimated_time_minutes": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "involved_lines": list(route.involved_lines),
        "segments": [
            {
                "line": segment.line,
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "distance_m": round(segment.distance_m, 2),
                "stations": list(segment.stations),
            }
            for segment in route.segments
        ],
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
    }


def render_json(route: Route) -> str:
    """Render a route as a pretty-printed JSON document."""
    return json.dumps(route_to_dict(route), ensure_ascii=False, indent=2)


def make_report(route: Route, fmt: str = FORMAT_TEXT) -> Report:
    """Render a route in the requested format.

    Raises:
        SubwayError: If the format is not supported.
    """
    normalized = (fmt or FORMAT_TEXT).lower()
    if normalized == FORMAT_TEXT:
        content = render_text(route)
    elif normalized == FORMAT_JSON:
        content = render_json(route)
    else:
        raise SubwayError(f"Unsupported output format '{fmt}'; use one of {SUPPORTED_FORMATS}")
    return Report(format=normalized, content=content)


def write_report(report: Report, output_file: str) -> str:
    """Append a rendered report to ``output_file`` and return the path.

    Each report is separated from the previous one by a blank line.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content + "\n\n")
    report.output_file = output_file
    return output_file


def render_integrity_report(report: IntegrityReport) -> str:
    """Render the result of a data integrity check as text."""
    lines = [
        _SEPARATOR,
        "Subway data integrity check",
        f"Checked at: {report.checked_at:%Y-%m-%d %H:%M:%S}",
        f"Result: {'PASSED' if report.passed else 'FAILED'}",
    ]
    if report.errors:
        lines.append(f"Problems found ({len(report.errors)}):")
        for error in report.errors:
            lines.append(f"  - {error}")
    else:
        lines.append("No problems found.")
    lines.append(_SEPARATOR)
    return "\n".join(lines)
