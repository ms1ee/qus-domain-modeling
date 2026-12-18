"""Path visualization, summary generation and multi-format report export.

Routes are stored in travel order (start -> end). The console and JSON
reports display the station sequence from end to start, as the PRD requires.
"""

import json
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import transfer_points


@dataclass
class PathSummary:
    """Key information extracted from a route.

    Attributes:
        distance_m: total travel distance in meters.
        fare: total fare in yuan.
        transfer_count: number of transfers.
        estimated_time_min: estimated travel time in minutes.
        lines: unique line names in travel order.
    """

    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float
    lines: list = field(default_factory=list)


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def _lines_in_order(route):
    lines = []
    for edge in route.forward_edges():
        if edge.line not in lines:
            lines.append(edge.line)
    return lines


def build_summary(route):
    """Extract the path summary (distance, fare, transfers, time, lines)."""
    return PathSummary(
        distance_m=route.distance_m,
        fare=Sum_money(route.distance_m),
        transfer_count=route.transfer_count,
        estimated_time_min=calculate_estimated_time(
            route.distance_m, route.transfer_count
        ),
        lines=_lines_in_order(route),
    )


def line_segments(route):
    """Group the travel-order path into consecutive same-line segments.

    Returns:
        list of ``(line_name, [station_numbers])`` in travel order.
    """
    fwd_stations = route.forward_stations()
    fwd_edges = route.forward_edges()
    if not fwd_edges:
        return []
    segments = []
    current_line = fwd_edges[0].line
    current = [fwd_stations[0]]
    for i in range(len(fwd_edges)):
        current.append(fwd_stations[i + 1])
        next_line = fwd_edges[i + 1].line if i + 1 < len(fwd_edges) else None
        if next_line is not None and next_line != current_line:
            segments.append((current_line, current))
            current_line = next_line
            current = [fwd_stations[i + 1]]
    segments.append((current_line, current))
    return segments


def build_text_report(network, route, summary, start_name, end_name):
    """Render the console-formatted text report for a route."""
    names = [network.get_station_name(n) for n in reversed(route.stations)]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {start_name}")
    out.append(f"To:   {end_name}")
    out.append(f"Mode: {route.mode}")
    out.append("-" * 60)
    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(names))
    out.append(f"  Stations passed: {len(names)}")
    out.append("Line segments (travel order):")
    segments = line_segments(route)
    if not segments:
        out.append("  (no travel required)")
    for line, stations in segments:
        seg_names = [network.get_station_name(n) for n in stations]
        out.append(f"  [{line}] " + " -> ".join(seg_names))
    out.append("Transfer details:")
    points = transfer_points(route.stations, route.edges)
    if not points:
        out.append("  No transfers required")
    for number, from_line, to_line in points:
        station = network.get_station_name(number)
        all_lines = ", ".join(network.get_lines_of(station))
        out.append(
            f"  Transfer at {station}: {from_line} -> {to_line} "
            f"(lines serving station: {all_lines})"
        )
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(summary.distance_m)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Lines involved: {', '.join(summary.lines) if summary.lines else 'none'}")
    out.append(f"Estimated time: {summary.estimated_time_min:.1f} min")
    out.append(f"Fare: {summary.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_report(network, route, summary, start_name, end_name,
                      max_transfers=None, preferred_lines=None):
    """Build the structured (JSON-serializable) report for a route."""
    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": route.mode,
            "max_transfers": max_transfers,
            "line_preference": list(preferred_lines or []),
        },
        "path_order": "end_to_start",
        "path": [network.get_station_name(n) for n in reversed(route.stations)],
        "distance_m": summary.distance_m,
        "distance_km": round(summary.distance_m / 1000.0, 3),
        "fare": summary.fare,
        "estimated_time_min": round(summary.estimated_time_min, 2),
        "transfer_count": summary.transfer_count,
        "lines": list(summary.lines),
        "transfers": [
            {
                "station": network.get_station_name(number),
                "from_line": from_line,
                "to_line": to_line,
            }
            for number, from_line, to_line in transfer_points(route.stations, route.edges)
        ],
    }


def to_json_text(report_dict):
    """Serialize a report dictionary to indented JSON text."""
    return json.dumps(report_dict, ensure_ascii=False, indent=2)
