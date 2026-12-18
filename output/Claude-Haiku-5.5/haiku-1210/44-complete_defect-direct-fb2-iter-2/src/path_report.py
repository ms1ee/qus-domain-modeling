"""Route visualization, summary and export (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short routes, kilometers (plus meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_segments(network, nodes, edges):
    """Group consecutive edges on the same line into travel segments."""
    segments = []
    current = None
    for index, edge in enumerate(edges):
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": network.get_name(nodes[index]),
                "to": None,
                "stations": [network.get_name(nodes[index])],
                "distance_m": 0,
            }
            segments.append(current)
        current["stations"].append(network.get_name(nodes[index + 1]))
        current["to"] = network.get_name(nodes[index + 1])
        current["distance_m"] += edge.distance
    for segment in segments:
        segment["stop_count"] = len(segment["stations"]) - 1
    return segments


def build_transfers(network, nodes, edges):
    """Identify transfer stations and the lines joined there."""
    transfers = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append({
                "station": network.get_name(nodes[index]),
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
            })
    return transfers


def summarize_route(report):
    """Extract key figures (distance in km, fare, transfers, time) from a report."""
    return {
        "distance_km": report["distance"]["kilometers"],
        "fare_yuan": report["fare"],
        "transfers": report["transfer_count"],
        "estimated_time_minutes": report["estimated_time_minutes"],
    }


def build_route_report(network, start, end, mode, nodes, edges, transfer_count):
    """Assemble the complete, JSON-serializable report for one route.

    Raises:
        ValueError: If fare or time calculation fails on the given data.
    """
    names = [network.get_name(number) for number in nodes]
    total = sum(edge.distance for edge in edges)
    fare = Sum_money(total)
    estimated = calculate_estimated_time(total, transfer_count)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    report = {
        "query": {"start": start, "end": end, "mode": mode},
        "path": names,
        "distance": {
            "meters": total,
            "kilometers": round(total / 1000.0, 2),
            "display": format_distance(total),
        },
        "fare": fare,
        "estimated_time_minutes": estimated,
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": build_segments(network, nodes, edges),
        "transfer_stations": build_transfers(network, nodes, edges),
    }
    report["summary"] = summarize_route(report)
    return report


def format_text(report):
    """Render a report as console-friendly text."""
    query = report["query"]
    out = []
    out.append("=" * 56)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode:  {query['mode']}")
    out.append("-" * 56)

    out.append("Line segments:")
    for index, segment in enumerate(report["segments"], 1):
        out.append(
            f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['stop_count']} stops, {format_distance(segment['distance_m'])})"
        )

    out.append("Transfer stations:")
    if report["transfer_stations"]:
        for transfer in report["transfer_stations"]:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("  None (direct route)")

    out.append("Complete station sequence:")
    for index, name in enumerate(report["path"], 1):
        out.append(f"  {index:>3}. {name}")

    out.append("-" * 56)
    summary = report["summary"]
    out.append(f"Total distance: {report['distance']['display']}")
    out.append(f"Number of transfers: {summary['transfers']}")
    out.append(f"Estimated travel time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append(f"Lines involved: {', '.join(report['lines'])}")
    out.append(f"Fare: {summary['fare_yuan']} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def format_json(report):
    """Render a report as a JSON document for programmatic use."""
    return json.dumps(report, ensure_ascii=False, indent=2)
