"""Path visualisation, summary generation and report export.

Produces the console text report, the JSON structured report, and appends
reports to an output file.
"""

import json
import os
from datetime import datetime

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Route, RouteSegment

METERS_PER_KM = 1000.0


def format_distance(distance_meters):
    """Format a distance using meters for short and kilometres for long trips."""
    if distance_meters < METERS_PER_KM:
        return f"{distance_meters:.0f} m"
    return f"{distance_meters / METERS_PER_KM:.2f} km ({distance_meters:.0f} m)"


def build_route(network, station_numbers, edges, transfer_count):
    """Build a ``Route`` from a computed path.

    Args:
        network: ``SubwayNetwork`` used to translate numbers to names.
        station_numbers: Station numbers from source to target.
        edges: ``Edge`` objects traversed between consecutive stations.
        transfer_count: Number of transfers on the path.

    Returns:
        Route: The route with segments, transfers, distance, time and fare.
    """
    names = [network.get_station_name(number) for number in station_numbers]

    segments = []
    for edge in edges:
        start = network.get_station_name(edge.source)
        end = network.get_station_name(edge.dest)
        if segments and segments[-1].line == edge.line:
            segments[-1].end_station = end
            segments[-1].distance_meters += edge.weight
        else:
            segments.append(RouteSegment(start, end, edge.weight, edge.line))

    transfer_stations = [segments[i].end_station for i in range(len(segments) - 1)]

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    total = sum(edge.weight for edge in edges)
    fare = Sum_money(total)
    minutes = calculate_estimated_time(total, transfer_count)

    return Route(
        station_sequence=names,
        segments=segments,
        total_distance_meters=total,
        transfer_count=transfer_count,
        transfer_stations=transfer_stations,
        lines=lines,
        estimated_time_minutes=minutes,
        fare_yuan=fare,
    )


def build_summary(route):
    """Extract the key figures of a route into a ``PathSummary``."""
    return PathSummary(
        total_distance_km=route.total_distance_meters / METERS_PER_KM,
        total_fare_yuan=route.fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_text(route, start, end, mode):
    """Render a route as console-formatted text."""
    summary = build_summary(route)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Starting station : {start}")
    out.append(f"Ending station   : {end}")
    out.append(f"Query mode       : {mode}")
    out.append("")
    out.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for index, name in enumerate(route.station_sequence, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for segment in route.segments:
        out.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({format_distance(segment.distance_meters)})"
        )
    out.append("")
    out.append(f"Transfers: {summary.transfer_count}")
    for index, station in enumerate(route.transfer_stations):
        before = route.segments[index].line
        after = route.segments[index + 1].line
        out.append(f"  Transfer at {station}: {before} -> {after}")
    lines_text = ", ".join(route.lines) if route.lines else "none"
    out.append(f"Lines involved: {lines_text}")
    out.append("")
    out.append(f"Total distance : {format_distance(route.total_distance_meters)}")
    out.append(f"Estimated time : {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(route, start, end, mode, max_transfers, preferred_lines):
    """Render a route as a JSON document for programmatic use."""
    summary = build_summary(route)
    payload = {
        "query": {
            "start_station": start,
            "end_station": end,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": list(preferred_lines) if preferred_lines else [],
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        },
        "path": list(route.station_sequence),
        "total_distance_meters": round(route.total_distance_meters, 1),
        "total_distance_km": round(summary.total_distance_km, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfer_stations": list(route.transfer_stations),
        "lines": list(route.lines),
        "segments": [
            {
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "distance_meters": round(seg.distance_meters, 1),
                "line": seg.line,
            }
            for seg in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_report(content, output_file):
    """Append a rendered report to ``output_file``.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    if not os.path.isdir(directory):
        raise OSError(f"directory does not exist: {directory}")
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")
