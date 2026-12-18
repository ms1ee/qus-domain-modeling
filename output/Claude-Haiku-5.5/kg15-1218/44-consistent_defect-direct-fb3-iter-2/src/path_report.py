"""Path visualization, summary generation and report export (text / JSON)."""

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short distances, meters and kilometers for long ones."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters} m ({meters / 1000:.2f} km)"


def build_transfer_details(names, edges):
    """List transfer stations with the lines before and after each transfer.

    names and edges must be ordered from start to end.
    """
    details = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            details.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return details


def build_segments(names, edges):
    """Group consecutive edges on the same line into route segments (start to end)."""
    segments = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start_idx].line:
            seg_names = names[start_idx:i + 1]
            segments.append({
                "line": edges[start_idx].line,
                "from": seg_names[0],
                "to": seg_names[-1],
                "stations": list(seg_names),
                "station_count": len(seg_names),
            })
            start_idx = i
    return segments


def _unique_lines(edges):
    """Return the lines involved in the path, in order of first appearance."""
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    return lines


def build_summary(distance, fare, transfers, estimated_time):
    """Build the path summary (distance kept in meters only)."""
    return {
        "total_distance_m": distance,
        "total_fare": fare,
        "transfer_count": transfers,
        "estimated_time_min": estimated_time,
    }


def build_path_report(network, result, config, start_name, end_name, notes=None):
    """Assemble the complete report dictionary for a route.

    The station sequence is given from end to start, as required by the PRD.
    """
    if not result.reachable:
        raise ValueError("Cannot build a report for an unreachable route")

    # result.stations / result.edges are ordered start -> end.
    forward_stations = list(result.stations)
    forward_edges = list(result.edges)
    names = [network.name_of(s) for s in forward_stations]

    distance = int(result.distance)
    transfers = int(result.transfers)
    fare = Sum_money(distance)
    estimated = round(calculate_estimated_time(distance, transfers), 1)

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "notes": list(notes or []),
        "path_order": "end_to_start",
        "path": list(reversed(names)),
        "distance_m": distance,
        "distance_text": format_distance(distance),
        "fare": fare,
        "fare_text": f"Fare: {fare} yuan",
        "estimated_time_min": estimated,
        "transfer_count": transfers,
        "lines": _unique_lines(forward_edges),
        "transfer_stations": build_transfer_details(names, forward_edges),
        "segments": build_segments(names, forward_edges),
        "summary": build_summary(distance, fare, transfers, estimated),
    }


def render_text(report):
    """Render a report as console-formatted text."""
    query = report["query"]
    bar = "=" * 60
    max_t = query["max_transfers"] if query["max_transfers"] is not None else "unlimited"
    pref = ", ".join(query["line_preference"]) if query["line_preference"] else "none"

    lines = [
        bar,
        "Beijing Subway Fare Query",
        bar,
        f"From: {query['start']}",
        f"To:   {query['end']}",
        f"Mode: {query['mode']}   Max transfers: {max_t}   Line preference: {pref}",
    ]
    for note in report["notes"]:
        lines.append(f"Note: {note}")

    lines.append("")
    lines.append("Station sequence (end -> start):")
    lines.append("  " + " -> ".join(report["path"]))

    lines.append("")
    lines.append("Route segments:")
    for seg in report["segments"]:
        lines.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} ({seg['station_count']} stations)"
        )

    lines.append("")
    lines.append(f"Transfers: {report['transfer_count']}")
    if report["transfer_stations"]:
        lines.append("Transfer stations:")
        for item in report["transfer_stations"]:
            lines.append(f"  - {item['station']}: {item['from_line']} -> {item['to_line']}")
    lines.append(f"Lines involved: {', '.join(report['lines']) if report['lines'] else 'none'}")

    lines.append("")
    lines.append(f"Total distance: {report['distance_text']}")
    lines.append(f"Estimated time: {report['estimated_time_min']:.1f} min")
    lines.append(report["fare_text"])
    lines.append(bar)
    return "\n".join(lines)
