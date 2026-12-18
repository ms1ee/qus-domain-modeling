"""
Path visualization and export.

Builds route summaries from computed paths and renders them as console text
or structured JSON, or writes them to a file.
"""

import json
import os
from typing import Dict, Hashable, List

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, PathReport, Query, Route, Segment, Transfer


def summarize_route(path_nodes: List[Hashable], path_edges: List[Edge],
                    number_to_station: Dict[Hashable, str], mode: str) -> Route:
    """
    Extract key information (segments, transfers, distance, time, fare) from a path.

    Args:
        path_nodes: Station numbers from start to end.
        path_edges: Edges traversed between them.
        number_to_station: Mapping station number -> station name.
        mode: Path mode used for the query.
    """
    stations = [number_to_station[node] for node in path_nodes]

    segments: List[Segment] = []
    for edge in path_edges:
        start_name = number_to_station[edge.source]
        end_name = number_to_station[edge.dest]
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.end_station = end_name
            segment.distance_meters += edge.weight
            segment.stop_count += 1
        else:
            segments.append(Segment(line=edge.line, start_station=start_name,
                                    end_station=end_name, distance_meters=edge.weight,
                                    stop_count=1))

    transfers = [Transfer(station=nxt.start_station, lines=[prev.line, nxt.line])
                 for prev, nxt in zip(segments, segments[1:])]

    involved_lines: List[str] = []
    for segment in segments:
        if segment.line not in involved_lines:
            involved_lines.append(segment.line)

    total_distance = sum(edge.weight for edge in path_edges)
    transfer_count = len(transfers)
    return Route(
        stations=stations,
        segments=segments,
        transfers=transfers,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=calculate_estimated_time(total_distance, transfer_count),
        fare_yuan=Sum_money(total_distance),
        mode=mode,
        involved_lines=involved_lines,
    )


def format_distance(meters: float) -> str:
    """Meters for short distances, kilometers (with meters) for long distances."""
    meters = float(meters)
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_path_summary(route: Route) -> dict:
    """Key summary figures: distance in meters, fare, transfers and time."""
    return {
        "total_distance_meters": round(route.total_distance_meters, 2),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 2),
    }


def render_text(query: Query, route: Route) -> str:
    """Render a human-readable console report."""
    rule = "=" * 60
    out = [
        rule,
        "Beijing Subway Fare Report",
        rule,
        f"Query : {query.start_station_name} -> {query.end_station_name}",
        f"Time  : {query.timestamp:%Y-%m-%d %H:%M:%S}",
        f"Mode  : {route.mode}",
        "",
        "Station sequence (end -> start):",
        "  " + " -> ".join(reversed(route.stations)),
        "",
        "Route segments (in travel order):",
    ]
    if not route.segments:
        out.append("  (no travel required)")
    for index, segment in enumerate(route.segments, 1):
        out.append(
            f"  {index}. [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"| {segment.stop_count} stop(s) | {format_distance(segment.distance_meters)}"
        )

    out.append("")
    out.append("Transfer stations:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  - {transfer.station}: {transfer.lines[0]} -> {transfer.lines[1]}")
    else:
        out.append("  None")

    out.append(f"Lines involved: {', '.join(route.involved_lines) if route.involved_lines else 'none'}")
    out.append("")
    out.append("Summary:")
    out.append(f"  Total distance : {format_distance(route.total_distance_meters)}")
    out.append(f"  Transfers      : {route.transfer_count}")
    out.append(f"  Estimated time : {route.estimated_time_minutes:.1f} min")
    out.append(f"  Fare: {route.fare_yuan} yuan")
    out.append(rule)
    return "\n".join(out)


def render_json(query: Query, route: Route) -> str:
    """Render a structured JSON report for programmatic use."""
    payload = {
        "query": {
            "start": query.start_station_name,
            "end": query.end_station_name,
            "mode": route.mode,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": route.stations,
        "path_order": "start_to_end",
        "distance": {
            "meters": round(route.total_distance_meters, 2),
            "kilometers": round(route.total_distance_meters / 1000.0, 3),
        },
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": round(route.estimated_time_minutes, 2),
        "transfer_count": route.transfer_count,
        "transfer_stations": [
            {"station": t.station, "from_line": t.lines[0], "to_line": t.lines[1]}
            for t in route.transfers
        ],
        "involved_lines": route.involved_lines,
        "segments": [
            {
                "line": s.line,
                "start": s.start_station,
                "end": s.end_station,
                "stops": s.stop_count,
                "distance_meters": round(s.distance_meters, 2),
            }
            for s in route.segments
        ],
        "summary": build_path_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_report(content: str, output_file: str, fmt: str = "text") -> PathReport:
    """
    Write rendered report content to a file (UTF-8), creating parent folders.

    Returns:
        PathReport describing the written file.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return PathReport(format=fmt, content=content, output_file_path=os.path.abspath(output_file))
