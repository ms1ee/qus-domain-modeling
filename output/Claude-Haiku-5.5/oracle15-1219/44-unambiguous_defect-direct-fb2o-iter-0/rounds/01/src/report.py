"""Path visualisation, summary generation and report export.

Supported output formats:
    * ``text``: console-friendly report with line segments and transfers.
    * ``json``: structured data for programmatic integration.
"""

import json

from pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER, MODE_SHORTEST_DISTANCE

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


def summarize_path(result):
    """Extract the key figures of a query result into a summary dictionary."""
    return {
        "start": result["query"]["start"],
        "end": result["query"]["end"],
        "station_count": len(result["path"]),
        "total_distance_km": result["distance_km"],
        "total_fare_yuan": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def _format_text(result):
    """Render a query result as a console-friendly text report."""
    query = result["query"]
    path = result["path"]
    segments = result["segments"]
    transfers = result["transfer_stations"]
    mode_label = MODE_LABELS.get(query["mode"], query["mode"])

    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {mode_label}")
    if query.get("line_preference"):
        out.append("Preferred lines: " + ", ".join(query["line_preference"]))
    out.append("-" * 60)
    out.append(f"Stations ({len(path)}): " + " -> ".join(path))
    out.append("")
    out.append("Line segments:")
    for idx, segment in enumerate(segments, start=1):
        out.append(f"  {idx}. [{segment['line']}] {segment['start']} -> {segment['end']} "
                   f"({segment['stop_count']} stops, {segment['distance_m']} m)")
    out.append("")
    if transfers:
        out.append(f"Transfers: {len(transfers)}")
        for transfer in transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("Transfers: 0 (no transfer needed)")
    out.append("Lines involved: " + ", ".join(result["lines"]))
    out.append("-" * 60)
    out.append(f"Total distance: {result['distance_m']} m ({result['distance_km']:.2f} km)")
    out.append(f"Estimated travel time: {result['estimated_time_min']:.1f} min")
    out.append(f"Fare: {result['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def _format_json(result, compact=False):
    """Render a query result as a JSON document."""
    payload = {
        "query": result["query"],
        "path": result["path"],
        "distance": {"meters": result["distance_m"], "kilometers": result["distance_km"]},
        "distance_m": result["distance_m"],
        "distance_km": result["distance_km"],
        "fare": result["fare"],
        "estimated_time_min": result["estimated_time_min"],
        "transfer_count": result["transfer_count"],
        "lines": result["lines"],
        "segments": result["segments"],
        "transfer_stations": result["transfer_stations"],
        "summary": summarize_path(result),
    }
    return json.dumps(payload, ensure_ascii=False, indent=None if compact else 2)


def format_result(result, fmt="text", compact=False):
    """Render a query result in the requested format.

    Args:
        result: Dictionary returned by ``query_service.query_route``.
        fmt: ``"text"`` or ``"json"``.
        compact: For JSON, emit a single line (used for JSON Lines export).

    Returns:
        str: The rendered report.

    Raises:
        ValueError: If the format is unknown.
    """
    if fmt == "text":
        return _format_text(result)
    if fmt == "json":
        return _format_json(result, compact=compact)
    raise ValueError(f"Unsupported output format '{fmt}'")
