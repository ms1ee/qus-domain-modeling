"""Path visualization and report export (console text, JSON, file output)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from src.models import Query, Route
from src.route_planner import parse_line_preference


def format_distance(meters: float) -> str:
    """Format a distance showing meters for short trips and kilometers for long trips."""
    km = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({km:.3f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def build_summary(route: Route) -> Dict[str, Any]:
    """Extract key figures of a route."""
    return {
        "total_distance_km": round(route.total_distance_km, 3),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def format_text(query: Query, route: Route) -> str:
    """Render a human-readable console report."""
    rule = "=" * 56
    max_t = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    lines = [
        rule,
        "Beijing Subway Fare Report",
        rule,
        f"Query: {query.start_station} -> {query.end_station}",
        f"Mode: {query.mode}",
        f"Max transfers: {max_t}",
        f"Line preference: {query.line_preference or 'none'}",
        "",
        f"Route ({len(route.station_sequence)} stations):",
        "  " + " -> ".join(route.station_sequence),
        "",
        "Line segments:",
    ]
    for index, segment in enumerate(route.segments, start=1):
        lines.append(
            f"  {index}. [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]}"
            f" ({len(segment.stations)} stations)"
        )
    lines.append("")
    lines.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("  none")
    lines.extend(
        [
            "",
            f"Lines involved: {', '.join(route.lines_used)}",
            f"Total distance: {format_distance(route.total_distance_meters)}",
            f"Transfer count: {route.transfer_count}",
            f"Estimated time: {route.estimated_time_minutes:.0f} min",
            f"Fare: {route.fare_yuan} yuan",
            rule,
        ]
    )
    return "\n".join(lines)


def format_json(query: Query, route: Route) -> str:
    """Render the report as a JSON document for programmatic use."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": parse_line_preference(query.line_preference),
        },
        "path": route.station_sequence,
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(route.total_distance_km, 3),
        "fare": route.fare_yuan,
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": round(route.estimated_time_minutes, 2),
        "transfer_count": route.transfer_count,
        "lines": route.lines_used,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [{"line": s.line, "stations": s.stations} for s in route.segments],
        "summary": build_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(query: Query, route: Route, fmt: str = "text") -> str:
    """Render the report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(query, route)
    if fmt == "text":
        return format_text(query, route)
    raise ValueError(f"unsupported output format {fmt!r}")


def write_report(content: str, output_file: str) -> None:
    """Write report content to a file (UTF-8), creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as fh:
        fh.write(content)
        if not content.endswith("\n"):
            fh.write("\n")
