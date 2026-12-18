"""Report generation: console text and JSON formats for query results."""

import json
from dataclasses import dataclass


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: The rendered report content.
    """

    format: str
    content: str


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones.

    Short distances (< 1000 m) show meters followed by kilometers;
    long distances show kilometers followed by meters.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def format_text(result):
    """Render a QueryResult as human-readable console text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Start station   : {result.start}")
    out.append(f"End station     : {result.end}")
    out.append(f"Query mode      : {result.mode}")
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    out.append(f"Max transfers   : {max_t}")
    prefs = ", ".join(result.line_preference) or "none"
    out.append(f"Line preference : {prefs}")
    out.append("")

    out.append(f"Station sequence ({len(result.path)} stations):")
    for i, name in enumerate(result.path, 1):
        out.append(f"  {i:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for seg in result.segments:
        out.append(f"  [{seg.line}] {seg.start} -> {seg.end} "
                   f"({seg.stations} stations, {format_distance(seg.distance_m)})")
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (no transfer required)")
    else:
        for t in result.transfers:
            out.append(f"  - {t.station}: {t.from_line} -> {t.to_line}")
    out.append("")

    out.append(f"Total distance : {format_distance(result.total_distance_m)}")
    out.append(f"Transfer count : {result.transfer_count}")
    out.append(f"Involved lines : {', '.join(result.lines)}")
    out.append(f"Estimated time : {result.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result):
    """Render a QueryResult as a JSON document for programmatic use."""
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.path,
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "distance_m": round(seg.distance_m, 2),
                "stations": seg.stations,
            }
            for seg in result.segments
        ],
        "distance_m": round(result.total_distance_m, 2),
        "distance_km": round(result.total_distance_m / 1000.0, 3),
        "fare": result.fare,
        "estimated_time_minutes": round(result.estimated_time_minutes, 2),
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(result, fmt="text"):
    """Build a Report in the requested format ("text" or "json").

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == "text":
        return Report("text", format_text(result))
    if fmt == "json":
        return Report("json", format_json(result))
    raise ValueError(f"unsupported output format '{fmt}'")
