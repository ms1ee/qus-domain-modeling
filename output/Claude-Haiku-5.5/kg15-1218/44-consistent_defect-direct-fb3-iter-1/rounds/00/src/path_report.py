"""Path visualization, summary generation and report export."""

import json

from fare_calculator import calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km"


def distance_summary(meters):
    """Distance shown in both meters and kilometers."""
    return f"{meters} m ({meters / 1000:.2f} km)"


def build_summary(route, fare):
    """Key information extracted from a route."""
    minutes = calculate_estimated_time(route.distance, route.transfers)
    return {
        "distance_m": route.distance,
        "fare": fare,
        "transfers": route.transfers,
        "estimated_time_min": round(minutes, 1),
    }


def _segments(route):
    """Group consecutive edges on the same line into (line, station names) segments."""
    segments = []
    if not route.edges:
        return segments
    start = 0
    n = len(route.edges)
    for i in range(1, n + 1):
        if i == n or route.edges[i].line != route.edges[start].line:
            segments.append((route.edges[start].line, route.station_names[start:i + 1]))
            start = i
    return segments


def render_text(route, fare, query=None):
    """Console-formatted report with path details, transfers and fare."""
    summary = build_summary(route, fare)
    out = ["=" * 60, "Beijing Subway Fare Query", "=" * 60]
    if query:
        out.append(f"From: {query.get('start')}    To: {query.get('end')}")
        out.append(f"Mode: {query.get('mode')}")
        if query.get("max_transfers") is not None:
            out.append(f"Max transfers: {query.get('max_transfers')}")
        if query.get("line_preference"):
            out.append("Line preference: " + ", ".join(query["line_preference"]))
        out.append("")

    out.append("Station sequence (end -> start):")
    for idx, name in enumerate(reversed(route.station_names), 1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")

    out.append("Line segments (start -> end):")
    for line, names in _segments(route):
        out.append(f"  [{line}] " + " -> ".join(names))
    out.append("")

    out.append("Transfers:")
    if not route.transfer_points:
        out.append("  None")
    for tp in route.transfer_points:
        out.append(
            f"  Transfer at {tp['station']}: {tp['from_line']} -> {tp['to_line']} "
            f"(lines here: {', '.join(tp['lines'])})")
    out.append("")

    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {distance_summary(summary['distance_m'])}")
    out.append(f"Transfers: {summary['transfers']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append("")
    out.append(f"Fare: {fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json(route, fare, query=None):
    """Structured report as a JSON-serializable dict."""
    summary = build_summary(route, fare)
    return {
        "query": query or {},
        "path": list(route.station_names),
        "distance_m": route.distance,
        "distance_km": round(route.distance / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": route.transfers,
        "lines": list(route.lines),
        "transfer_stations": [dict(tp) for tp in route.transfer_points],
    }


def build_report(route, fare, query=None, fmt="text"):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return json.dumps(build_json(route, fare, query), ensure_ascii=False, indent=2)
    if fmt == "text":
        return render_text(route, fare, query)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def export_report(content, output_file):
    """Append a rendered report to a file (UTF-8)."""
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n\n")
