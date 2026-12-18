"""Path visualization, summary generation and report export.

Provides console text reports and JSON structured reports for a RouteResult.
"""

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def format_distance(distance_m):
    """Format a distance: meters for short trips, meters plus kilometers for long trips."""
    meters = int(round(distance_m))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters} m ({meters / 1000:.2f} km)"


def build_segments(route):
    """Group consecutive legs of the same line into segments.

    Returns:
        List of dicts with keys line, from, to, stations, distance_m.
    """
    segments = []
    if not route.leg_lines:
        return segments
    current = {
        "line": route.leg_lines[0],
        "from": route.stations[0],
        "to": route.stations[1],
        "stations": [route.stations[0], route.stations[1]],
        "distance_m": route.leg_distances[0],
    }
    for index in range(1, len(route.leg_lines)):
        if route.leg_lines[index] == current["line"]:
            current["to"] = route.stations[index + 1]
            current["stations"].append(route.stations[index + 1])
            current["distance_m"] += route.leg_distances[index]
        else:
            segments.append(current)
            current = {
                "line": route.leg_lines[index],
                "from": route.stations[index],
                "to": route.stations[index + 1],
                "stations": [route.stations[index], route.stations[index + 1]],
                "distance_m": route.leg_distances[index],
            }
    segments.append(current)
    return segments


def generate_summary(route):
    """Extract the key figures of a route.

    Returns:
        Dict with total_distance_m, total_fare, transfer_count, estimated_time_min.
    """
    return {
        "total_distance_m": int(route.distance_m),
        "total_fare": int(route.fare),
        "transfer_count": int(route.transfer_count),
        "estimated_time_min": round(route.estimated_time_min, 2),
    }


def format_text_report(route):
    """Render a route as a console-formatted text report."""
    out = []
    out.append("=" * 60)
    out.append(f"Query: {route.start_station} -> {route.end_station}")
    out.append(f"Mode: {MODE_LABELS.get(route.mode, route.mode)}")
    if route.max_transfers is not None:
        out.append(f"Max transfers: {route.max_transfers}")
    if route.preferred_lines:
        out.append(f"Line preference: {', '.join(route.preferred_lines)}")
    out.append("-" * 60)

    # Station sequence is listed in backtracking order (end to start).
    ordered = list(reversed(route.stations))
    out.append("Station sequence (end to start):")
    out.append("  " + " -> ".join(ordered))
    out.append(f"Stations passed: {len(route.stations)}")
    out.append("")

    out.append("Route segments:")
    segments = build_segments(route)
    for index, segment in enumerate(segments, start=1):
        out.append(
            f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({len(segment['stations'])} stations, {format_distance(segment['distance_m'])})"
        )
    if route.transfers:
        out.append("")
        out.append("Transfer stations:")
        for transfer in route.transfers:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("")
        out.append("Transfer stations: none")

    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(route.distance_m)}")
    out.append(f"Transfers: {route.transfer_count}")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Estimated time: {route.estimated_time_min:.1f} min")
    out.append(f"Fare: {route.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_report(route):
    """Build a JSON-serializable dictionary describing a route."""
    return {
        "query": {
            "start": route.start_station,
            "end": route.end_station,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": list(route.preferred_lines),
        },
        "path": list(route.stations),
        "segments": build_segments(route),
        "transfers": [dict(t) for t in route.transfers],
        "distance_m": int(route.distance_m),
        "fare": int(route.fare),
        "estimated_time_min": round(route.estimated_time_min, 2),
        "transfer_count": int(route.transfer_count),
        "lines": list(route.lines),
        "summary": generate_summary(route),
    }
