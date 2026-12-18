"""Path visualization and report export (console text, JSON and file output)."""

from __future__ import annotations

import json
from typing import Any

from src.models import Query, Route


def format_distance(meters: float) -> str:
    """Format a distance using meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km"


def build_summary(route: Route) -> dict[str, Any]:
    """Extract the key figures of a route."""
    return {
        "total_distance_km": round(route.total_distance_meters / 1000.0, 3),
        "total_fare_yuan": route.fare,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def build_segments(route: Route) -> list[tuple[str, list[str]]]:
    """Group consecutive stations by the line they are travelled on.

    Returns:
        A list of ``(line_name, station_names)`` tuples in travel order.
        Adjacent segments share their boundary station.
    """
    segments: list[tuple[str, list[str]]] = []
    if not route.edges:
        return segments
    start_idx = 0
    last = len(route.edges) - 1
    for idx, edge in enumerate(route.edges):
        if idx == last or route.edges[idx + 1].line != edge.line:
            segments.append((edge.line, route.station_names[start_idx:idx + 2]))
            start_idx = idx + 1
    return segments


def format_text_report(query: Query, route: Route) -> str:
    """Render a human-readable console report."""
    transfer_names = {t.station_name for t in route.transfers}
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    pref_text = query.line_preference or "none"
    summary = build_summary(route)

    out: list[str] = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {query.start_station}")
    out.append(f"To: {query.end_station}")
    out.append(f"Mode: {query.mode}  |  Max transfers: {max_text}  |  Line preference: {pref_text}")
    out.append("")
    out.append(f"Station sequence ({len(route.station_names)} stations):")
    for idx, name in enumerate(route.station_names, start=1):
        marker = "  [transfer]" if name in transfer_names else ""
        out.append(f"  {idx:>3}. {name}{marker}")
    out.append("")
    out.append("Line segments:")
    for line, names in build_segments(route):
        out.append(f"  [{line}] " + " -> ".join(names))
    out.append("")
    out.append("Transfer details:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  - none")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append("")
    out.append("Summary:")
    out.append(f"  Total distance: {format_distance(route.total_distance_meters)}"
               f" ({route.total_distance_meters:.0f} m)")
    out.append(f"  Transfers: {summary['transfer_count']}")
    out.append(f"  Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append("")
    out.append(f"Fare: {route.fare} yuan")
    return "\n".join(out)


def build_json_dict(query: Query, route: Route) -> dict[str, Any]:
    """Build the structured (JSON-serialisable) representation of a query result."""
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_names),
        "distance": {
            "meters": round(route.total_distance_meters, 1),
            "kilometers": round(route.total_distance_meters / 1000.0, 3),
        },
        "fare": route.fare,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {"line": line, "stations": names} for line, names in build_segments(route)
        ],
        "summary": build_summary(route),
    }


def format_json_report(query: Query, route: Route, indent: int | None = 2) -> str:
    """Render the query result as a JSON string."""
    return json.dumps(build_json_dict(query, route), ensure_ascii=False, indent=indent)


def render_report(query: Query, route: Route, fmt: str) -> str:
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json_report(query, route, indent=2)
    if fmt == "text":
        return format_text_report(query, route)
    raise ValueError(f"unsupported format '{fmt}'")


def export_report(query: Query, route: Route, fmt: str, output_file: str) -> None:
    """Append a report to a file.

    Text reports are appended as blocks separated by a blank line. JSON
    reports are appended as JSON Lines (one compact object per line).

    Raises:
        OSError: If the file cannot be written.
    """
    if fmt == "json":
        content = format_json_report(query, route, indent=None) + "\n"
    else:
        content = render_report(query, route, fmt) + "\n\n"
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(content)
