"""
Report generation for planned routes.

Renders a ``Route`` as console-formatted text or as structured JSON.
"""

from __future__ import annotations

import json

from models import Report, Route

SUPPORTED_FORMATS = ("text", "json")


def format_distance(meters: float) -> str:
    """Show meters for short distances (< 1 km) and kilometers otherwise, with both units."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(route: Route) -> dict:
    """Extract key figures from a route."""
    return {
        "total_distance_km": round(route.total_distance_m / 1000.0, 3),
        "total_distance_m": route.total_distance_m,
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_min": route.estimated_time_min,
    }


def text_report(route: Route) -> str:
    """Console-formatted report with path details, transfers and fare."""
    query = route.query
    lines = [
        "=== Beijing Subway Fare Query ===",
        f"From: {query.start_station}",
        f"To: {query.end_station}",
        f"Mode: {query.mode}",
    ]
    if query.max_transfers is not None:
        lines.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        lines.append(f"Line preference: {query.line_preference}")
    lines.append("")
    lines.append(f"Stations ({len(route.stations)}): " + " -> ".join(route.stations))
    lines.append("Route details:")
    for segment in route.segments:
        lines.append(
            f"  [{segment.line_name}] {segment.from_station} -> {segment.to_station} "
            f"({format_distance(segment.distance_m)})"
        )
    if route.transfers:
        lines.append("Transfers:")
        for transfer in route.transfers:
            lines.append(f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("Transfers: none")
    lines.append(f"Total distance: {format_distance(route.total_distance_m)}")
    lines.append(f"Number of transfers: {route.transfer_count}")
    lines.append("Involved lines: " + ", ".join(route.involved_lines))
    lines.append(f"Estimated time: {route.estimated_time_min:.1f} minutes")
    lines.append(f"Fare: {route.fare_yuan} yuan")
    return "\n".join(lines)


def json_report(route: Route) -> str:
    """Structured JSON report for programmatic integration."""
    query = route.query
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.stations),
        "distance": {
            "meters": route.total_distance_m,
            "kilometers": round(route.total_distance_m / 1000.0, 3),
        },
        "fare": route.fare_yuan,
        "estimated_time_minutes": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "involved_lines": list(route.involved_lines),
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {
                "from_station": s.from_station,
                "to_station": s.to_station,
                "line": s.line_name,
                "distance_m": s.distance_m,
            }
            for s in route.segments
        ],
        "summary": build_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(route: Route, fmt: str = "text") -> Report:
    """Render a route in the requested format ('text' or 'json')."""
    if fmt == "text":
        return Report(format="text", content=text_report(route))
    if fmt == "json":
        return Report(format="json", content=json_report(route))
    raise ValueError(f"Unsupported output format '{fmt}'")
