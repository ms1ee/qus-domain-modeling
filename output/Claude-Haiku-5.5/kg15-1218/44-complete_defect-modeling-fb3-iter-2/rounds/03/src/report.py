"""Path report generation: console text, JSON structure and file export."""

import json

from models import Query, Route


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers (plus meters) for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def summarize_route(route):
    """Extract the key summary values of a route."""
    return {
        "total_distance_km": round(route.total_distance_m / 1000.0, 3),
        "total_distance_m": round(route.total_distance_m, 1),
        "fare_yuan": route.fare,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(route.estimated_time_min, 1),
    }


def format_text(route, query):
    """Render a human-readable console report."""
    summary = summarize_route(route)
    transfer_stations = {point.station for point in route.transfers}
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    preference_text = query.line_preference or "none"

    out = []
    out.append("=" * 50)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 50)
    out.append(f"From: {query.start_station}")
    out.append(f"To:   {query.end_station}")
    out.append(f"Mode: {query.mode}")
    out.append(f"Max transfers: {max_text}")
    out.append(f"Line preference: {preference_text}")
    out.append("")
    out.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, start=1):
        marker = "  [transfer]" if name in transfer_stations else ""
        out.append(f"  {index:>3}. {name}{marker}")
    out.append("")
    out.append("Line segments:")
    for segment in route.segments:
        out.append(
            f"  - {segment.line}: {segment.start_station} -> {segment.end_station} "
            f"({segment.station_count} stations, {format_distance(segment.distance_m)})"
        )
    out.append("")
    if route.transfers:
        out.append("Transfers:")
        for point in route.transfers:
            out.append(f"  - at {point.station}: {point.from_line} -> {point.to_line}")
    else:
        out.append("Transfers: none")
    out.append("")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(route.total_distance_m)}")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {route.fare} yuan")
    out.append("=" * 50)
    return "\n".join(out)


def build_report_dict(route, query):
    """Build the structured (JSON-serializable) representation of a route."""
    summary = summarize_route(route)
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
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare": route.fare,
        "fare_unit": "yuan",
        "estimated_time_minutes": summary["estimated_time_min"],
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": [
            {"station": point.station, "from_line": point.from_line, "to_line": point.to_line}
            for point in route.transfers
        ],
        "segments": [
            {
                "line": segment.line,
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "distance_meters": round(segment.distance_m, 1),
                "station_count": segment.station_count,
            }
            for segment in route.segments
        ],
    }


def format_json(route, query):
    """Render the route as a JSON string."""
    return json.dumps(build_report_dict(route, query), ensure_ascii=False, indent=2)


def render_report(route, query, output_format="text"):
    """Render a route report in the requested format ('text' or 'json')."""
    if output_format == "json":
        return format_json(route, query)
    if output_format == "text":
        return format_text(route, query)
    raise ValueError(f"unsupported output format '{output_format}'")


def write_report(content, path):
    """Write report content to a UTF-8 file, overwriting the previous result.

    Raises:
        OSError: if the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
