"""Path visualization, summary generation and report export.

Builds a summary dictionary for a route and renders it either as
console-friendly text or as JSON for programmatic integration.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_segments(names, edges):
    """Group consecutive edges on the same line into travel segments."""
    segments = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start_idx].line:
            seg_edges = edges[start_idx:i]
            segments.append({
                "line": edges[start_idx].line,
                "start": names[start_idx],
                "end": names[i],
                "stops": i - start_idx + 1,
                "distance_m": sum(e.weight for e in seg_edges),
            })
            start_idx = i
    return segments


def build_transfers(names, edges):
    """Identify transfer stations and the lines joined at each."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def build_route_summary(network, start, end, station_numbers, edges, transfer_count, mode=None):
    """Create the full summary dictionary for a computed route.

    Args:
        network: ``SubwayNetwork`` used to translate numbers to names.
        start: Official starting station name.
        end: Official ending station name.
        station_numbers: Station numbers along the path.
        edges: ``Edge`` objects along the path.
        transfer_count: Number of transfers on the path.
        mode: Query mode used (for reporting).

    Returns:
        dict: Summary containing query info, path, distance, fare, time,
        transfer count, involved lines, segments and transfers.

    Raises:
        ValueError: If fare or time calculation fails.
    """
    names = [network.name_of(n) for n in station_numbers]
    distance_m = float(sum(e.weight for e in edges))
    try:
        fare = Sum_money(distance_m)
        est_time = calculate_estimated_time(distance_m, transfer_count)
    except ValueError as exc:
        raise ValueError(f"Fare calculation failed: {exc}") from exc

    lines = []
    for e in edges:
        if e.line not in lines:
            lines.append(e.line)

    distance_km = round(distance_m / 1000.0, 3)
    segments = build_segments(names, edges)
    transfers = build_transfers(names, edges)

    return {
        "query": {"start": start, "end": end, "mode": mode},
        "path": names,
        "distance_m": distance_m,
        "distance_km": distance_km,
        "fare": fare,
        "estimated_time_minutes": est_time,
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
        "summary": {
            "total_distance_km": distance_km,
            "total_fare": fare,
            "transfers_required": transfer_count,
            "estimated_time_minutes": est_time,
        },
    }


def format_text(summary):
    """Render a summary as console-formatted text."""
    q = summary["query"]
    out = []
    out.append(f"Route: {q['start']} -> {q['end']}")
    if q.get("mode"):
        out.append(f"Mode: {q['mode']}")
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(summary['lines']) or '-'}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} min")

    out.append("Segments:")
    for i, seg in enumerate(summary["segments"], 1):
        out.append(
            f"  {i}. [{seg['line']}] {seg['start']} -> {seg['end']} "
            f"({seg['stops']} stations, {format_distance(seg['distance_m'])})"
        )

    if summary["transfers"]:
        out.append("Transfer stations:")
        for t in summary["transfers"]:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("Transfer stations: none")

    out.append("Station sequence:")
    out.append("  " + " -> ".join(summary["path"]))
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary):
    """Render a summary as a JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def format_report(summary, fmt="text"):
    """Render a summary in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(summary)
    if fmt == "text":
        return format_text(summary)
    raise ValueError(f"Unsupported format '{fmt}'")
