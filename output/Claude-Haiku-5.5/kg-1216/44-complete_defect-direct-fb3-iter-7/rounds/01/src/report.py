"""Path visualization and export: console text, JSON and summaries."""

import json
import os

from route_service import RouteResult


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def to_summary(result):
    """Extract the key figures of a route as a dictionary."""
    return {
        "total_distance_km": round(result.distance_m / 1000.0, 3),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time_min,
    }


def format_text(result):
    """Render a route result as console-friendly text."""
    summary = to_summary(result)
    bar = "=" * 60
    out = [bar, f"Route: {result.start} -> {result.end}", f"Query mode: {result.mode}"]
    if result.max_transfers is not None:
        out.append(f"Maximum transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred line(s): {', '.join(result.preferred_lines)}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("Line segments:")
    for segment in result.segments:
        stops = len(segment.stations) - 1
        out.append(f"  [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]} ({stops} stops)")

    out.append(f"Transfers ({len(result.transfers)}):")
    if result.transfers:
        for transfer in result.transfers:
            out.append(f"  Transfer at {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  None (direct ride)")

    out.append("-" * 60)
    out.append("Summary:")
    out.append(f"  Total distance: {format_distance(result.distance_m)}")
    out.append(f"  Number of transfers: {summary['transfer_count']}")
    out.append(f"  Estimated travel time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append(f"  Involved lines: {', '.join(result.involved_lines)}")
    out.append(f"Fare: {result.fare} yuan")
    out.append(bar)
    return "\n".join(out)


def to_json_dict(result):
    """Convert a route result to a JSON-serializable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "preferred_lines": list(result.preferred_lines),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
            "segments": [
                {"line": seg.line, "stations": list(seg.stations)} for seg in result.segments
            ],
        },
        "distance": {
            "meters": round(result.distance_m, 1),
            "kilometers": round(result.distance_m / 1000.0, 3),
        },
        "fare_yuan": result.fare,
        "estimated_time_minutes": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "involved_lines": result.involved_lines,
        "summary": to_summary(result),
    }


def render(result, fmt="text", pretty=True):
    """Render a route result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2 if pretty else None)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def write_report(content, path):
    """Append a rendered report to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content.rstrip("\n") + "\n")
