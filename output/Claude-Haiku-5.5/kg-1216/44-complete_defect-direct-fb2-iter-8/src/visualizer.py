"""Path visualization and export: console text, JSON and file output."""
from __future__ import annotations

import json
from typing import Any

try:
    from .route_service import RouteResult
except ImportError:  # imported as a top-level module with src/ on sys.path
    from route_service import RouteResult


def format_distance(meters: int) -> str:
    """Format a distance using meters for short trips and kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result: RouteResult) -> dict[str, Any]:
    """Extract the key figures of a route result."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 2),
    }


def render_text(result: RouteResult) -> str:
    """Render the route as console-friendly text."""
    summary = build_summary(result)
    out: list[str] = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.config.mode}")
    out.append("")
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for idx, name in enumerate(result.stations, 1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        out.append(
            f"  [{seg.line}] {seg.from_station} -> {seg.to_station} "
            f"({seg.stops} stops, {format_distance(seg.distance_m)})"
        )
    out.append("")
    if result.transfers:
        out.append("Transfer stations:")
        for t in result.transfers:
            out.append(f"  - {t.station} ({t.from_line} -> {t.to_line})")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.0f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def render_json(result: RouteResult) -> str:
    """Render the route as a JSON document for programmatic use."""
    summary = build_summary(result)
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.config.mode,
            "max_transfers": result.config.max_transfers,
            "line_preference": result.config.preferred_lines,
        },
        "path": result.stations,
        "distance": {
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare": result.fare,
        "estimated_time_minutes": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "transfer_stations": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "segments": [
            {
                "line": s.line,
                "from": s.from_station,
                "to": s.to_station,
                "stops": s.stops,
                "distance_m": s.distance_m,
            }
            for s in result.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_to_file(content: str, path: str) -> None:
    """Append rendered output to ``path`` (creating the file if necessary).

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n" + "-" * 40 + "\n")
