"""Path visualization, summary generation and report export (text / JSON)."""

import json

from fare_calculator import calculate_estimated_time


def format_distance(meters: float) -> str:
    """Meters for short distances, kilometers (plus meters) for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(total_distance_m, fare, transfer_count) -> dict:
    """Key figures of a route: distance (meters), fare, transfers and estimated time."""
    return {
        "distance_m": round(total_distance_m, 1),
        "fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": round(calculate_estimated_time(total_distance_m, transfer_count), 1),
    }


def build_query_result(network, start_name, end_name, config, path_nodes, edges, transfer_count, fare) -> dict:
    """Assemble the structured result of a route query.

    Args:
        network: SubwayNetwork providing station names.
        path_nodes, edges: as returned by ShortestPath.path_with_edges (end -> start order).
        transfer_count: transfers reported by ShortestPath.get_transfer_count.
        fare: fare in yuan computed for the total distance.
    """
    # Forward (start -> end) order of the traversed edges.
    forward_edges = list(reversed(edges))
    name = network.station_name

    segments = []
    transfers = []
    for edge in forward_edges:
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = name(edge.dest)
            seg["sections"] += 1
            seg["distance_m"] += edge.weight
        else:
            if segments:
                transfers.append({
                    "station": name(edge.source),
                    "from_line": segments[-1]["line"],
                    "to_line": edge.line,
                })
            segments.append({
                "line": edge.line,
                "start": name(edge.source),
                "end": name(edge.dest),
                "sections": 1,
                "distance_m": edge.weight,
            })

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    total_distance = sum(edge.weight for edge in edges)
    count = len(transfers) if segments else transfer_count

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": config.preferred_lines or None,
        },
        "path": [name(n) for n in path_nodes],
        "segments": segments,
        "transfers": transfers,
        "lines": lines,
        "summary": build_summary(total_distance, fare, count),
    }


def format_text(result: dict) -> str:
    """Console-formatted report of a route query."""
    q = result["query"]
    s = result["summary"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route Query")
    out.append("=" * 60)
    out.append(f"From: {q['start']}")
    out.append(f"To:   {q['end']}")
    max_tr = q["max_transfers"] if q["max_transfers"] is not None else "unlimited"
    pref = ", ".join(q["line_preference"]) if q["line_preference"] else "none"
    out.append(f"Mode: {q['mode']}  |  Max transfers: {max_tr}  |  Line preference: {pref}")
    out.append("")
    out.append("Station sequence (end to start):")
    for i, station in enumerate(result["path"], 1):
        out.append(f"  {i:>3}. {station}")
    out.append("")
    out.append(f"Total distance: {format_distance(s['distance_m'])}")
    out.append(f"Transfers: {s['transfer_count']}")
    out.append(f"Estimated time: {s['estimated_time_min']} min")
    out.append("")
    out.append("Transfer details:")
    if result["transfers"]:
        for t in result["transfers"]:
            out.append(f"  - Transfer at {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  (no transfers)")
    out.append("")
    out.append("Line segments:")
    for seg in result["segments"]:
        out.append(
            f"  - {seg['line']}: {seg['start']} -> {seg['end']} "
            f"({seg['sections']} sections, {format_distance(seg['distance_m'])})"
        )
    out.append("")
    out.append("Lines involved: " + (", ".join(result["lines"]) if result["lines"] else "none"))
    out.append(f"Fare: {s['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result: dict) -> str:
    """JSON representation of a route query for programmatic integration."""
    return json.dumps(result, ensure_ascii=False, indent=2)
