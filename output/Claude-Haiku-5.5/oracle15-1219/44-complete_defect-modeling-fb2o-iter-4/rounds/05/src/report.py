"""Path visualisation, summary generation and report export.

Reports can be rendered as console-friendly text or as JSON for programmatic
integration. The text report lists the station sequence, line segments,
transfer stations, total distance (meters and kilometers), fare and time.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Optional

from fare_calculator import Sum_money
from models import Query, Route


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time: float


def build_summary(route: Route) -> PathSummary:
    """Extract the summary (distance in km, fare, transfers, time) from a route."""
    return PathSummary(
        total_distance_km=round(route.total_distance / 1000.0, 3),
        total_fare=Sum_money(route.total_distance),
        transfer_count=route.transfer_count,
        estimated_time=round(route.estimated_time, 2),
    )


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short trips, kilometers for long trips.

    Both units are shown so that the value is unambiguous.
    """
    kilometers = distance_m / 1000.0
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({kilometers:.2f} km)"
    return f"{kilometers:.2f} km ({distance_m:.0f} m)"


def format_text_report(route: Route, query: Query) -> str:
    """Render a human readable report for the console or a text file."""
    summary = build_summary(route)
    lines = [
        "=" * 56,
        "Beijing Subway Fare Query Result",
        "=" * 56,
        f"Start station : {query.start_station}",
        f"End station   : {query.end_station}",
        f"Mode          : {query.mode}",
    ]
    if query.max_transfers is not None:
        lines.append(f"Max transfers : {query.max_transfers}")
    if query.line_preference:
        lines.append(f"Line preference: {query.line_preference}")

    lines.append("")
    lines.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    segments = route.segments()
    if not segments:
        lines.append("  (no travel required)")
    for segment in segments:
        lines.append(
            f"  [{segment['line']}] {segment['start']} -> {segment['end']} "
            f"({segment['stops']} stop(s))"
        )

    lines.append("")
    lines.append("Transfers:")
    transfers = route.transfers()
    if not transfers:
        lines.append("  None (no transfer required)")
    for transfer in transfers:
        lines.append(
            f"  Transfer station: {transfer['station']} "
            f"({transfer['from_line']} -> {transfer['to_line']})"
        )

    lines.append("")
    lines.append(f"Lines involved : {', '.join(route.lines_involved) or '-'}")
    lines.append(f"Total distance : {format_distance(route.total_distance)}")
    lines.append(f"Transfer count : {summary.transfer_count}")
    lines.append(f"Estimated time : {summary.estimated_time:.1f} min")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append("=" * 56)
    return "\n".join(lines)


def format_json_report(route: Route, query: Query) -> str:
    """Render the route as a JSON document for programmatic integration."""
    summary = build_summary(route)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_names),
        "distance": {
            "meters": round(route.total_distance, 2),
            "kilometers": summary.total_distance_km,
        },
        "fare": {"amount": summary.total_fare, "currency": "yuan"},
        "estimated_time_minutes": summary.estimated_time,
        "transfer_count": summary.transfer_count,
        "lines": route.lines_involved,
        "segments": route.segments(),
        "transfers": route.transfers(),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(route: Route, query: Query, fmt: str = "text") -> str:
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "text":
        return format_text_report(route, query)
    if fmt == "json":
        return format_json_report(route, query)
    raise ValueError(f"unsupported output format '{fmt}'")


def export_report(content: str, output_file: str) -> str:
    """Write report content to ``output_file`` (UTF-8) and return the absolute path."""
    path = os.path.abspath(output_file)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return path
