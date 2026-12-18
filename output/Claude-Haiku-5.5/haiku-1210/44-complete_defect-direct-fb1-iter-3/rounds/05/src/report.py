"""Path visualization and export: summaries, console text and JSON reports."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers."""
    meters = float(meters)
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_segments(names, edges):
    """Group consecutive edges on the same line into line segments."""
    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end = index
        distance = 0
        while end < len(edges) and edges[end].line == line:
            distance += edges[end].weight
            end += 1
        segments.append({
            "line": line,
            "from": names[index],
            "to": names[end],
            "stops": end - index,
            "distance_meters": distance,
        })
        index = end
    return segments


def build_transfers(names, edges):
    """List the stations where the route changes line."""
    transfers = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append({
                "station": names[index],
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
            })
    return transfers


def build_summary(total_meters, fare, transfer_count, estimated_minutes):
    """Extract the key figures of a route."""
    return {
        "total_distance_km": round(total_meters / 1000.0, 2),
        "total_fare_yuan": fare,
        "transfers": transfer_count,
        "estimated_time_minutes": round(estimated_minutes, 1),
    }


def build_report(network, start_name, end_name, config, path_numbers, edges, transfer_count):
    """Assemble the structured report of one query (JSON-serialisable dict)."""
    names = [network.name_of(number) for number in path_numbers]
    total = sum(edge.weight for edge in edges)
    fare = Sum_money(total)
    estimated = calculate_estimated_time(total, transfer_count)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance": {
            "meters": total,
            "kilometers": round(total / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": round(estimated, 1),
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": build_segments(names, edges),
        "transfers": build_transfers(names, edges),
        "summary": build_summary(total, fare, transfer_count, estimated),
    }


def format_text(report):
    """Render a report as console-formatted text."""
    query = report["query"]
    path = report["path"]
    total = report["distance"]["meters"]
    transfer_names = {t["station"] for t in report["transfers"]}

    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 56)
    out.append(f"From: {query['start']}    To: {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Preferred lines: {', '.join(query['line_preference'])}")
    out.append("-" * 56)

    out.append(f"Route ({len(path)} stations):")
    for index, name in enumerate(path, 1):
        marker = "  [transfer]" if name in transfer_names else ""
        out.append(f"  {index:>3}. {name}{marker}")

    out.append("")
    out.append("Line segments:")
    if not report["segments"]:
        out.append("  (none)")
    for seg in report["segments"]:
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['stops']} stops, {format_distance(seg['distance_meters'])})"
        )

    out.append("")
    out.append("Transfers:")
    if not report["transfers"]:
        out.append("  None")
    for tr in report["transfers"]:
        out.append(f"  at {tr['station']}: {tr['from_line']} -> {tr['to_line']}")

    out.append("")
    out.append(f"Lines involved: {', '.join(str(line) for line in report['lines']) or 'none'}")
    out.append("-" * 56)
    out.append(f"Total distance: {format_distance(total)}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_minutes']} minutes")
    out.append(f"Fare: {report['fare']} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def to_json(report):
    """Render a report as a JSON string."""
    return json.dumps(report, ensure_ascii=False, indent=2)
