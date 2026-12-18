"""Path visualization, summary generation and report export."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


class FareCalculationError(Exception):
    """Raised when the fare cannot be calculated for a route."""


def _as_meters(value):
    """Return an integer when the value is integral, else the float value."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def format_distance(distance_m):
    """Format a distance using meters for short and kilometers for long trips.

    Short trips (< 1 km) show meters first with kilometers in brackets;
    long trips show kilometers first with meters in brackets.
    """
    if distance_m < 1000:
        return f"{distance_m} m ({distance_m / 1000:.3f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def _make_segment(stations, edges, start_idx, end_idx):
    """Build a segment dict covering stations[start_idx..end_idx]."""
    seg_edges = edges[start_idx:end_idx]
    return {
        "line": seg_edges[0].line,
        "from": stations[start_idx],
        "to": stations[end_idx],
        "stop_count": end_idx - start_idx,
        "stations": stations[start_idx:end_idx + 1],
        "distance_m": _as_meters(sum(e.weight for e in seg_edges)),
    }


def build_path_summary(start, end, config, stations, edges, transfer_count):
    """Build the structured summary of a route.

    Args:
        start: Starting station name.
        end: Ending station name.
        config: PathfindingConfig used for the query.
        stations: Ordered station names from start to end.
        edges: Edges traversed (len(stations) - 1 items).
        transfer_count: Number of transfers on the route.

    Returns:
        dict: Summary with query info, path, segments, transfers, distance,
        fare, estimated time, transfer count and involved lines.

    Raises:
        FareCalculationError: If the fare cannot be computed.
    """
    distance_m = _as_meters(sum(e.weight for e in edges))
    try:
        fare = Sum_money(distance_m)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(str(exc)) from exc
    estimated_time = calculate_estimated_time(distance_m, transfer_count)

    segments = []
    if edges:
        seg_start = 0
        for i in range(1, len(edges)):
            if edges[i].line != edges[i - 1].line:
                segments.append(_make_segment(stations, edges, seg_start, i))
                seg_start = i
        segments.append(_make_segment(stations, edges, seg_start, len(edges)))

    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append({
                "station": stations[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(stations),
        "segments": segments,
        "transfers": transfers,
        "transfer_count": transfer_count,
        "lines": lines,
        "distance_m": distance_m,
        "distance_km": round(distance_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": estimated_time,
    }


def render_text(summary):
    """Render a summary as console-friendly text."""
    query = summary["query"]
    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Route")
    out.append("=" * 56)
    out.append(f"From: {query['start']}")
    out.append(f"To:   {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference: {', '.join(query['line_preference'])}")

    out.append("")
    out.append(f"Station sequence ({len(summary['path'])} stations):")
    for index, name in enumerate(summary["path"], start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    if summary["segments"]:
        for seg in summary["segments"]:
            out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                       f"({seg['stop_count']} stops, {format_distance(seg['distance_m'])})")
    else:
        out.append("  (start and end are the same station)")

    out.append("")
    out.append("Transfers:")
    if summary["transfers"]:
        for item in summary["transfers"]:
            out.append(f"  - {item['station']}: {item['from_line']} -> {item['to_line']}")
        out.append(f"  Lines involved: {', '.join(summary['lines'])}")
    else:
        out.append("  None (no transfer required)")
    out.append(f"  Transfer count: {summary['transfer_count']}")

    out.append("")
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def render_json(summary, indent=2):
    """Render a summary as JSON text (indent=None gives a single line)."""
    return json.dumps(summary, ensure_ascii=False, indent=indent)
