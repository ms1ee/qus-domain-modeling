"""Path visualization and export: console text, JSON and file output."""

import json

from fare_calculator import FARE_TIERS  # noqa: F401  (kept for documentation parity)


def summarize(result):
    """Extract the key summary figures of a route result."""
    return {
        "total_distance_km": round(result.distance_km, 2),
        "total_fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time,
    }


def _format_distance(meters):
    return f"{meters:,.0f} m ({meters / 1000.0:.2f} km)"


def build_report_dict(result):
    """Build the structured (JSON-serialisable) representation of a result."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": list(result.stations),
        "distance_m": result.distance_m,
        "distance_km": round(result.distance_km, 2),
        "fare": result.fare,
        "fare_tier": result.fare_tier,
        "estimated_time_min": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": result.transfers,
        "lines": result.lines,
        "segments": result.segments,
        "summary": summarize(result),
    }


def format_json(result):
    """Return the JSON report string of a route result."""
    return json.dumps(build_report_dict(result), ensure_ascii=False, indent=2)


def format_text(result):
    """Return the console-formatted report of a route result."""
    out = []
    rule = "=" * 64
    out.append(rule)
    out.append("Beijing Subway Fare Query")
    out.append(rule)
    out.append(f"From: {result.start}")
    out.append(f"To:   {result.end}")
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    pref_text = ", ".join(result.line_preference) if result.line_preference else "none"
    out.append(f"Mode: {result.mode} | Max transfers: {max_text} | Line preference: {pref_text}")
    out.append("-" * 64)

    out.append(f"Stations ({len(result.stations)}):")
    out.append("  " + " -> ".join(result.stations))
    out.append("")

    out.append("Route segments:")
    for index, seg in enumerate(result.segments, start=1):
        out.append(f"  {index}. [{seg['line']}] {seg['start']} -> {seg['end']} "
                   f"({seg['stop_count']} stops, {_format_distance(seg['distance_m'])})")
    out.append("")

    out.append(f"Transfers ({result.transfer_count}):")
    if result.transfers:
        for transfer in result.transfers:
            out.append(f"  * {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("-" * 64)

    out.append(f"Total distance: {_format_distance(result.distance_m)}")
    out.append(f"Estimated time: {result.estimated_time:.1f} min")
    out.append(f"Fare tier: {result.fare_tier}")
    out.append(f"Fare: {result.fare} yuan")
    out.append(rule)
    return "\n".join(out)


def write_report(content, path):
    """Write report content to ``path`` (UTF-8). Overwrites existing files.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
