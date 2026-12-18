"""Path visualization, summary generation and report export."""

import json
from dataclasses import dataclass
from typing import Optional

from src.fare_calculator import Sum_money
from src.models import PathQuery, Route

REPORT_SEPARATOR = "=" * 60


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report in a given format."""

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(distance_m: float) -> str:
    """Show meters for short distances and kilometers for long distances."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def format_fare(fare: int) -> str:
    """Format the fare line as required by the specification."""
    return f"Fare: {fare} yuan"


def summarize_route(route: Route) -> PathSummary:
    """Compute the path summary (distance in km, fare, transfers, time)."""
    fare = Sum_money(route.total_distance)
    return PathSummary(
        total_distance_km=route.total_distance / 1000.0,
        total_fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time,
    )


def _max_text(value) -> str:
    return "unlimited" if value is None else str(value)


def build_text_report(query: PathQuery, route: Route, summary: PathSummary) -> str:
    """Render a console-friendly text report."""
    lines = [
        REPORT_SEPARATOR,
        "Beijing Subway Fare Query",
        REPORT_SEPARATOR,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Mode             : {query.mode}",
        f"Max transfers    : {_max_text(query.max_transfers)}",
        f"Line preference  : {query.line_preference or 'none'}",
        "",
        f"Station sequence ({len(route.station_sequence)} stations):",
        "  " + " -> ".join(route.station_sequence),
        "",
        "Route segments:",
    ]
    for index, segment in enumerate(route.segments, start=1):
        lines.append(f"  {index}. [{segment.line}] {' -> '.join(segment.stations)}")
        if index < len(route.segments):
            lines.append(f"     -- transfer at {segment.stations[-1]} --")
    if not route.segments:
        lines.append("  (no travel required)")

    lines.append("")
    if route.transfers:
        lines.append("Transfer stations:")
        for transfer in route.transfers:
            lines.append(f"  - {transfer.station_name} "
                         f"(lines: {', '.join(transfer.lines_involved)})")
    else:
        lines.append("Transfer stations: none")

    lines += [
        "",
        f"Lines involved   : {', '.join(route.involved_lines) or 'none'}",
        f"Total distance   : {format_distance(route.total_distance)}",
        f"Transfers        : {summary.transfer_count}",
        f"Estimated time   : {summary.estimated_time_minutes:.1f} minutes",
        REPORT_SEPARATOR,
        format_fare(summary.total_fare),
        REPORT_SEPARATOR,
    ]
    return "\n".join(lines)


def build_json_report(query: PathQuery, route: Route, summary: PathSummary) -> str:
    """Render a structured JSON report for programmatic use."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.station_sequence,
        "distance_m": route.total_distance,
        "distance_km": round(summary.total_distance_km, 3),
        "fare": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "involved_lines": route.involved_lines,
        "transfers": [
            {"station": t.station_name, "lines": t.lines_involved}
            for t in route.transfers
        ],
        "segments": [
            {"line": s.line, "stations": s.stations} for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(fmt: str, query: PathQuery, route: Route, summary: PathSummary) -> PathReport:
    """Render a report in the requested format ('text' or 'json')."""
    normalized = (fmt or "text").lower()
    if normalized == "text":
        content = build_text_report(query, route, summary)
    elif normalized == "json":
        content = build_json_report(query, route, summary)
    else:
        raise ValueError(f"Unsupported output format: {fmt}")
    return PathReport(format=normalized, content=content)
