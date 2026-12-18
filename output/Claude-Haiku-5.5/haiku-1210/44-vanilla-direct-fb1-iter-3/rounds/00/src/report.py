"""Path visualization, summary generation and report formatting (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_segments(edges, names):
    """Group consecutive edges on the same line into segments.

    Args:
        edges: list of Edge objects along the path.
        names: list of station names along the path (len(edges) + 1 items).
    """
    segments = []
    if not edges:
        return segments
    start = 0
    for index in range(1, len(edges) + 1):
        if index == len(edges) or edges[index].line != edges[start].line:
            segments.append({
                "line": edges[start].line,
                "from": names[start],
                "to": names[index],
                "stations": names[start:index + 1],
                "distance_m": int(round(sum(e.weight for e in edges[start:index]))),
            })
            start = index
    return segments


def build_transfer_details(edges, names):
    """Return the transfer stations with the line before and after each transfer."""
    transfers = []
    for k in range(1, len(edges)):
        if edges[k - 1].line != edges[k].line:
            transfers.append({
                "station": names[k],
                "from_line": edges[k - 1].line,
                "to_line": edges[k].line,
            })
    return transfers


def build_summary(network, route):
    """Build the summary dictionary of a route returned by pathfinding.find_route.

    Returns a dict with: path, distance_m, distance_km, fare, estimated_time_minutes,
    transfer_count, transfer_stations, lines, segments.
    """
    nodes = route["nodes"]
    edges = route["edges"]
    distance = float(route["distance"])
    transfers = int(route["transfers"])

    names = [network.number_to_station[n] for n in nodes]
    fare = Sum_money(distance)
    estimated = calculate_estimated_time(distance, transfers)
    segments = build_segments(edges, names)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return {
        "path": names,
        "distance_m": int(round(distance)),
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "estimated_time_minutes": round(estimated, 1),
        "transfer_count": transfers,
        "transfer_stations": build_transfer_details(edges, names),
        "lines": lines,
        "segments": segments,
    }


def render_text(query, summary):
    """Render a console-friendly text report."""
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Line preference: {', '.join(query['line_preference'])}")
    out.append("-" * 60)

    path = summary["path"]
    out.append(f"Stations ({len(path)}): " + " -> ".join(path))
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']} minutes")

    out.append("")
    out.append("Line segments:")
    if summary["segments"]:
        for segment in summary["segments"]:
            out.append(
                f"  [{segment['line']}] {' -> '.join(segment['stations'])} "
                f"({format_distance(segment['distance_m'])})"
            )
    else:
        out.append("  (no travel required)")

    out.append("")
    out.append("Transfer stations:")
    if summary["transfer_stations"]:
        for item in summary["transfer_stations"]:
            out.append(f"  {item['station']}: {item['from_line']} -> {item['to_line']}")
    else:
        out.append("  None")

    out.append("")
    out.append("Lines involved: " + (", ".join(summary["lines"]) if summary["lines"] else "None"))
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(query, summary):
    """Render a structured JSON report for programmatic use."""
    payload = {
        "query": {
            "start": query["start"],
            "end": query["end"],
            "mode": query["mode"],
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference", []),
        },
        "path": summary["path"],
        "distance_m": summary["distance_m"],
        "distance_km": summary["distance_km"],
        "fare": summary["fare"],
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": summary["transfer_count"],
        "transfer_stations": summary["transfer_stations"],
        "lines": summary["lines"],
        "segments": summary["segments"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
