"""Path visualization and export.

Produces console text reports, JSON reports and summary data from a
``RouteResult``.
"""

import json


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long trips.

    Examples:
        850 -> "850 m (0.85 km)"; 5800 -> "5.80 km (5800 m)".
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def format_fare(fare):
    """Format the fare as 'Fare: X yuan'."""
    return f"Fare: {fare} yuan"


def build_summary(result):
    """Extract key summary values from a route result.

    Returns:
        dict: Total distance (km and m), total fare, transfer count and
        estimated travel time in minutes.
    """
    return {
        "total_distance_km": round(result.distance_km, 2),
        "total_distance_m": round(result.distance_m, 1),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_time, 1),
    }


def format_text(result):
    """Build the console-formatted report for a route result.

    Args:
        result: A ``RouteResult`` instance.

    Returns:
        str: Multi-line report text.
    """
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {result.start}")
    out.append(f"To: {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append("Line preference: " + ", ".join(result.preferred_lines))
    out.append("")

    out.append(f"Route ({len(result.path)} stations):")
    for index, name in enumerate(result.path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for segment in result.segments:
        stops = len(segment.stations) - 1
        out.append(
            f"  [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]} "
            f"({stops} stop(s), {format_distance(segment.distance_m)})"
        )
    out.append("")

    out.append("Transfers:")
    if result.transfers:
        for transfer in result.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  None (direct trip)")
    out.append("")

    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfer count: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time:.1f} minutes")
    out.append(format_fare(result.fare))
    return "\n".join(out)


def format_json(result):
    """Build the structured JSON report for a route result.

    Returns:
        str: Pretty-printed JSON text.
    """
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "preferred_lines": list(result.preferred_lines),
        },
        "path": list(result.path),
        "distance": {
            "meters": round(result.distance_m, 1),
            "kilometers": round(result.distance_km, 2),
        },
        "fare": result.fare,
        "estimated_time_minutes": round(result.estimated_time, 1),
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "stations": list(s.stations),
                "distance_m": round(s.distance_m, 1),
            }
            for s in result.segments
        ],
        "summary": build_summary(result),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_output(content, output_file):
    """Write report content to a file (UTF-8, overwriting existing content).

    Raises:
        OSError: If the file cannot be written.
    """
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
