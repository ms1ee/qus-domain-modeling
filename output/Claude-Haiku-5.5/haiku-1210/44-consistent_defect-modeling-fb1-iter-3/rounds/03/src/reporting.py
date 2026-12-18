"""Path visualization, summary generation and report export."""

import json

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(route):
    """Extract key figures (distance, fare, transfers, time) from a route.

    Raises:
        ValueError: if the fare cannot be calculated.
    """
    fare = Sum_money(route.total_distance_meters)
    minutes = calculate_estimated_time(route.total_distance_meters, route.transfer_count)
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare_yuan=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(minutes, 2),
    )


def format_text(query, route, summary):
    """Render a console-friendly text report."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("=" * 60)
    out.append(f"From: {query.origin_station}")
    out.append(f"To: {query.destination_station}")
    out.append(f"Mode: {query.mode}")
    if query.max_transfers is not None:
        out.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        out.append(f"Line preference: {query.line_preference}")
    out.append("")

    out.append(f"Stations passed ({len(route.station_sequence)}):")
    out.append("  " + " -> ".join(route.station_sequence))
    out.append("")

    out.append("Line segments:")
    for segment in route.line_segments:
        out.append(
            f"  [{segment.line}] {' -> '.join(segment.stations)} "
            f"({len(segment.stations)} stations)"
        )
    out.append("")

    out.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            star = " (transfer station)"
            out.append(
                f"  {transfer.station_name}{star}: {transfer.from_line} -> {transfer.to_line} "
                f"(~{transfer.transfer_time_minutes:.0f} min)"
            )
    else:
        out.append("  None (single line trip)")
    out.append(f"Lines involved: {', '.join(route.lines_used)}")
    out.append("")

    out.append(f"Total distance: {format_distance(summary.total_distance_meters)}")
    out.append(f"Number of transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(query, route, summary):
    """Render a structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "origin_station": query.origin_station,
            "destination_station": query.destination_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": {
            "stations": route.station_sequence,
            "segments": [
                {"line": seg.line, "stations": seg.stations} for seg in route.line_segments
            ],
            "transfers": [
                {
                    "station": t.station_name,
                    "from_line": t.from_line,
                    "to_line": t.to_line,
                    "transfer_time_minutes": t.transfer_time_minutes,
                }
                for t in route.transfers
            ],
        },
        "distance": {
            "meters": round(summary.total_distance_meters, 2),
            "kilometers": round(summary.total_distance_meters / 1000.0, 3),
        },
        "fare": {"amount_yuan": summary.total_fare_yuan},
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": route.lines_used,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
