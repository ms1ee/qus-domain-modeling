"""Path visualization and export: summaries, console text and JSON reports."""
from __future__ import annotations

import json
from dataclasses import dataclass

from models import Query, Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report in a given format."""

    format: str
    content: str


def build_summary(route: Route, fare: int) -> PathSummary:
    """Create a ``PathSummary`` from a route and its fare."""
    return PathSummary(
        total_distance_km=round(route.total_distance_meters / 1000.0, 3),
        total_fare_yuan=int(fare),
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(route.estimated_time_minutes, 1),
    )


def format_distance(meters: float) -> str:
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def line_segments(route: Route) -> list[dict]:
    """Group consecutive stops served by the same line into segments."""
    segments: list[dict] = []
    sequence = route.station_sequence
    for index, edge in enumerate(route.edges):
        start = sequence[index]
        end = sequence[index + 1]
        if segments and segments[-1]["line"] == edge.line:
            segments[-1]["end"] = end
            segments[-1]["stops"] += 1
        else:
            segments.append({"line": edge.line, "start": start, "end": end, "stops": 1})
    return segments


def transfer_details(route: Route) -> list[dict]:
    """Return the transfer stations with the lines before and after each change."""
    transfers: list[dict] = []
    sequence = route.station_sequence
    for index in range(1, len(route.edges)):
        previous = route.edges[index - 1]
        current = route.edges[index]
        if previous.line != current.line:
            transfers.append(
                {
                    "station": sequence[index],
                    "from_line": previous.line,
                    "to_line": current.line,
                }
            )
    return transfers


def render_text(query: Query, route: Route, fare: int) -> str:
    """Render a human-readable console report."""
    summary = build_summary(route, fare)
    bar = "=" * 60
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    lines = [
        bar,
        "Beijing Subway Fare Query Result",
        bar,
        f"Query: {query.start_station} -> {query.end_station}",
        f"Mode: {query.mode}",
        f"Max transfers: {max_text}",
        f"Line preference: {query.line_preference or 'none'}",
        "",
        f"Station sequence ({len(route.station_sequence)} stations):",
    ]
    for position, name in enumerate(route.station_sequence, start=1):
        lines.append(f"  {position:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    segments = line_segments(route)
    if not segments:
        lines.append("  (none: start and end are the same station)")
    for segment in segments:
        lines.append(
            f"  [{segment['line']}] {segment['start']} -> {segment['end']} "
            f"({segment['stops']} stops)"
        )

    lines.append("")
    transfers = transfer_details(route)
    lines.append(f"Transfer stations ({len(transfers)}):")
    if not transfers:
        lines.append("  (none)")
    for transfer in transfers:
        lines.append(
            f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
        )
    lines.append(f"Involved lines: {', '.join(route.involved_lines) or 'none'}")

    lines.append("")
    lines.append(f"Total distance: {format_distance(route.total_distance_meters)}")
    lines.append(f"Transfers required: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append(bar)
    return "\n".join(lines)


def render_json(query: Query, route: Route, fare: int) -> str:
    """Render a structured JSON report for programmatic use."""
    summary = build_summary(route, fare)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 1),
        "distance_km": summary.total_distance_km,
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "involved_lines": list(route.involved_lines),
        "segments": line_segments(route),
        "transfers": transfer_details(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(query: Query, route: Route, fare: int, fmt: str = "text") -> PathReport:
    """Render a report in the requested format (``text`` or ``json``).

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == "text":
        return PathReport(format="text", content=render_text(query, route, fare))
    if fmt == "json":
        return PathReport(format="json", content=render_json(query, route, fare))
    raise ValueError(f"Unsupported output format '{fmt}'")
