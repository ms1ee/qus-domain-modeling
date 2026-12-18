"""Path visualization, summaries and report export (text and JSON)."""

import json

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER  # noqa: F401 (documented constants)

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers (plus meters) for long ones."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def summarize(result):
    """Extract the key path summary values (distance kept in meters)."""
    return {
        "distance_m": result.distance_m,
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 1),
    }


def line_segments(result):
    """Group consecutive path edges by line.

    Returns a list of dicts: {"line": str, "stations": [str, ...]} in travel order.
    """
    names = result.stations
    edges = result.edges
    if not edges:
        return []
    segments = []
    current = edges[0].line
    segment = [names[0]]
    for i, edge in enumerate(edges):
        if edge.line != current:
            segments.append({"line": current, "stations": segment})
            current = edge.line
            segment = [names[i]]
        segment.append(names[i + 1])
    segments.append({"line": current, "stations": segment})
    return segments


def format_text(result):
    """Render a console-friendly text report."""
    out = []
    out.append("=" * 60)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Query mode: {MODE_LABELS.get(result.mode, result.mode)}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append("")
    out.append("Station sequence (end to start):")
    out.append("  " + " -> ".join(reversed(result.stations)))
    out.append("")
    out.append("Line segments (travel order):")
    for seg in line_segments(result):
        out.append(f"  [{seg['line']}] {' -> '.join(seg['stations'])}")
    out.append("")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    if result.transfer_stations:
        out.append("Transfer stations:")
        for t in result.transfer_stations:
            out.append(f"  {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Estimated time: {result.estimated_time:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_data(result):
    """Build the structured (JSON-serializable) representation of a query result."""
    summary = summarize(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.stations,
        "distance_m": summary["distance_m"],
        "distance_km": round(result.distance_m / 1000.0, 2),
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "transfer_stations": result.transfer_stations,
        "lines": result.lines,
        "line_segments": line_segments(result),
        "notes": result.notes,
    }


def format_json(result):
    """Render the structured JSON report."""
    return json.dumps(build_json_data(result), ensure_ascii=False, indent=2)


def format_result(result, fmt="text"):
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"Unsupported output format: {fmt}")
