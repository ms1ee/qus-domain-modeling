"""Path summary generation and report rendering (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def detect_transfers(names, edges, station_lines=None) -> list:
    """Return transfer records where consecutive edges belong to different lines."""
    station_lines = station_lines or {}
    transfers = []
    for index in range(1, len(edges)):
        prev_line = edges[index - 1].line
        cur_line = edges[index].line
        if prev_line != cur_line:
            station = names[index]
            transfers.append({
                "station": station,
                "from_line": prev_line,
                "to_line": cur_line,
                "lines_at_station": list(station_lines.get(station, [])),
            })
    return transfers


def build_segments(names, edges) -> list:
    """Group consecutive edges of the same line into line segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for index in range(len(edges)):
        is_last = index == len(edges) - 1
        if is_last or edges[index + 1].line != edges[index].line:
            seg_edges = edges[start:index + 1]
            segments.append({
                "line": edges[index].line,
                "from": names[start],
                "to": names[index + 1],
                "stations": names[start:index + 2],
                "stop_count": len(seg_edges),
                "distance_m": sum(e.distance for e in seg_edges),
            })
            start = index + 1
    return segments


def build_summary(names, edges, station_lines=None) -> dict:
    """Compute the summary fields of a path.

    Args:
        names: Ordered station names of the path.
        edges: Edges of the path (len(names) - 1 items).
        station_lines: Optional mapping station name -> lines (for transfer details).

    Returns:
        A dict with path, distance, fare, transfers, estimated time and lines.

    Raises:
        ValueError, TypeError: If fare or time calculation fails.
    """
    total_m = sum(e.distance for e in edges)
    transfers = detect_transfers(names, edges, station_lines)
    lines_involved = []
    for edge in edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)
    fare = Sum_money(total_m)
    est_minutes = calculate_estimated_time(total_m, len(transfers))
    return {
        "path": list(names),
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": round(est_minutes, 1),
        "transfer_count": len(transfers),
        "lines": lines_involved,
        "transfers": transfers,
        "segments": build_segments(names, edges),
    }


def _format_distance(meters) -> str:
    """Meters for short distances (< 1 km), kilometers (with meters) otherwise."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(result) -> str:
    """Render a query result as console-formatted text."""
    query = result["query"]
    path = result["path"]
    preferred = ", ".join(query["line_preference"]) if query["line_preference"] else "none"
    max_t = query["max_transfers"] if query["max_transfers"] is not None else "unlimited"

    lines = []
    lines.append("=" * 60)
    lines.append(f"Route: {query['start']} -> {query['end']}")
    lines.append(f"Mode: {query['mode']} | Max transfers: {max_t} | Line preference: {preferred}")
    lines.append("-" * 60)
    lines.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("-" * 60)
    lines.append("Line segments:")
    for seg in result["segments"]:
        lines.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                     f"({seg['stop_count']} stops, {_format_distance(seg['distance_m'])})")
    lines.append("Transfers:")
    if result["transfers"]:
        for tr in result["transfers"]:
            lines.append(f"  - {tr['station']}: {tr['from_line']} -> {tr['to_line']} "
                         f"(lines at station: {', '.join(tr['lines_at_station']) or 'n/a'})")
    else:
        lines.append("  none")
    lines.append("-" * 60)
    lines.append(f"Lines involved: {', '.join(result['lines'])}")
    lines.append(f"Total distance: {_format_distance(result['distance_m'])}")
    lines.append(f"Transfer count: {result['transfer_count']}")
    lines.append(f"Estimated time: {result['estimated_time_min']} minutes")
    lines.append(f"Fare: {result['fare']} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_json(result, indent=2) -> str:
    """Render a query result as JSON. Use indent=None for single-line JSON."""
    return json.dumps(result, ensure_ascii=False, indent=indent)


def render(result, fmt="text", for_file=False) -> str:
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result, indent=None if for_file else 2)
    return format_text(result)
