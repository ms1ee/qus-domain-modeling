"""Path summary and report generation (console text and JSON).

A report is a plain dictionary containing only JSON-serialisable values, so
the same data can be rendered as readable text or exported as JSON.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short trips, kilometres (with meters) for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_segments(names, edges):
    """Group consecutive edges on the same line into line segments.

    Returns:
        list of dicts: {"line": str, "stations": [station names in order]}.
    """
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({"line": edge.line, "stations": [names[index]]})
        segments[-1]["stations"].append(names[index + 1])
    return segments


def find_transfers(names, edges, station_lines):
    """Identify the transfer stations on a path.

    Returns:
        list of dicts with keys: station, from_line, to_line, station_lines
        (all lines serving the transfer station).
    """
    transfers = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        current_line = edges[index].line
        if previous_line != current_line:
            station = names[index]
            transfers.append({
                "station": station,
                "from_line": previous_line,
                "to_line": current_line,
                "station_lines": list(station_lines.get(station, [])),
            })
    return transfers


def involved_lines(edges):
    """Return the distinct line names used by the path, in order of first use."""
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    return lines


def build_report(start, end, config, names, edges, station_lines):
    """Assemble the full report for a computed route.

    Args:
        start, end: official names of the query endpoints.
        config: PathfindingConfig used for the query.
        names: station names from start to end.
        edges: Edge objects traversed in order.
        station_lines: dict station name -> list of lines.

    Returns:
        dict containing query information, path, distance, fare, estimated
        time, transfer count and involved lines.

    Raises:
        TypeError / ValueError: propagated from the fare or time calculation.
    """
    distance_m = int(sum(edge.weight for edge in edges))
    transfers = find_transfers(names, edges, station_lines)
    transfer_count = len(transfers)
    fare = Sum_money(distance_m)
    estimated_time = calculate_estimated_time(distance_m, transfer_count)
    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(names),
        "station_count": len(names),
        "distance_m": distance_m,
        "distance_km": round(distance_m / 1000, 2),
        "distance_text": format_distance(distance_m),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": involved_lines(edges),
        "segments": build_segments(names, edges),
    }


def render_text(report):
    """Render a report as human-readable console text."""
    query = report["query"]
    prefs = ", ".join(query["line_preference"]) if query["line_preference"] else "none"
    max_t = "unlimited" if query["max_transfers"] is None else str(query["max_transfers"])
    rule = "=" * 60
    thin = "-" * 60

    out = [
        rule,
        f"Route: {query['start']} -> {query['end']}",
        f"Mode: {query['mode']} | Max transfers: {max_t} | Line preference: {prefs}",
        thin,
        f"Station sequence ({report['station_count']} stations):",
    ]
    for index, name in enumerate(report["path"], start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("Line segments:")
    for segment in report["segments"]:
        stations = " -> ".join(segment["stations"])
        out.append(f"  [{segment['line']}] {stations} ({len(segment['stations'])} stations)")

    out.append(f"Involved lines: {', '.join(report['lines'])}")

    if report["transfers"]:
        out.append(f"Transfer details ({report['transfer_count']}):")
        for transfer in report["transfers"]:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
                f" (station lines: {', '.join(transfer['station_lines'])})"
            )
    else:
        out.append("Transfer details: none (no line change)")

    out.append(thin)
    out.append(f"Total distance: {report['distance_text']}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_min']:.1f} min")
    out.append(f"Fare: {report['fare']} yuan")
    out.append(rule)
    return "\n".join(out)


def render_json(report, compact=False):
    """Render a report as a JSON document.

    Args:
        report: report dict from build_report.
        compact: if True, produce a single line (JSON Lines friendly).
    """
    if compact:
        return json.dumps(report, ensure_ascii=False)
    return json.dumps(report, ensure_ascii=False, indent=2)
