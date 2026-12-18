"""Path summary generation and report formatting (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m) -> str:
    """Format a distance using meters for short and kilometers for long distances."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_segments(station_names, edges) -> list:
    """Group consecutive edges operated by the same line into segments.

    Each segment is a dict with keys ``line``, ``from``, ``to``,
    ``station_count`` (stations including both ends) and ``distance_m``.
    """
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            segment_edges = edges[start:i]
            segments.append({
                "line": edges[start].line,
                "from": station_names[start],
                "to": station_names[i],
                "station_count": i - start + 1,
                "distance_m": sum(edge.distance for edge in segment_edges),
            })
            start = i
    return segments


def build_transfers(station_names, edges) -> list:
    """List the interchange stations where the line changes along the route."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append({
                "station": station_names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def build_path_summary(network, start_name, end_name, nodes, edges, mode) -> dict:
    """Create the structured summary of a route.

    Args:
        network: The SubwayNetwork used for the query.
        start_name: Official starting station name.
        end_name: Official ending station name.
        nodes: Station numbers from start to end (from ShortestPath).
        edges: Edges used between consecutive stations.
        mode: Query mode name.

    Returns:
        A dict with query info, path, distance, fare, estimated time,
        transfer count, transfer details, involved lines and segments.

    Raises:
        ValueError: If the route is empty or the fare cannot be computed.
    """
    if len(nodes) < 2 or not edges:
        raise ValueError("the route must contain at least one segment")

    station_names = [network.get_name(number) for number in nodes]
    total_distance = sum(edge.distance for edge in edges)
    transfers = build_transfers(station_names, edges)
    transfer_count = len(transfers)
    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return {
        "query": {"start": start_name, "end": end_name, "mode": mode},
        "path": station_names,
        "distance": {
            "meters": total_distance,
            "kilometers": round(total_distance / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": estimated_time,
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": lines,
        "segments": build_segments(station_names, edges),
    }


def format_summary_line(summary) -> str:
    """One-line key information: distance, fare, transfers and estimated time."""
    distance = summary["distance"]["meters"]
    return (f"Distance: {distance / 1000:.2f} km | Fare: {summary['fare']} yuan | "
            f"Transfers: {summary['transfer_count']} | "
            f"Estimated time: {summary['estimated_time_minutes']:.1f} min")


def format_text(summary) -> str:
    """Render the summary as console-formatted text."""
    query = summary["query"]
    path = summary["path"]
    out = [
        f"Route: {query['start']} -> {query['end']}",
        f"Query mode: {query['mode']}",
        "",
        f"Stations passed ({len(path)}):",
    ]
    out.extend(f"  {index:>3}. {name}" for index, name in enumerate(path, 1))
    out.append("")
    out.append(f"Total distance: {format_distance(summary['distance']['meters'])}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} min")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append("")
    out.append("Line segments:")
    for segment in summary["segments"]:
        out.append(f"  {segment['line']}: {segment['from']} -> {segment['to']} "
                   f"({segment['station_count']} stations, "
                   f"{format_distance(segment['distance_m'])})")
    out.append("Transfer details:")
    if summary["transfers"]:
        for transfer in summary["transfers"]:
            out.append(f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  No transfer required")
    out.append("")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary, indent=2) -> str:
    """Render the summary as a JSON document for programmatic use."""
    return json.dumps(summary, ensure_ascii=False, indent=indent)
