"""Path visualisation, summary generation and multi-format report export."""

import json
import os
from typing import List

from fare_calculator import Sum_money
from models import PathSummary, Query, Route


def format_distance(meters: int) -> str:
    """Format a distance: meters for short distances, kilometres for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(route: Route) -> PathSummary:
    """Extract key figures (distance, fare, transfers, time) from a route."""
    return PathSummary(
        total_distance_meters=route.total_distance,
        total_fare=Sum_money(route.total_distance),
        transfer_count=route.transfer_count,
        estimated_time=route.estimated_time,
    )


def render_text(query: Query, route: Route, summary: PathSummary) -> str:
    """Render a human-readable console report."""
    out: List[str] = []
    out.append("=" * 60)
    out.append(f"Route: {query.start_station} -> {query.end_station}")
    out.append(f"Mode: {query.mode}")
    out.append("-" * 60)

    out.append("Station sequence (from end to start):")
    for index, name in enumerate(reversed(route.station_names), start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments (in travel order):")
    for line, stations in route.segments:
        out.append(f"  [{line}] " + " -> ".join(stations))

    out.append("")
    out.append("Transfer stations:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(
                f"  - {transfer.station_name} (lines: {', '.join(transfer.involved_lines)})"
            )
    else:
        out.append("  None")

    out.append("")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(summary.total_distance_meters)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(query: Query, route: Route, summary: PathSummary) -> str:
    """Render a structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.station_names,
        "distance": {
            "meters": summary.total_distance_meters,
            "kilometers": round(summary.total_distance_meters / 1000.0, 3),
        },
        "fare": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time, 2),
        "transfer_count": summary.transfer_count,
        "lines": route.lines,
        "transfers": [
            {"station": t.station_name, "lines": t.involved_lines} for t in route.transfers
        ],
        "segments": [{"line": line, "stations": stations} for line, stations in route.segments],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(fmt: str, query: Query, route: Route, summary: PathSummary) -> str:
    """Render the report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return render_json(query, route, summary)
    if fmt == "text":
        return render_text(query, route, summary)
    raise ValueError(f"Unsupported output format '{fmt}'")


def export_report(content: str, output_file: str) -> None:
    """Write report content to a UTF-8 file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
