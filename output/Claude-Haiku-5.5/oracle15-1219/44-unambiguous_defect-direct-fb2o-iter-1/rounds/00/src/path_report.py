"""Path visualization, summary generation and report export (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time

SEPARATOR = "-" * 60


def build_summary(network, query, nodes, edges):
    """Build a structured summary of a computed route.

    Args:
        network: SubwayNetwork used to translate station numbers to names.
        query: dict describing the query (start, end, mode, max_transfers, line_preference).
        nodes: station numbers from source to target.
        edges: Edge objects between consecutive stations.

    Returns:
        dict with keys: query, path, distance_m, distance_km, fare,
        estimated_time_min, transfer_count, transfers, lines, segments.
    """
    names = [network.name_of(n) for n in nodes]
    total_m = sum(edge.distance for edge in edges)

    # Group consecutive edges served by the same line into segments.
    segments = []
    for i, edge in enumerate(edges):
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = names[i + 1]
            seg["hops"] += 1
            seg["distance_m"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "start": names[i],
                "end": names[i + 1],
                "hops": 1,
                "distance_m": edge.distance,
            })

    # Transfer stations are where the line of consecutive edges changes.
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            station = names[i]
            transfers.append({
                "station": station,
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
                "station_lines": network.lines_of(station),
            })

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    fare = Sum_money(total_m)
    est_time = calculate_estimated_time(total_m, len(transfers))

    return {
        "query": query,
        "path": names,
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": est_time,
        "transfer_count": len(transfers),
        "transfers": transfers,
        "lines": lines,
        "segments": segments,
    }


def format_text(summary):
    """Render a summary as console-friendly text."""
    q = summary["query"]
    out = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"From: {q['start']}",
        f"To: {q['end']}",
        f"Mode: {q['mode']}",
    ]
    if q.get("max_transfers") is not None:
        out.append(f"Max transfers: {q['max_transfers']}")
    if q.get("line_preference"):
        out.append(f"Line preference: {', '.join(q['line_preference'])}")

    path = summary["path"]
    out.append("")
    out.append(f"Route ({len(path)} stations):")
    out.append("  " + " -> ".join(path))

    out.append("")
    out.append("Line segments:")
    if summary["segments"]:
        for idx, seg in enumerate(summary["segments"], 1):
            out.append(
                f"  {idx}. [{seg['line']}] {seg['start']} -> {seg['end']} "
                f"({seg['hops']} hops, {seg['distance_m']} m)"
            )
    else:
        out.append("  (no travel required)")

    out.append("")
    out.append(f"Transfers: {summary['transfer_count']}")
    if summary["transfers"]:
        for t in summary["transfers"]:
            out.append(
                f"  - {t['station']}: {t['from_line']} -> {t['to_line']} "
                f"(lines at station: {', '.join(t['station_lines'])})"
            )
    else:
        out.append("  (no transfer)")

    out.append(f"Lines involved: {', '.join(summary['lines']) if summary['lines'] else '(none)'}")
    out.append("")
    out.append(f"Total distance: {summary['distance_m']} m ({summary['distance_km']:.2f} km)")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary):
    """Render a summary as a JSON document string."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


SEPARATOR_LINE = SEPARATOR
