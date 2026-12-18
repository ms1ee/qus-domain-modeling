"""Path visualization and export: console text, structured JSON and file output."""

import json
import os

from route_service import RouteResult  # noqa: F401  (documents the expected type)


def build_summary(result):
    """Return the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
        "station_count": len(result.stations),
    }


def format_text(result):
    """Render a route as human-readable console text."""
    transfer_names = {t.station for t in result.transfers}
    km = result.distance_m / 1000.0
    lines = [
        "=" * 60,
        "Beijing Subway Route",
        "=" * 60,
        f"From: {result.start}",
        f"To:   {result.end}",
        f"Mode: {result.mode}",
    ]
    if result.max_transfers is not None:
        lines.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        lines.append(f"Preferred lines: {', '.join(result.preferred_lines)}")

    lines.append("")
    lines.append(f"Station sequence ({len(result.stations)} stations):")
    for index, station in enumerate(result.stations, start=1):
        marker = "  [transfer]" if station in transfer_names else ""
        lines.append(f"  {index:>3}. {station}{marker}")

    lines.append("")
    lines.append("Line segments:")
    for index, segment in enumerate(result.segments, start=1):
        stops = len(segment.stations) - 1
        lines.append(f"  {index}. [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]} "
                     f"({stops} stops, {segment.distance_m} m)")

    lines.append("")
    lines.append("Transfers:")
    if not result.transfers:
        lines.append("  No transfers required")
    else:
        for index, transfer in enumerate(result.transfers, start=1):
            lines.append(f"  {index}. At {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    lines.append(f"Lines involved: {', '.join(result.lines)}")

    lines.append("")
    lines.append(f"Total distance: {result.distance_m} m ({km:.2f} km)")
    lines.append(f"Transfer count: {result.transfer_count}")
    lines.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    lines.append(f"Fare: {result.fare} yuan")
    return "\n".join(lines)


def to_json_dict(result):
    """Return the structured representation of a route for programmatic use."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "preferred_lines": list(result.preferred_lines),
        },
        "path": result.stations,
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 2),
        },
        "fare": result.fare,
        "fare_unit": "yuan",
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": list(result.lines),
        "segments": [
            {"line": s.line, "stations": list(s.stations), "distance_m": s.distance_m}
            for s in result.segments
        ],
        "summary": build_summary(result),
    }


def to_json_string(result):
    """Return a single route as an indented JSON document."""
    return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2)


def render_results(results, output_format):
    """Render a list of route results in the requested format ('text' or 'json')."""
    if output_format == "json":
        return json.dumps([to_json_dict(r) for r in results], ensure_ascii=False, indent=2)
    return "\n\n".join(format_text(r) for r in results)


def export_to_file(content, path):
    """Write ``content`` to ``path`` (UTF-8), creating parent directories if needed.

    Returns:
        str: Absolute path of the written file.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return absolute
