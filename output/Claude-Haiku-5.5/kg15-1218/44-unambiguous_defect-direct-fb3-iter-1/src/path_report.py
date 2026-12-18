"""Visualization and export of route query results.

Supports a console-friendly text report and a structured JSON report, plus
writing either format to a file.
"""

import json
import os


FORMATS = ("text", "json")


def build_summary(result):
    """Return the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": result.distance_km,
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
        "station_count": len(result.stations),
    }


def result_to_dict(result):
    """Convert a ``RouteResult`` into a JSON-serializable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": list(result.stations),
        "distance_m": result.distance_m,
        "distance_km": result.distance_km,
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfers": [dict(item) for item in result.transfers],
        "segments": [
            {
                "line": seg["line"],
                "from": seg["from"],
                "to": seg["to"],
                "station_count": seg["station_count"],
                "distance_m": seg["distance_m"],
            }
            for seg in result.segments
        ],
        "lines": list(result.lines),
        "summary": build_summary(result),
    }


def format_text(result):
    """Return a console-formatted report for one route."""
    divider = "-" * 64
    out = []
    out.append("=" * 64)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers allowed: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")
    out.append(divider)
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        marker = ""
        if index == 1:
            marker = "  [start]"
        elif index == len(result.stations):
            marker = "  [end]"
        out.append(f"  {index:>3}. {name}{marker}")
    out.append(divider)
    out.append("Line segments:")
    for seg in result.segments:
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['station_count']} stations, {seg['distance_m']} m)"
        )
    out.append(f"Transfers: {result.transfer_count}")
    if result.transfers:
        for item in result.transfers:
            out.append(
                f"  - {item['station']} (transfer station): "
                f"{item['from_line']} -> {item['to_line']}"
            )
    else:
        out.append("  None (direct ride)")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(divider)
    out.append(
        f"Total distance: {result.distance_m} m ({result.distance_km:.2f} km)"
    )
    out.append(f"Estimated travel time: {result.estimated_time_min} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 64)
    return "\n".join(out)


def format_json(result):
    """Return the structured JSON report for one route."""
    return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)


def format_report(result, fmt="text"):
    """Format one result using ``fmt`` ('text' or 'json')."""
    if fmt == "text":
        return format_text(result)
    if fmt == "json":
        return format_json(result)
    raise ValueError(f"unsupported output format '{fmt}'")


def format_batch(results, fmt="text"):
    """Format several results for file export.

    Text reports are separated by blank lines; JSON output is always a list
    so the file remains valid JSON however many queries were made.
    """
    if fmt == "text":
        return "\n\n".join(format_text(result) for result in results)
    if fmt == "json":
        return json.dumps(
            [result_to_dict(result) for result in results], ensure_ascii=False, indent=2
        )
    raise ValueError(f"unsupported output format '{fmt}'")


def export_report(content, path):
    """Write report content to ``path``, creating parent directories if needed.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
