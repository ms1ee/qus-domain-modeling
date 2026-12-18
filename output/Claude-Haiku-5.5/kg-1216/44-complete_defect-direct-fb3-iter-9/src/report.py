"""Path visualization and export: console text and structured JSON reports."""

from __future__ import annotations

import json

from path_service import QueryResult

SEPARATOR = "=" * 56


def format_distance(meters: float) -> str:
    """Format a distance using meters for short trips and kilometers for long ones.

    Trips under 1000 m are shown in meters first (with kilometers in brackets);
    longer trips are shown in kilometers first (with meters in brackets).
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def format_text(result: QueryResult) -> str:
    """Render the query result as a console-friendly text report."""
    out: list[str] = []
    out.append(SEPARATOR)
    out.append("Beijing Subway Route")
    out.append(SEPARATOR)
    out.append(f"From: {result.start}")
    out.append(f"To:   {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")

    out.append("")
    out.append(f"Route ({len(result.stations)} stations):")
    for idx, name in enumerate(result.stations, start=1):
        out.append(f"  {idx:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        stops = len(seg["stations"]) - 1
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({stops} stops, {format_distance(seg['distance_m'])})"
        )

    out.append("")
    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (direct trip)")
    else:
        for tr in result.transfers:
            out.append(f"  - {tr['station']}: {tr['from_line']} -> {tr['to_line']}")

    out.append("")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated travel time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append(SEPARATOR)
    return "\n".join(out)


def to_dict(result: QueryResult) -> dict:
    """Convert a query result to a JSON-serializable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.stations,
        "distance_m": round(result.distance_m, 2),
        "distance_km": round(result.distance_km, 2),
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "transfers": result.transfers,
        "segments": [
            {
                "line": seg["line"],
                "from": seg["from"],
                "to": seg["to"],
                "stations": seg["stations"],
                "distance_m": round(seg["distance_m"], 2),
            }
            for seg in result.segments
        ],
        "summary": result.summary(),
    }


def format_json(result: QueryResult) -> str:
    """Render the query result as indented JSON text."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=2)


def format_result(result: QueryResult, fmt: str) -> str:
    """Render the result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"unsupported output format '{fmt}'")


def export_to_file(content: str, path: str) -> None:
    """Write rendered report content to a UTF-8 file."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
