"""Path summary generation and report formatting (console text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters} m)"


def group_segments(names, edges):
    """Group consecutive edges that share a line into line segments.

    Args:
        names: Station names along the path (len = len(edges) + 1).
        edges: Edges traversed along the path.

    Returns:
        list[dict]: Each segment has keys ``line``, ``stations`` (names in
        order), and ``distance`` (meters).
    """
    segments = []
    if not edges:
        return segments
    current = {"line": edges[0].line, "stations": [names[0], names[1]],
               "distance": edges[0].distance}
    for i in range(1, len(edges)):
        edge = edges[i]
        if edge.line == current["line"]:
            current["stations"].append(names[i + 1])
            current["distance"] += edge.distance
        else:
            segments.append(current)
            current = {"line": edge.line, "stations": [names[i], names[i + 1]],
                       "distance": edge.distance}
    segments.append(current)
    return segments


def find_transfers(names, edges):
    """Return transfer records (station and the lines changed between)."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def build_route_summary(start, end, names, edges, mode, max_transfers=None,
                        preferred_lines=None):
    """Build the structured summary of a computed route.

    Args:
        start: Starting station name as entered by the user.
        end: Ending station name as entered by the user.
        names: Station names along the path.
        edges: Edges traversed along the path.
        mode: Path query mode used.
        max_transfers: Transfer limit used, or None.
        preferred_lines: Line preference list used.

    Returns:
        dict: Summary with query information, path, distance, fare, estimated
        time, transfer count and involved lines.

    Raises:
        ValueError: If the route data is inconsistent or the fare cannot be computed.
    """
    if len(names) != len(edges) + 1:
        raise ValueError("route stations and edges are inconsistent")
    total_m = sum(edge.distance for edge in edges)
    transfers = find_transfers(names, edges)
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    fare = Sum_money(total_m)
    estimated = calculate_estimated_time(total_m, len(transfers))
    return {
        "query": {
            "start": start,
            "end": end,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": list(preferred_lines or []),
        },
        "path": list(names),
        "segments": group_segments(names, edges),
        "distance": {
            "meters": total_m,
            "kilometers": round(total_m / 1000.0, 3),
        },
        "fare": fare,
        "estimated_time_minutes": estimated,
        "transfer_count": len(transfers),
        "transfers": transfers,
        "lines": lines,
    }


def format_text(summary):
    """Render a route summary as console-friendly text."""
    query = summary["query"]
    path = summary["path"]
    out = [
        "=== Beijing Subway Fare Query ===",
        f"From: {query['start']}",
        f"To: {query['end']}",
        f"Mode: {query['mode']}",
    ]
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference: {', '.join(query['line_preference'])}")

    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    out.append("  " + " -> ".join(path))

    out.append("")
    out.append("Line segments:")
    for index, segment in enumerate(summary["segments"], start=1):
        stations = segment["stations"]
        stops = len(stations) - 1
        out.append(
            f"  {index}. [{segment['line']}] {stations[0]} -> {stations[-1]} "
            f"({stops} stops, {format_distance(segment['distance'])})")

    out.append("")
    out.append("Transfers:")
    if not summary["transfers"]:
        out.append("  None (direct ride)")
    for transfer in summary["transfers"]:
        out.append(
            f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")

    out.append("")
    out.append(f"Total distance: {format_distance(summary['distance']['meters'])}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']} min")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary):
    """Render a route summary as a JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)
