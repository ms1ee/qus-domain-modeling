"""Path visualization and report export (console text and JSON)."""

import json
import os
from dataclasses import dataclass

from query_service import Route


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_route(route):
    """Extract the summary of a route."""
    return PathSummary(
        total_distance_km=round(route.total_distance_m / 1000.0, 3),
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_min,
    )


def format_distance(meters):
    """Format a distance in both meters and kilometers."""
    return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"


def render_text(route):
    """Render a route as console-formatted text."""
    summary = summarize_route(route)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Start station : {route.start_station}")
    out.append(f"End station   : {route.end_station}")
    out.append(f"Mode          : {route.query.mode}")
    if route.query.max_transfers is not None:
        out.append(f"Max transfers : {route.query.max_transfers}")
    if route.query.line_preference:
        out.append(f"Line pref.    : {route.query.line_preference}")
    out.append("")

    out.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(route.segments, start=1):
        out.append(
            f"  {index}. [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({len(segment.station_names)} stations, {format_distance(segment.distance_m)})")
    out.append("")

    out.append(f"Transfer stations ({len(route.transfers)}):")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (no transfer needed)")
    out.append(f"Lines involved: {', '.join(route.involved_lines)}")
    out.append("")

    out.append(f"Total distance : {format_distance(summary.total_distance_km * 1000.0)}")
    out.append(f"Transfers      : {summary.transfer_count}")
    out.append(f"Estimated time : {summary.estimated_time_minutes:.0f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def route_to_dict(route):
    """Convert a route to a JSON-serialisable dict."""
    summary = summarize_route(route)
    return {
        "query": {
            "start": route.start_station,
            "end": route.end_station,
            "mode": route.query.mode,
            "max_transfers": route.query.max_transfers,
            "line_preference": route.query.line_preference,
        },
        "path": route.station_names,
        "distance": {
            "meters": round(route.total_distance_m, 2),
            "kilometers": summary.total_distance_km,
        },
        "fare": {"amount": summary.total_fare, "currency": "yuan"},
        "estimated_time_minutes": route.estimated_time_min,
        "transfer_count": summary.transfer_count,
        "transfers": route.transfers,
        "involved_lines": route.involved_lines,
        "segments": [
            {
                "line": seg.line,
                "start": seg.start_station,
                "end": seg.end_station,
                "stations": seg.station_names,
                "distance_m": round(seg.distance_m, 2),
            }
            for seg in route.segments
        ],
    }


def render_json(route):
    """Render a route as a JSON document string."""
    return json.dumps(route_to_dict(route), ensure_ascii=False, indent=2)


def render(route, output_format="text"):
    """Render a route in the requested format ('text' or 'json')."""
    if output_format == "json":
        return render_json(route)
    if output_format == "text":
        return render_text(route)
    raise ValueError(f"Unsupported output format '{output_format}'")


def write_report(content, path):
    """Write rendered content to ``path`` (UTF-8) and return the absolute path."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return os.path.abspath(path)
