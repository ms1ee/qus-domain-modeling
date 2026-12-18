"""Path visualization and report export.

Provides console text rendering, structured JSON rendering, and writing of
reports to files.
"""

import json

from pathfinding import VALID_MODES


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometres for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m} m)"


def format_text(result):
    """Render a ``RouteResult`` as console-friendly text."""
    out = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Query mode: {result.config.mode}")
    if result.config.max_transfers is not None:
        out.append(f"Max transfers: {result.config.max_transfers}")
    if result.config.preferred_lines:
        out.append("Line preference: " + ", ".join(result.config.preferred_lines))
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    out.append("  " + " -> ".join(result.stations))
    out.append("")

    out.append("Line segments:")
    for idx, seg in enumerate(result.segments, start=1):
        stops = len(seg.stations) - 1
        out.append(
            f"  {idx}. [{seg.line}] {seg.stations[0]} -> {seg.stations[-1]} "
            f"({stops} stops, {format_distance(seg.distance_m)})"
        )
    out.append("")

    if result.transfers:
        out.append(f"Transfers ({len(result.transfers)}):")
        for t in result.transfers:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("Transfers: none")
    out.append("Lines involved: " + (", ".join(result.lines) if result.lines else "none"))
    out.append("")

    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated travel time: {result.estimated_time_min:.2f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def to_dict(result):
    """Convert a ``RouteResult`` into a JSON-serialisable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.config.mode,
            "max_transfers": result.config.max_transfers,
            "line_preference": result.config.preferred_lines,
        },
        "path": list(result.stations),
        "distance": {
            "meters": result.distance_m,
            "kilometers": result.distance_km,
        },
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfers": [dict(t) for t in result.transfers],
        "lines": result.lines,
        "segments": [
            {
                "line": seg.line,
                "stations": list(seg.stations),
                "distance_m": seg.distance_m,
            }
            for seg in result.segments
        ],
        "summary": result.summary(),
    }


def format_json(result, indent=2):
    """Render a ``RouteResult`` as a JSON string."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=indent)


def render(result, fmt):
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"Unsupported format '{fmt}'")


def write_report(content, path):
    """Append a rendered report to a file, creating it if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
