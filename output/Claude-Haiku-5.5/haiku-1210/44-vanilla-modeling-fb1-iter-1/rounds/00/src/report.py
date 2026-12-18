"""Path visualisation and export: console text, JSON, and file output."""

import json


def format_distance(distance_m):
    """Format a distance: meters for short routes, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_summary(result):
    """Build a JSON-serialisable dictionary describing a route result."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": list(result.station_names),
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 2),
        },
        "fare": {"amount": result.fare, "unit": "yuan"},
        "estimated_time_minutes": round(result.estimated_time, 1),
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "transfers": list(result.transfers),
        "segments": list(result.segments),
    }


def format_json(result):
    """Render the route result as indented JSON text."""
    return json.dumps(build_summary(result), ensure_ascii=False, indent=2)


def format_text(result):
    """Render the route result as human-readable console text."""
    lines_out = []
    rule = "=" * 50
    lines_out.append(rule)
    lines_out.append("Beijing Subway Route")
    lines_out.append(rule)
    pref = ", ".join(result.line_preference) if result.line_preference else "none"
    max_t = result.max_transfers if result.max_transfers is not None else "unlimited"
    lines_out.append(f"Query: {result.start} -> {result.end}")
    lines_out.append(f"Mode: {result.mode} | Max transfers: {max_t} | Line preference: {pref}")
    lines_out.append("")

    lines_out.append(f"Station sequence ({len(result.station_names)} stations):")
    for index, name in enumerate(result.station_names, start=1):
        lines_out.append(f"  {index:>2}. {name}")
    lines_out.append("")

    lines_out.append("Line segments:")
    for seg in result.segments:
        lines_out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['stops']} stop(s), {format_distance(seg['distance_m'])})"
        )
    lines_out.append("")

    lines_out.append("Transfers:")
    if not result.transfers:
        lines_out.append("  None (direct route)")
    else:
        for t in result.transfers:
            lines_out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    lines_out.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'none'}")
    lines_out.append("")

    lines_out.append("Summary:")
    lines_out.append(f"  Total distance: {format_distance(result.distance_m)}")
    lines_out.append(f"  Transfers: {result.transfer_count}")
    lines_out.append(f"  Estimated travel time: {result.estimated_time:.1f} min")
    lines_out.append(f"Fare: {result.fare} yuan")
    lines_out.append(rule)
    return "\n".join(lines_out)


def write_report(content, path):
    """Write report content to a file (overwrites existing content).

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
