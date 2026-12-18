"""Path visualization, summary generation and report export."""

import json

from query_service import QueryResult  # noqa: F401  (documented return type)

FORMAT_TEXT = "text"
FORMAT_JSON = "json"


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_summary(result):
    """Extract the key summary figures of a query result.

    Returns:
        dict: total distance in meters, fare, transfer count and estimated
        travel time in minutes.
    """
    return {
        "total_distance_m": int(round(result.distance)),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 1),
    }


def render_text(result):
    """Render a human-readable console report."""
    out = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append("")
    out.append("Station sequence (ending station first):")
    out.append("  " + " -> ".join(reversed(result.path)))
    out.append("")
    out.append("Line segments (start to end):")
    for segment in result.segments:
        out.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station}: "
            f"{segment.stops} stop(s), {format_distance(segment.distance)}"
        )
    out.append("")
    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (no transfer required)")
    else:
        for transfer in result.transfers:
            out.append(f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    out.append("Lines involved: " + (", ".join(result.lines) if result.lines else "none"))
    out.append("")
    out.append(f"Total distance: {format_distance(result.distance)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated travel time: {result.estimated_time:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def build_json_dict(result):
    """Build the structured (JSON-serialisable) representation of a result."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.path,
        "distance": summary["total_distance_m"],
        "distance_km": round(result.distance / 1000.0, 3),
        "fare": result.fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start": s.start_station,
                "end": s.end_station,
                "stops": s.stops,
                "distance": s.distance,
            }
            for s in result.segments
        ],
        "notes": result.notes,
    }


def render_json(result):
    """Render the structured JSON report."""
    return json.dumps(build_json_dict(result), ensure_ascii=False, indent=2)


def render(result, fmt=FORMAT_TEXT):
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == FORMAT_JSON:
        return render_json(result)
    return render_text(result)


def export_to_file(path, content):
    """Append a rendered report to ``path`` (UTF-8), followed by a separator.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n" + "-" * 60 + "\n")
