"""Path visualization and export.

Builds a structured report from a computed route (station sequence, segments,
transfers, distance, fare, estimated time) and renders it as console text or
JSON, or writes it to a file.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def generate_path_summary(total_distance_m, transfer_count):
    """Generate the key figures of a route.

    Returns:
        dict with total_distance_m (meters only), total_fare (yuan),
        transfer_count and estimated_time_min.
    """
    fare = Sum_money(total_distance_m)
    estimated = calculate_estimated_time(total_distance_m, transfer_count)
    return {
        "total_distance_m": total_distance_m,
        "total_fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": round(estimated, 1),
    }


def build_path_report(network, start_name, end_name, config, vertices, edges, transfer_count):
    """Assemble the full report dictionary for a computed route.

    Args:
        network: SubwayNetwork providing names and line affiliations.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: PathfindingConfig used for the query.
        vertices: Station numbers from start to end.
        edges: Edge objects in travel order.
        transfer_count: Number of transfers on the route.

    Returns:
        dict: JSON-serializable report.
    """
    names = [network.name_of(v) for v in vertices]
    total_m = sum(edge.weight for edge in edges)
    summary = generate_path_summary(total_m, transfer_count)

    # Line segments: consecutive edges on the same line.
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({
                "line": edge.line,
                "from": names[i],
                "to": names[i + 1],
                "stations": [names[i], names[i + 1]],
                "station_count": 1,
                "distance_m": 0,
            })
        else:
            segments[-1]["to"] = names[i + 1]
            segments[-1]["stations"].append(names[i + 1])
            segments[-1]["station_count"] += 1
        segments[-1]["distance_m"] += edge.weight

    # Transfer stations: where the line changes.
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
                "lines": network.lines_of(names[i]),
            })

    # Involved lines in order of first appearance.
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
        "station_count": len(names),
        "distance": {
            "meters": total_m,
            "kilometers": round(total_m / 1000.0, 2),
        },
        "fare": summary["total_fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
        "summary": summary,
    }


def format_text(report):
    """Render a report as console-formatted text."""
    query = report["query"]
    max_t = query["max_transfers"] if query["max_transfers"] is not None else "unlimited"
    preference = ", ".join(query["line_preference"]) or "none"
    lines = [
        "=" * 56,
        "Beijing Subway Route Report",
        "=" * 56,
        f"Start: {query['start']}",
        f"End: {query['end']}",
        f"Mode: {query['mode']}",
        f"Max transfers: {max_t}",
        f"Line preference: {preference}",
        "",
        "Station sequence (end -> start):",
        "  " + " -> ".join(reversed(report["path"])),
        f"  Total stations: {report['station_count']}",
        "",
        f"Total distance: {format_distance(report['summary']['total_distance_m'])}",
        f"Transfers: {report['transfer_count']}",
        f"Lines involved: {', '.join(report['lines']) or 'none'}",
        f"Estimated time: {report['estimated_time_min']:.1f} min",
        "",
        "Line segments:",
    ]

    for index, segment in enumerate(report["segments"], start=1):
        lines.append(
            f"  {index}. {segment['line']}: {segment['from']} -> {segment['to']} "
            f"({segment['station_count']} stations, {format_distance(segment['distance_m'])})"
        )

    lines.append("")
    lines.append("Transfer stations:")
    if not report["transfers"]:
        lines.append("  None (no transfer required)")
    for transfer in report["transfers"]:
        lines.append(
            f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
            f"(station lines: {', '.join(transfer['lines'])})"
        )

    lines.append("")
    lines.append(f"Fare: {report['fare']} yuan")
    return "\n".join(lines)


def format_json(report):
    """Render a report as a JSON string."""
    return json.dumps(report, ensure_ascii=False, indent=2)


def write_report_file(path, reports, output_format="text"):
    """Write one or more reports to a file.

    Args:
        path: Destination file path (overwritten).
        reports: List of report dictionaries.
        output_format: "text" or "json". JSON output is a single JSON array.

    Raises:
        OSError: If the file cannot be written.
    """
    if output_format == "json":
        content = json.dumps(reports, ensure_ascii=False, indent=2)
    else:
        content = "\n\n".join(format_text(report) for report in reports)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")
