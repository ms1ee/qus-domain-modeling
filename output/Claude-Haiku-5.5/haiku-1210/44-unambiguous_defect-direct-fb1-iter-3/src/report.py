"""Path summary generation and report formatting (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def _segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    if not edges:
        return segments
    seg_start = 0
    seg_distance = 0
    for i, edge in enumerate(edges):
        seg_distance += edge.distance
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edge.line:
            segments.append({
                "line": edge.line,
                "from": names[seg_start],
                "to": names[i + 1],
                "stations": names[seg_start:i + 2],
                "distance_m": seg_distance,
            })
            seg_start = i + 1
            seg_distance = 0
    return segments


def _transfers(network, names, edges):
    """Describe every transfer (line change) on the path."""
    details = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            station = names[i]
            details.append({
                "station": station,
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
                "lines_at_station": network.lines_of(station),
            })
    return details


def build_path_summary(network, query_info, nodes, edges, transfer_count):
    """Build a structured summary of a computed route.

    Args:
        network: SubwayNetwork used for name lookups.
        query_info: dict with keys such as start, end, mode, max_transfers, line_preference.
        nodes: Station numbers along the path (start to end).
        edges: Edges along the path.
        transfer_count: Number of transfers reported by the path finder.

    Returns:
        dict: Summary including path, distance, fare, time and transfer details.

    Raises:
        ValueError: If the fare or time cannot be computed.
    """
    names = [network.name_of(n) for n in nodes]
    total = sum(edge.distance for edge in edges)
    fare = Sum_money(total)
    estimated = calculate_estimated_time(total, transfer_count)

    lines_involved = []
    for edge in edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)

    return {
        "query": dict(query_info),
        "path": names,
        "distance_m": total,
        "distance_km": round(total / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": round(estimated, 1),
        "transfer_count": transfer_count,
        "lines": lines_involved,
        "segments": _segments(names, edges),
        "transfer_stations": _transfers(network, names, edges),
    }


def format_text(summary):
    """Render a summary as human-readable console text."""
    query = summary["query"]
    path = summary["path"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("=" * 60)
    out.append(f"From: {query.get('start', '')}")
    out.append(f"To:   {query.get('end', '')}")
    out.append(f"Mode: {query.get('mode', '')}")
    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    out.append("  " + " -> ".join(path))
    out.append("")
    out.append("Route segments:")
    for index, seg in enumerate(summary["segments"], 1):
        stops = len(seg["stations"]) - 1
        out.append(
            f"  {index}. [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({stops} stops, {seg['distance_m']} m)"
        )
    out.append("")
    transfers = summary["transfer_stations"]
    if transfers:
        out.append("Transfer stations:")
        for item in transfers:
            out.append(
                f"  - {item['station']}: {item['from_line']} -> {item['to_line']} "
                f"(lines at station: {', '.join(item['lines_at_station'])})"
            )
    else:
        out.append("Transfer stations: none (no transfer required)")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append("")
    out.append(f"Total distance: {summary['distance_m']} m ({summary['distance_km']:.2f} km)")
    out.append(f"Estimated travel time: {summary['estimated_time_min']:.1f} minutes")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(summary):
    """Render a summary as a JSON document for programmatic use."""
    return json.dumps(summary, ensure_ascii=False, indent=2)
