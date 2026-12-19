"""
Path visualization and report export.

Produces console text reports and structured JSON reports from a
QueryResult, and builds the path summary.
"""

import json


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """
    Extract the key summary figures of a query.

    The distance is kept in meters only, as required for the summary.
    """
    return {
        "total_distance_m": result.distance_m,
        "total_fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def render_text(result):
    """Render a human-readable console report for a query result."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route Report")
    out.append("=" * 60)
    out.append(f"Query          : {result.start} -> {result.end}")
    out.append(f"Mode           : {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers  : {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")
    for note in result.notes:
        out.append(f"Note           : {note}")
    out.append("")

    out.append("Station sequence (displayed from end to start):")
    for index, name in enumerate(reversed(result.path), start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Route segments (start -> end):")
    for segment in result.segments:
        out.append(f"  [{segment['line']}] " + " -> ".join(segment["stations"]))
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (no transfer required)")
    else:
        for index, transfer in enumerate(result.transfers, start=1):
            lines_at = ", ".join(transfer.get("lines", []))
            out.append(
                f"  {index}. {transfer['station']}: "
                f"{transfer['from_line']} -> {transfer['to_line']} "
                f"(lines at station: {lines_at})"
            )
    out.append("")

    out.append(f"Lines involved : {', '.join(result.lines)}")
    out.append(f"Total distance : {format_distance(result.distance_m)}")
    out.append(f"Transfer count : {result.transfer_count}")
    out.append(f"Estimated time : {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_report_dict(result):
    """Build the structured report dictionary for JSON export."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.path,
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000, 3),
        },
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "segments": result.segments,
        "transfers": result.transfers,
        "summary": build_summary(result),
        "notes": result.notes,
    }


def render_json(result):
    """Render the structured JSON report for a query result."""
    return json.dumps(build_report_dict(result), ensure_ascii=False, indent=2)
