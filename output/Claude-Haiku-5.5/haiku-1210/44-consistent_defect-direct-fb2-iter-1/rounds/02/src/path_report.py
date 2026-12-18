"""Path visualisation, summary generation and report export."""

import json
import os

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short distances, meters and kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m} m ({distance_m / 1000:.2f} km)"


def build_summary(route):
    """Extract key information of a route.

    Returns:
        dict with keys total_distance_m, fare, transfer_count, estimated_time_min.

    Raises:
        FareError: If the fare cannot be calculated.
    """
    fare = Sum_money(route.distance_m)
    estimated = calculate_estimated_time(route.distance_m, route.transfer_count)
    return {
        "total_distance_m": route.distance_m,
        "fare": fare,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(estimated, 1),
    }


def _line_segments(route):
    """Group consecutive edges on the same line.

    Returns:
        list of tuples (line, first station, last station, number of stops-between).
    """
    segments = []
    if not route.edges:
        return segments
    seg_start = 0
    edge_count = len(route.edges)
    for index in range(1, edge_count + 1):
        if index == edge_count or route.edges[index].line != route.edges[seg_start].line:
            segments.append(
                (
                    route.edges[seg_start].line,
                    route.stations[seg_start],
                    route.stations[index],
                    index - seg_start,
                )
            )
            seg_start = index
    return segments


def _format_mode_value(value):
    """Human readable text for optional query values."""
    if value is None:
        return "unlimited"
    if isinstance(value, list):
        return ", ".join(value) if value else "none"
    return str(value)


def format_text(route, summary):
    """Console-formatted report with path details, line segments and fare."""
    bar = "=" * 60
    out = [bar, "Beijing Subway Route Result", bar]
    out.append(f"Starting station : {route.start}")
    out.append(f"Ending station   : {route.end}")
    out.append(f"Query mode       : {route.mode}")
    out.append(f"Max transfers    : {_format_mode_value(route.max_transfers)}")
    out.append(f"Line preference  : {_format_mode_value(route.preferred_lines)}")
    out.append("")

    ordered = list(reversed(route.stations))
    out.append(f"Station sequence (end to start, {len(ordered)} stations):")
    out.append("  " + " -> ".join(ordered))
    out.append("")

    out.append("Line segments (in travel order):")
    segments = _line_segments(route)
    if not segments:
        out.append("  (no travel required)")
    for number, (line, first, last, stops) in enumerate(segments, start=1):
        out.append(f"  {number}. [{line}] {first} -> {last} ({stops} stop(s))")
    out.append("")

    out.append("Transfer stations:")
    if not route.transfers:
        out.append("  none")
    for transfer in route.transfers:
        out.append(
            f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
        )
    out.append(f"Lines involved: {', '.join(route.lines) if route.lines else 'none'}")
    out.append("")

    out.append(f"Total distance : {format_distance(summary['total_distance_m'])}")
    out.append(f"Transfers      : {summary['transfer_count']}")
    out.append(f"Estimated time : {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append(bar)
    return "\n".join(out)


def format_json(route, summary):
    """Structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.preferred_lines,
        },
        "path": list(reversed(route.stations)),
        "path_order": "end_to_start",
        "distance_m": summary["total_distance_m"],
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "lines": route.lines,
        "transfers": route.transfers,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_result(route, summary, output_format="text"):
    """Render a route in the requested format ('text' or 'json')."""
    if output_format == "json":
        return format_json(route, summary)
    return format_text(route, summary)


def export_report(content, output_file, append=False):
    """Write report content to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(content)
