"""Path visualization and export.

Produces console text and structured JSON reports for a route, and writes
reports to files.
"""

import json
import os
from dataclasses import asdict, dataclass
from typing import Optional

from models import Query, Route
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
)
from route_planner import summarize_route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Least transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: ``text`` or ``json``.
        content: The rendered content.
        output_file: Path the report was exported to, if any.
    """

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(meters: float) -> str:
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(query: Query, route: Route) -> str:
    """Render a human-readable console report."""
    summary = summarize_route(route)
    max_transfers = query.max_transfers if query.max_transfers is not None else "unlimited"
    out = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Query mode       : {MODE_LABELS.get(query.mode, query.mode)}",
        f"Max transfers    : {max_transfers}",
        f"Line preference  : {query.line_preference or 'none'}",
        "",
        f"Station sequence ({len(route.stations)} stations):",
        "  " + " -> ".join(route.stations),
        "",
        "Line segments:",
    ]
    if route.segments:
        for index, segment in enumerate(route.segments, 1):
            out.append(
                f"  {index}. {segment.line}: {segment.stations[0]} -> "
                f"{segment.stations[-1]} ({len(segment.stations)} stations)"
            )
    else:
        out.append("  (no travel required)")

    out.append("")
    out.append(f"Transfer stations ({len(route.transfers)}):")
    if route.transfers:
        for transfer in route.transfers:
            out.append(
                f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("  none")

    out.extend(
        [
            "",
            f"Lines involved   : {', '.join(route.lines) if route.lines else 'none'}",
            f"Total distance   : {format_distance(route.total_distance_m)}",
            f"Transfer count   : {summary.transfer_count}",
            f"Estimated time   : {summary.estimated_time_minutes:.1f} minutes",
            "",
            f"Fare: {summary.total_fare_yuan} yuan",
        ]
    )
    return "\n".join(out)


def render_json(query: Query, route: Route) -> str:
    """Render a structured JSON report for programmatic integration."""
    summary = summarize_route(route)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.stations),
        "distance_m": route.total_distance_m,
        "distance_km": round(summary.total_distance_km, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": list(route.lines),
        "transfers": [asdict(t) for t in route.transfers],
        "segments": [
            {"line": seg.line, "stations": list(seg.stations)} for seg in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(query: Query, route: Route, fmt: str = FORMAT_TEXT) -> Report:
    """Render a route in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        content = render_text(query, route)
    elif fmt == FORMAT_JSON:
        content = render_json(query, route)
    else:
        raise ValueError(f"Unsupported format {fmt!r}; expected one of {SUPPORTED_FORMATS}")
    return Report(format=fmt, content=content)


def export_report(report: Report, path: str) -> str:
    """Write a report to a file (UTF-8), creating parent directories if needed.

    Returns:
        The absolute path of the written file.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
    report.output_file = absolute
    return absolute
