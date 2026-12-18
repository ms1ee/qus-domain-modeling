"""
Path visualisation, summary generation and report export.

A *report* is a plain dictionary that can be rendered as console text or as
JSON. It contains the query information, the station sequence, route
segments, transfer details, distance, fare, estimated time and a summary.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short trips, kilometres for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def _build_segments(names, edges):
    """Group consecutive edges operated by the same line into segments."""
    segments = []
    current = None
    for index, edge in enumerate(edges):
        if current is None or edge.line != current["line"]:
            if current is not None:
                segments.append(current)
            current = {
                "line": edge.line,
                "from": names[index],
                "to": names[index + 1],
                "stops": 0,
                "distance_m": 0,
            }
        current["to"] = names[index + 1]
        current["stops"] += 1
        current["distance_m"] += edge.distance
    if current is not None:
        segments.append(current)
    return segments


def build_summary(report):
    """Extract the key figures of a report into a compact summary dict."""
    return {
        "total_distance_km": report["distance"]["kilometers"],
        "total_fare_yuan": report["fare"],
        "transfer_count": report["transfer_count"],
        "estimated_time_min": report["estimated_time_min"],
    }


def build_report(network, start_name, end_name, config, stations, edges, transfer_count):
    """Build the structured report for a computed route.

    Args:
        network: SubwayNetwork used for number -> name lookup.
        start_name: standardised starting station name.
        end_name: standardised ending station name.
        config: PathfindingConfig used for the query.
        stations: ordered list of station numbers on the path.
        edges: ordered list of Edge objects on the path.
        transfer_count: number of transfers on the path.

    Returns:
        dict: the report.

    Raises:
        ValueError / TypeError: if fare or time computation fails.
    """
    names = [network.name(number) for number in stations]
    segments = _build_segments(names, edges)

    transfers = []
    for previous, segment in zip(segments, segments[1:]):
        transfers.append({
            "station": segment["from"],
            "from_line": previous["line"],
            "to_line": segment["line"],
        })

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    distance_m = sum(edge.distance for edge in edges)
    distance_km = round(distance_m / 1000.0, 2)
    fare = Sum_money(distance_m)
    estimated_time = round(calculate_estimated_time(distance_m, transfer_count), 1)

    report = {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "segments": segments,
        "transfers": transfers,
        "lines": lines,
        "distance": {"meters": distance_m, "kilometers": distance_km},
        "fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": estimated_time,
    }
    report["summary"] = build_summary(report)
    return report


def format_text(report):
    """Render a report as human-readable console text."""
    query = report["query"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Starting station : {query['start']}")
    out.append(f"Ending station   : {query['end']}")
    out.append(f"Path mode        : {query['mode']}")
    max_transfers = query["max_transfers"]
    out.append(f"Max transfers    : {'unlimited' if max_transfers is None else max_transfers}")
    preference = ", ".join(query["line_preference"]) or "none"
    out.append(f"Line preference  : {preference}")
    out.append("")

    out.append(f"Station sequence ({len(report['path'])} stations):")
    out.append("  " + " -> ".join(report["path"]))
    out.append("")

    out.append("Route segments:")
    if report["segments"]:
        for index, segment in enumerate(report["segments"], 1):
            out.append(
                f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
                f"({segment['stops']} stops, {format_distance(segment['distance_m'])})"
            )
    else:
        out.append("  (no segments)")
    out.append("")

    out.append("Transfers:")
    if report["transfers"]:
        for transfer in report["transfers"]:
            out.append(f"  - at {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  none")
    out.append("")

    out.append(f"Number of transfers : {report['transfer_count']}")
    out.append(f"Lines involved      : {', '.join(report['lines']) or 'none'}")
    out.append(f"Total distance      : {format_distance(report['distance']['meters'])}")
    out.append(f"Estimated time      : {report['estimated_time_min']} min")
    out.append(f"Fare: {report['fare']} yuan")
    return "\n".join(out)


def format_json(report, indent=2):
    """Render a report as a JSON string."""
    return json.dumps(report, ensure_ascii=False, indent=indent)
