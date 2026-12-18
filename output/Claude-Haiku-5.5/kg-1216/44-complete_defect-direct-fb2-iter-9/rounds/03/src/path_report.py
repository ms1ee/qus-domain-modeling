"""Path visualization, summary generation and report export.

Reports are plain dictionaries so they can be rendered as console text or as
JSON for programmatic integration.
"""

import json

from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short distances, kilometers otherwise."""
    meters = round(distance_m)
    if meters < 1000:
        return f"{meters} m"
    return f"{distance_m / 1000:.2f} km ({meters} m)"


def _build_segments(names, edges):
    """Group consecutive edges on the same line into route segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            seg_names = names[start:i + 1]
            seg_distance = sum(edge.distance for edge in edges[start:i])
            segments.append({
                "line": edges[start].line,
                "from": names[start],
                "to": names[i],
                "stations": seg_names,
                "station_count": len(seg_names),
                "distance_m": seg_distance,
            })
            start = i
    return segments


def build_route_report(network, query, nodes, edges):
    """Build the full report for a computed route.

    Args:
        network: ``SubwayNetwork`` used to translate station numbers to names.
        query: Dictionary describing the query (start, end, mode, ...).
        nodes: Station numbers along the path, from start to end.
        edges: ``Edge`` objects along the path.

    Returns:
        dict: Report containing path, distance, fare, time, transfers and lines.

    Raises:
        FareCalculationError: If the fare or time cannot be calculated.
    """
    names = [network.name_of(number) for number in nodes]
    total_distance = sum(edge.distance for edge in edges)
    segments = _build_segments(names, edges)

    transfers = []
    for i in range(1, len(segments)):
        previous, current = segments[i - 1], segments[i]
        transfers.append({
            "station": current["from"],
            "from_line": previous["line"],
            "to_line": current["line"],
        })

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    try:
        fare = Sum_money(total_distance)
        estimated = calculate_estimated_time(total_distance, len(transfers))
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    return {
        "query": query,
        "path": names,
        "distance_m": total_distance,
        "distance_km": round(total_distance / 1000, 2),
        "fare": fare,
        "estimated_time_min": estimated,
        "transfer_count": len(transfers),
        "transfers": transfers,
        "lines": lines,
        "segments": segments,
    }


def generate_path_summary(report):
    """Extract the key figures of a report: distance, fare, transfers and time."""
    return {
        "total_distance_km": report["distance_km"],
        "total_fare_yuan": report["fare"],
        "transfer_count": report["transfer_count"],
        "estimated_time_min": report["estimated_time_min"],
    }


def format_text(report):
    """Render a report as human-readable console text."""
    query = report["query"]
    path = report["path"]
    max_transfers = query.get("max_transfers")
    preferences = query.get("line_preference") or []
    width = 60

    out = []
    out.append("=" * width)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(
        f"Mode: {query['mode']}   "
        f"Max transfers: {max_transfers if max_transfers is not None else 'unlimited'}   "
        f"Line preference: {', '.join(preferences) if preferences else 'none'}"
    )
    out.append("-" * width)
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("-" * width)
    out.append(f"Total distance: {format_distance(report['distance_m'])}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_min']:.2f} min")
    out.append("Route segments:")
    if report["segments"]:
        for segment in report["segments"]:
            out.append(
                f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
                f"({segment['station_count']} stations, "
                f"{format_distance(segment['distance_m'])})"
            )
    else:
        out.append("  (no segments)")
    out.append("Transfer details:")
    if report["transfers"]:
        for transfer in report["transfers"]:
            out.append(
                f"  Transfer at {transfer['station']}: "
                f"{transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("  None (direct ride)")
    out.append(f"Lines involved: {', '.join(report['lines']) if report['lines'] else 'none'}")
    out.append("-" * width)
    out.append(f"Fare: {report['fare']} yuan")
    out.append("=" * width)
    return "\n".join(out)


def format_json(report, indent=2):
    """Render a report as a JSON string.

    Args:
        report: The report dictionary.
        indent: Indentation level; use None for compact single-line JSON.
    """
    data = {
        "query": report["query"],
        "path": report["path"],
        "distance_m": round(report["distance_m"], 2),
        "distance_km": report["distance_km"],
        "fare": report["fare"],
        "estimated_time_min": report["estimated_time_min"],
        "transfer_count": report["transfer_count"],
        "transfers": report["transfers"],
        "lines": report["lines"],
        "segments": report["segments"],
    }
    return json.dumps(data, ensure_ascii=False, indent=indent)


def export_report(rendered, output_path):
    """Append a rendered report to a file.

    Each query result is appended followed by a newline; JSON output is
    therefore written as JSON Lines when several queries are made.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(output_path, "a", encoding="utf-8") as handle:
        handle.write(rendered)
        handle.write("\n")
