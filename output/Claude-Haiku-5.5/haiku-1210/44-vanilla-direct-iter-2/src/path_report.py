"""Path visualization, summary generation and report export."""

from __future__ import annotations

import os

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{int(round(meters))} m"
    return f"{int(round(meters))} m ({meters / 1000.0:.2f} km)"


def build_summary(result) -> dict:
    """Extract key figures: distance, fare, transfers and estimated time."""
    distance = result.total_distance
    return {
        "total_distance_m": distance,
        "total_distance_km": round(distance / 1000.0, 2),
        "fare": Sum_money(distance),
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(calculate_estimated_time(distance, result.transfer_count), 1),
        "lines": list(result.lines),
    }


def _max_transfers_text(value) -> str:
    return "unlimited" if value is None else str(value)


def format_text(result) -> str:
    """Render a human-readable console report for a route result."""
    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route Query")
    out.append("=" * 60)
    out.append(f"Starting station : {result.start}")
    out.append(f"Ending station   : {result.end}")
    out.append(f"Query mode       : {result.mode}")
    out.append(f"Max transfers    : {_max_transfers_text(result.max_transfers)}")
    out.append(f"Line preference  : {', '.join(result.preferred_lines) or 'none'}")
    out.append("")

    out.append("Line segments:")
    for idx, seg in enumerate(result.segments, 1):
        stops = len(seg.stations) - 1
        out.append(
            f"  {idx}. {seg.line}: {seg.start} -> {seg.end} "
            f"({stops} stop(s), {format_distance(seg.distance)})"
        )
    out.append("")

    out.append("Transfer stations:")
    if result.transfers:
        for transfer in result.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  None (no transfer required)")
    out.append("")

    out.append(f"Station sequence ({len(result.station_names)} stations):")
    for idx, name in enumerate(result.station_names, 1):
        out.append(f"  {idx}. {name}")
    out.append("")

    out.append(f"Total distance : {format_distance(result.total_distance)}")
    out.append(f"Transfers      : {result.transfer_count}")
    out.append(f"Lines involved : {', '.join(result.lines)}")
    out.append(f"Estimated time : {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def build_report(result) -> dict:
    """Build the structured (JSON-serializable) representation of a route result."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.preferred_lines),
        },
        "path": list(result.station_names),
        "distance": {
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "stations": list(seg.stations),
                "distance_m": seg.distance,
            }
            for seg in result.segments
        ],
    }


def format_json(result) -> str:
    """Render a route result as a JSON document."""
    import json

    return json.dumps(build_report(result), ensure_ascii=False, indent=2)


def export_report(content, path) -> str:
    """Write report content to a file (UTF-8), creating parent directories if needed.

    Returns the absolute path of the written file.
    """
    abs_path = os.path.abspath(path)
    directory = os.path.dirname(abs_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return abs_path
