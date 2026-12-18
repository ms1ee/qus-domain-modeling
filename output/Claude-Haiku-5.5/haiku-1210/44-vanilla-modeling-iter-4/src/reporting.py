"""Path visualization and report export (console text, JSON, and files)."""

import json
import os

from fare_calculator import MINUTES_PER_TRANSFER  # noqa: F401  (documented constant)
from route_service import RouteQuery  # noqa: F401  (type reference)


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def summarize_route(route):
    """Return key summary values of a route."""
    return {
        "total_distance_m": round(route.total_distance, 1),
        "total_distance_km": round(route.total_distance / 1000.0, 3),
        "fare_yuan": route.fare,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(route.estimated_time, 1),
    }


def _line_segments(route):
    """Group the path into consecutive segments travelled on the same line.

    Returns:
        list of tuples ``(line, first_station, last_station, stop_count)``.
    """
    segments = []
    start = 0
    edges = route.edges
    for index, edge in enumerate(edges):
        is_last = index == len(edges) - 1
        if is_last or edges[index + 1].line != edge.line:
            segments.append((edge.line, route.stations[start], route.stations[index + 1], index + 1 - start))
            start = index + 1
    return segments


def build_structured_report(query, route):
    """Build the JSON-serializable report dictionary."""
    return {
        "query": {
            "start": query.start,
            "end": query.end,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": list(query.preferred_lines),
        },
        "path": list(route.stations),
        "distance": {
            "meters": round(route.total_distance, 1),
            "kilometers": round(route.total_distance / 1000.0, 3),
        },
        "fare_yuan": route.fare,
        "estimated_time_minutes": round(route.estimated_time, 1),
        "transfer_count": route.transfer_count,
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
        "lines": list(route.lines),
        "composite_score": round(route.composite_score, 2),
    }


def format_text_report(query, route):
    """Render the console-formatted text report."""
    summary = summarize_route(route)
    preference = ", ".join(query.preferred_lines) if query.preferred_lines else "none"
    max_t = query.max_transfers if query.max_transfers is not None else "unlimited"
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Report")
    out.append("=" * 60)
    out.append(f"From: {query.start}")
    out.append(f"To:   {query.end}")
    out.append(f"Mode: {query.mode} | Max transfers: {max_t} | Line preference: {preference}")
    out.append("")
    out.append(f"Station sequence ({len(route.stations)} stations):")
    for index, name in enumerate(route.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for line, first, last, stops in _line_segments(route):
        out.append(f"  [{line}] {first} -> {last} ({stops} segment(s))")
    out.append("")
    out.append(f"Transfers ({route.transfer_count}):")
    if route.transfers:
        for t in route.transfers:
            out.append(f"  - {t.station_name}: {t.from_line} -> {t.to_line}")
    else:
        out.append("  None")
    out.append("")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(route.total_distance)}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {route.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json_report(query, route):
    """Render the structured JSON report as a string."""
    return json.dumps(build_structured_report(query, route), ensure_ascii=False, indent=2)


def render_report(query, route, fmt):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json_report(query, route)
    if fmt == "text":
        return format_text_report(query, route)
    raise ValueError(f"Unsupported report format '{fmt}'")


def export_report(content, path, append=False):
    """Write report content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
