"""Path visualization and export: console text, JSON and file output."""

import json
import os

from path_service import RouteResult  # noqa: F401  (documented result type)


def _km(meters):
    return round(meters / 1000.0, 2)


def build_summary(result):
    """Build a structured, JSON-serializable summary of a route result."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.preferred_lines),
        },
        "path": list(result.station_names),
        "distance_m": result.distance_m,
        "distance_km": _km(result.distance_m),
        "fare_yuan": result.fare,
        "estimated_time_min": round(result.estimated_time_min, 1),
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "stops": len(seg.station_names) - 1,
                "distance_m": seg.distance_m,
                "stations": list(seg.station_names),
            }
            for seg in result.segments
        ],
        "transfer_stations": [
            {
                "station": tp.station,
                "from_line": tp.from_line,
                "to_line": tp.to_line,
                "lines_at_station": list(tp.station_lines),
            }
            for tp in result.transfer_points
        ],
    }


def format_json(result):
    """Return the route summary as an indented JSON string."""
    return json.dumps(build_summary(result), ensure_ascii=False, indent=2)


def format_text(result):
    """Return a console-friendly report of the route and fare."""
    bar = "=" * 56
    out = [
        bar,
        "Beijing Subway Fare Query Result",
        bar,
        f"Starting station : {result.start}",
        f"Ending station   : {result.end}",
        f"Query mode       : {result.mode}",
    ]
    if result.max_transfers is not None:
        out.append(f"Max transfers    : {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference  : {', '.join(result.preferred_lines)}")

    out.append("")
    out.append(f"Route ({len(result.station_names)} stations):")
    for index, name in enumerate(result.station_names, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        stops = len(seg.station_names) - 1
        out.append(
            f"  [{seg.line}] {seg.start} -> {seg.end} "
            f"({stops} stops, {seg.distance_m} m)"
        )

    out.append("")
    if result.transfer_points:
        out.append("Transfer stations:")
        for tp in result.transfer_points:
            served = ", ".join(tp.station_lines) if tp.station_lines else "n/a"
            out.append(
                f"  - {tp.station}: {tp.from_line} -> {tp.to_line} "
                f"(lines at station: {served})"
            )
    else:
        out.append("Transfer stations: none (no transfer required)")

    out.append("")
    out.append(f"Total distance : {result.distance_m} m ({_km(result.distance_m):.2f} km)")
    out.append(f"Transfers      : {result.transfer_count}")
    out.append(f"Estimated time : {result.estimated_time_min:.1f} min")
    out.append(f"Lines involved : {', '.join(result.lines)}")
    out.append(f"Fare: {result.fare} yuan")
    out.append(bar)
    return "\n".join(out)


def export_to_file(content, path):
    """Append report content to a file, creating parent directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
        handle.write("\n")
