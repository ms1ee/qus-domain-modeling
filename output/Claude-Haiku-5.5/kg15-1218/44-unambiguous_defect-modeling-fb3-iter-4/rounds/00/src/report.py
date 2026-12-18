"""Rendering of route results as console text or JSON, and file export."""

import json
from dataclasses import asdict

from query import RouteResult, summarize

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
VALID_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def render_text(result: RouteResult) -> str:
    """Render a human-readable console report."""
    summary = summarize(result)
    out = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.line_preference:
        out.append("Line preference: " + ", ".join(result.line_preference))
    out.append(f"Station sequence ({len(result.stations)} stations):")
    out.append("  " + " -> ".join(result.stations))

    out.append("Line segments:")
    for index, segment in enumerate(result.segments, start=1):
        out.append(
            f"  {index}. [{segment.line}] {segment.start} -> {segment.end} "
            f"({segment.stop_count} stops, {segment.distance_m:.0f} m)"
        )

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (direct ride)")
    else:
        for transfer in result.transfers:
            out.append(
                f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line} "
                f"(lines at station: {', '.join(transfer.station_lines)})"
            )

    out.append("Lines involved: " + ", ".join(result.lines))
    out.append(
        f"Total distance: {result.total_distance_m:.0f} m "
        f"({summary.total_distance_km:.2f} km)"
    )
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare_yuan} yuan")
    return "\n".join(out)


def render_json(result: RouteResult) -> str:
    """Render the route result as an indented JSON document."""
    summary = summarize(result)
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
        },
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "stop_count": seg.stop_count,
                "distance_meters": round(seg.distance_m, 2),
            }
            for seg in result.segments
        ],
        "transfers": [
            {
                "station": t.station,
                "from_line": t.from_line,
                "to_line": t.to_line,
                "station_lines": list(t.station_lines),
            }
            for t in result.transfers
        ],
        "distance": {
            "meters": round(result.total_distance_m, 2),
            "kilometers": round(result.total_distance_m / 1000.0, 3),
        },
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "summary": asdict(summary),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(result: RouteResult, fmt: str) -> str:
    """Render ``result`` in the requested format ("text" or "json")."""
    if fmt == FORMAT_TEXT:
        return render_text(result)
    if fmt == FORMAT_JSON:
        return render_json(result)
    raise ValueError(f"unsupported format '{fmt}', choose 'text' or 'json'")


def write_report(content: str, output_file: str, append: bool = False) -> None:
    """Write report content to a file.

    Args:
        content: Text to write.
        output_file: Destination path.
        append: If True, append to the file instead of overwriting it.

    Raises:
        OSError: If the file cannot be written.
    """
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(content)
