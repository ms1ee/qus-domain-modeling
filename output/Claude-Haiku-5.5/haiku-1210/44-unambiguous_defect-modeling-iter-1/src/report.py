"""Path visualization, structured summaries and report export."""

import json
import os

from fare_calculator import Sum_money, calculate_estimated_time

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def _build_segments(network, edges):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    for edge in edges:
        src = network.number_to_name[edge.source]
        dst = network.number_to_name[edge.dest]
        if segments and segments[-1]["line"] == edge.line:
            segment = segments[-1]
            segment["to_station"] = dst
            segment["stations"].append(dst)
            segment["distance_m"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "from_station": src,
                "to_station": dst,
                "stations": [src, dst],
                "distance_m": edge.distance,
            })
    return segments


def _build_transfers(network, edges):
    """Describe every station where the route changes line."""
    transfers = []
    for previous, following in zip(edges, edges[1:]):
        if previous.line != following.line:
            station = network.number_to_name[previous.dest]
            transfers.append({
                "station": station,
                "from_line": previous.line,
                "to_line": following.line,
                "lines": network.lines_of(station),
            })
    return transfers


def summarize_route(network, start, end, mode, station_names, edges,
                    max_transfers=None, preferred_lines=None):
    """Build a structured summary of a computed route.

    Args:
        network: SubwayNetwork used for the query.
        start, end: official station names.
        mode: search mode name.
        station_names: ordered list of station names on the route.
        edges: ordered list of Edge objects on the route.
        max_transfers: transfer limit used by the query (or None).
        preferred_lines: line preference used by the query (or None).

    Returns:
        dict with query info, path, distance, fare, estimated time,
        transfer count, transfer details, involved lines and segments.

    Raises:
        FareError: if the fare cannot be calculated.
    """
    total_m = sum(edge.distance for edge in edges)
    transfers = _build_transfers(network, edges)
    transfer_count = len(transfers)
    fare = Sum_money(total_m)
    estimated = calculate_estimated_time(total_m, transfer_count)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": list(preferred_lines or []),
        },
        "path": list(station_names),
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": round(estimated, 1),
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": lines,
        "segments": _build_segments(network, edges),
    }


def format_text(summary):
    """Render a summary as human-readable console text."""
    query = summary["query"]
    path = summary["path"]
    transfer_names = {item["station"] for item in summary["transfers"]}
    rule = "=" * 60

    out = [
        rule,
        "Beijing Subway Fare Report",
        rule,
        f"From: {query['start']}",
        f"To: {query['end']}",
        f"Mode: {MODE_LABELS.get(query['mode'], query['mode'])}",
    ]
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append("Preferred lines: " + ", ".join(query["line_preference"]))

    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, 1):
        mark = "  <- transfer" if name in transfer_names else ""
        out.append(f"  {index:>3}. {name}{mark}")

    out.append("")
    out.append("Line segments:")
    for segment in summary["segments"]:
        stops = len(segment["stations"]) - 1
        out.append(
            f"  [{segment['line']}] {segment['from_station']} -> "
            f"{segment['to_station']} ({stops} stops, {segment['distance_m']} m)"
        )

    out.append("")
    out.append("Transfers:")
    if summary["transfers"]:
        for item in summary["transfers"]:
            out.append(
                f"  {item['station']}: {item['from_line']} -> {item['to_line']} "
                f"(lines at this station: {', '.join(item['lines'])})"
            )
    else:
        out.append("  None (no transfer required)")

    out.append("")
    out.append(f"Total distance: {summary['distance_m']} m ({summary['distance_km']:.2f} km)")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append("")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary):
    """Render a summary as a JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def format_json_list(summaries):
    """Render several summaries as one JSON array."""
    return json.dumps(summaries, ensure_ascii=False, indent=2)


def save_report(content, path, append=True):
    """Write report content to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a" if append else "w", encoding="utf-8") as handle:
        handle.write(content)
