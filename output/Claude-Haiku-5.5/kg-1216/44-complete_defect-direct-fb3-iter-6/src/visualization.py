"""
Path visualization, summary generation and report export.

Builds a report dictionary from a computed route, then renders it either as
console text or as JSON.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time
from models import normalize_line_name


def format_distance(distance_m):
    """
    Format a distance for display.

    Short distances are shown in meters; long distances in kilometers with the
    meter value in brackets.
    """
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_segments(stations, edges):
    """
    Group consecutive edges that share a line into route segments.

    Returns:
        list of dict: each with keys line, from, to, stations, distance_m.
    """
    segments = []
    if not edges:
        return segments
    seg_start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or normalize_line_name(edges[i].line) != normalize_line_name(edges[seg_start].line):
            seg_edges = edges[seg_start:i]
            segments.append({
                "line": seg_edges[0].line,
                "from": stations[seg_start],
                "to": stations[i],
                "stations": stations[seg_start:i + 1],
                "distance_m": sum(e.weight for e in seg_edges),
            })
            seg_start = i
    return segments


def build_transfers(network, segments):
    """
    Identify transfer stations between consecutive segments.

    Returns:
        list of dict: each with keys station, from_line, to_line, lines.
    """
    transfers = []
    for k in range(1, len(segments)):
        station = segments[k]["from"]
        transfers.append({
            "station": station,
            "from_line": segments[k - 1]["line"],
            "to_line": segments[k]["line"],
            "lines": list(network.graph.station_lines.get(station, [])),
        })
    return transfers


def _unique_lines(segments):
    """Return the distinct line names in route order."""
    seen = {}
    for seg in segments:
        seen.setdefault(normalize_line_name(seg["line"]), seg["line"])
    return list(seen.values())


def build_report(start, end, network, stations, edges, transfer_count, config):
    """
    Build the complete report for a computed route.

    Args:
        start: Official starting station name.
        end: Official ending station name.
        network: SubwayNetwork used for station line lookup.
        stations: Ordered list of station names on the route.
        edges: Ordered list of Edge objects on the route.
        transfer_count: Number of transfers on the route.
        config: PathfindingConfig used for the query.

    Returns:
        dict: Report containing query, path, distance, fare, time, transfers, lines.

    Raises:
        ValueError: If the route is inconsistent or fare calculation fails.
    """
    if len(stations) != len(edges) + 1:
        raise ValueError("Inconsistent route: station and edge counts do not match")
    total = sum(e.weight for e in edges)
    fare = Sum_money(float(total))
    estimated = calculate_estimated_time(float(total), transfer_count)
    segments = build_segments(stations, edges)
    transfers = build_transfers(network, segments)
    lines = _unique_lines(segments)
    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(stations),
        "distance": {
            "meters": total,
            "kilometers": round(total / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": estimated,
        "transfer_count": transfer_count,
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
    }


def build_summary(report):
    """
    Extract the key figures of a report.

    Returns:
        dict: distance_km, fare, transfers, estimated_time_minutes.
    """
    return {
        "distance_km": report["distance"]["kilometers"],
        "fare": report["fare"],
        "transfers": report["transfer_count"],
        "estimated_time_minutes": report["estimated_time_minutes"],
    }


def render_text(report):
    """Render a report as console-formatted text."""
    query = report["query"]
    max_t = query["max_transfers"] if query["max_transfers"] is not None else "unlimited"
    pref = ", ".join(query["line_preference"]) if query["line_preference"] else "none"
    rule = "-" * 60
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']} | Max transfers: {max_t} | Line preference: {pref}")
    out.append(rule)
    out.append(f"Station sequence ({len(report['path'])} stations):")
    for index, name in enumerate(report["path"], start=1):
        out.append(f"  {index}. {name}")
    out.append(rule)
    out.append("Route details:")
    if not report["segments"]:
        out.append("  (no travel required)")
    for seg in report["segments"]:
        out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                   f"({len(seg['stations'])} stations, {format_distance(seg['distance_m'])})")
    for tr in report["transfers"]:
        out.append(f"  Transfer at {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
    out.append(rule)
    out.append(f"Total distance: {format_distance(report['distance']['meters'])}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_minutes']} min")
    out.append(f"Lines involved: {', '.join(report['lines']) if report['lines'] else 'none'}")
    out.append(f"Fare: {report['fare']} yuan")
    summary = build_summary(report)
    out.append(f"Path summary: {summary['distance_km']} km, {summary['fare']} yuan, "
               f"{summary['transfers']} transfer(s), {summary['estimated_time_minutes']} min")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(report):
    """Render a report as a JSON document."""
    return json.dumps(report, ensure_ascii=False, indent=2)
