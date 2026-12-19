"""Path visualization and export.

Renders a ``RouteResult`` as console text or as a structured JSON document,
and builds a short summary dictionary with the key figures.
"""

import json


def build_summary(result):
    """Return the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
        "station_count": len(result.path),
    }


def format_distance(meters):
    """Format a distance showing both meters and kilometers."""
    return f"{meters} m ({meters / 1000.0:.2f} km)"


def format_text(result):
    """Render the route as console-friendly text."""
    lines = []
    lines.append(f"=== Route: {result.start} -> {result.end} ===")
    lines.append(f"Query mode: {result.mode}")
    limit = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    lines.append(f"Max transfers: {limit}")
    preference = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    lines.append(f"Line preference: {preference}")
    lines.append("")

    lines.append(f"Station sequence ({len(result.path)} stations):")
    lines.append("  " + " -> ".join(result.path))
    lines.append("")

    lines.append("Line segments:")
    for index, segment in enumerate(result.segments, start=1):
        lines.append(
            f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['stops']} stop(s), {segment['distance_m']} m)"
        )
    lines.append("")

    lines.append("Transfers:")
    if result.transfers:
        for transfer in result.transfers:
            lines.append(
                f"  - Transfer at {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        lines.append("  No transfers required")
    lines.append("")

    lines.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'none'}")
    lines.append(f"Total distance: {format_distance(result.distance_m)}")
    lines.append(f"Number of transfers: {result.transfer_count}")
    lines.append(f"Estimated travel time: {result.estimated_time_min} min")
    lines.append(f"Fare: {result.fare} yuan")
    return "\n".join(lines)


def to_json_dict(result):
    """Return the structured representation of a route for programmatic use."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": result.path,
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "transfers": result.transfers,
        "segments": result.segments,
        "summary": summary,
    }


def to_json_text(result):
    """Return the JSON report as a formatted string."""
    return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2)


def render(result, fmt):
    """Render a route in the requested format ('text' or 'json')."""
    if fmt == "json":
        return to_json_text(result)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"Unsupported output format '{fmt}'")
