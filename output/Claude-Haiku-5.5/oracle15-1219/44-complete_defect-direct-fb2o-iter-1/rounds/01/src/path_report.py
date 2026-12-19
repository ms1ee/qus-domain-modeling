"""
Path visualization and export.

Builds a summary dictionary from a computed route and renders it either as
console text or as JSON.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance showing both meters and kilometers.

    Short distances (< 1 km) are shown primarily in meters, longer ones
    primarily in kilometers.
    """
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000.0:.2f} km)"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def build_summary(start_name, end_name, nodes, edges, number_to_name, transfer_count, config):
    """Create the structured summary of a route.

    Args:
        start_name: name of the starting station.
        end_name: name of the ending station.
        nodes: station numbers along the route (from ``ShortestPath.path_with_edges``).
        edges: traversed ``Edge`` objects.
        number_to_name: dict mapping station number -> station name.
        transfer_count: number of transfers on the route.
        config: ``PathfindingConfig`` used for the query.

    Returns:
        dict: summary with query info, path, distance, fare, time, transfers and lines.

    Raises:
        ValueError: if the fare cannot be computed.
    """
    path_names = [number_to_name[n] for n in nodes]
    distance = sum(e.weight for e in edges)
    fare = Sum_money(distance)
    est_time = calculate_estimated_time(distance, transfer_count)

    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({
                "line": edge.line,
                "from": path_names[i],
                "to": path_names[i],
                "hops": 0,
                "distance_m": 0,
            })
        seg = segments[-1]
        seg["to"] = path_names[i + 1]
        seg["hops"] += 1
        seg["distance_m"] += edge.weight

    transfers = []
    for k in range(len(segments) - 1):
        transfers.append({
            "station": segments[k]["to"],
            "from_line": segments[k]["line"],
            "to_line": segments[k + 1]["line"],
        })

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "preferred_lines": list(config.preferred_lines),
        },
        "path": path_names,
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": est_time,
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
    }


def format_text(summary):
    """Render the summary as human-readable console text."""
    q = summary["query"]
    max_tr = q["max_transfers"] if q["max_transfers"] is not None else "unlimited"
    pref = ", ".join(q["preferred_lines"]) if q["preferred_lines"] else "none"

    out = []
    out.append("=" * 60)
    out.append(f"From: {q['start']}    To: {q['end']}")
    out.append(f"Mode: {q['mode']}    Max transfers: {max_tr}    Line preference: {pref}")
    out.append("-" * 60)
    out.append(f"Route ({len(summary['path'])} stations):")
    for i, name in enumerate(summary["path"], 1):
        out.append(f"  {i:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for seg in summary["segments"]:
        out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                   f"({seg['hops']} hops, {format_distance(seg['distance_m'])})")

    out.append("")
    out.append("Transfer stations:")
    if not summary["transfers"]:
        out.append("  None (no transfer required)")
    else:
        for t in summary["transfers"]:
            out.append(f"  {t['station']}: {t['from_line']} -> {t['to_line']}")

    out.append("")
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(summary):
    """Render the summary as a JSON string."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def write_output(text, output_file):
    """Append a rendered report to ``output_file``.

    Raises:
        OSError: if the file cannot be written.
    """
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(text)
        fh.write("\n\n")
