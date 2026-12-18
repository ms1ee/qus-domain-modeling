"""Path visualization and report export in console-text and JSON formats."""

import json

from models import Route

SHORT_DISTANCE_THRESHOLD_M = 1000.0


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long ones."""
    km = meters / 1000.0
    if meters < SHORT_DISTANCE_THRESHOLD_M:
        return f"{meters:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def build_segments(route):
    """Group the route into consecutive single-line segments.

    Returns:
        List of ``(line_name, [station names])`` tuples. Adjacent segments share
        the transfer station at their boundary.
    """
    names = route.station_sequence
    edge_lines = route.edge_lines
    if not edge_lines:
        return []
    segments = []
    current_line = edge_lines[0]
    current = [names[0]]
    for idx, line in enumerate(edge_lines):
        if line != current_line:
            segments.append((current_line, current))
            current_line = line
            current = [names[idx]]
        current.append(names[idx + 1])
    segments.append((current_line, current))
    return segments


def format_text(result):
    """Render a QueryResult as human-readable console text."""
    route = result.route
    summary = result.summary
    segments = build_segments(route)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {result.start_station}")
    out.append(f"To: {result.end_station}")
    out.append(f"Mode: {result.mode}")
    out.append("-" * 60)
    out.append("Stations (in order):")
    out.append("  " + " -> ".join(route.station_sequence))
    out.append("Line segments:")
    if segments:
        for line, stations in segments:
            out.append(
                f"  {line}: {stations[0]} -> {stations[-1]} ({len(stations) - 1} stops)"
            )
    else:
        out.append("  None")
    out.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(
                f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("  None")
    out.append(f"Involved lines: {', '.join(route.involved_lines) or 'None'}")
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(route.total_distance_meters)}")
    out.append(f"Transfer count: {route.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.0f} minutes")
    out.append(f"Fare: {result.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result):
    """Render a QueryResult as a JSON document string for programmatic use."""
    route = result.route
    summary = result.summary
    payload = {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "timestamp": result.timestamp.isoformat(timespec="seconds"),
        },
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(summary.total_distance_km, 3),
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": route.transfer_count,
        "involved_lines": list(route.involved_lines),
        "transfers": [
            {
                "station": transfer.station_name,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
        "segments": [
            {"line": line, "stations": stations} for line, stations in build_segments(route)
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_result(result, fmt):
    """Render a QueryResult in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    return format_text(result)


def write_report(path, content):
    """Append rendered report content to ``path``.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
