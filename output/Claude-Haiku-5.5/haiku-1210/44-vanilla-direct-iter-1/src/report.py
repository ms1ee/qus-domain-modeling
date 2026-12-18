"""Path visualization and export: console text, JSON and summary generation."""

import json


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def generate_summary(result):
    """Extract key figures from a QueryResult.

    Returns:
        dict with total_distance_km, total_fare, transfer_count and
        estimated_time_min.
    """
    return {
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "total_fare": result.fare,
        "transfer_count": result.transfers,
        "estimated_time_min": round(result.estimated_time_min, 1),
    }


def build_json_payload(result):
    """Build the structured (JSON-serialisable) representation of a result."""
    summary = generate_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.stations,
        "distance_m": result.distance_m,
        "distance_km": summary["total_distance_km"],
        "fare": result.fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfers,
        "lines": result.lines,
        "segments": result.segments,
        "transfers": result.transfer_points,
        "summary": summary,
    }


def format_json_report(result):
    """Render a QueryResult as an indented JSON string."""
    return json.dumps(build_json_payload(result), ensure_ascii=False, indent=2)


def format_text_report(result):
    """Render a QueryResult as a console-friendly text report."""
    summary = generate_summary(result)
    rule = "=" * 60
    out = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"Starting station : {result.start}",
        f"Ending station   : {result.end}",
        f"Query mode       : {result.mode}",
    ]
    if result.max_transfers is not None:
        out.append(f"Max transfers    : {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference  : {', '.join(result.line_preference)}")

    out.append("")
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    if result.segments:
        for segment in result.segments:
            stops = len(segment["stations"]) - 1
            out.append(f"  [{segment['line']}] {segment['from']} -> {segment['to']} ({stops} stops)")
    else:
        out.append("  (none)")

    out.append("")
    out.append("Transfers:")
    if result.transfer_points:
        for point in result.transfer_points:
            out.append(
                f"  - {point['station']}: {point['from_line']} -> {point['to_line']}"
            )
    else:
        out.append("  (no transfer required)")

    out.append("")
    lines_text = ", ".join(result.lines) if result.lines else "(none)"
    out.append(f"Lines involved   : {lines_text}")
    out.append(f"Total distance   : {format_distance(result.distance_m)}")
    out.append(f"Transfer count   : {summary['transfer_count']}")
    out.append(f"Estimated time   : {summary['estimated_time_min']:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    out.append(rule)
    return "\n".join(out)
