"""Path visualisation and export.

Provides a path summary, console text rendering, JSON rendering and file export.
"""

import json
import os

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def summarize(result):
    """Extract key figures from a route result.

    Returns:
        dict: Origin, destination, distance (m and km), fare, transfer count,
        estimated time, number of stops and involved lines.
    """
    path = result["path"]
    return {
        "origin": result["query"]["origin"],
        "destination": result["query"]["destination"],
        "total_distance_m": result["distance_m"],
        "total_distance_km": result["distance_km"],
        "fare": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
        "stop_count": max(len(path) - 1, 0),
        "lines": list(result["lines"]),
    }


def format_text(result):
    """Render a route result as console-formatted text."""
    query = result["query"]
    summary = summarize(result)
    path = result["path"]
    out = []

    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Mode: {MODE_LABELS.get(query['mode'], query['mode'])}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append("Line preference: " + ", ".join(query["line_preference"]))
    out.append(f"From: {query['origin']}")
    out.append(f"To:   {query['destination']}")
    out.append("")

    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Route segments:")
    for index, segment in enumerate(result["segments"], start=1):
        stops = len(segment["stations"]) - 1
        out.append(f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
                   f"({stops} stops, {segment['distance_m']} m)")
    out.append("")

    out.append("Transfers:")
    if result["transfers"]:
        for transfer in result["transfers"]:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (no transfer required)")
    out.append("")

    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Total distance: {summary['total_distance_m']} m "
               f"({summary['total_distance_km']:.2f} km)")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result):
    """Render a route result as indented JSON for programmatic use."""
    payload = {
        "query": result["query"],
        "path": result["path"],
        "distance_m": result["distance_m"],
        "distance_km": result["distance_km"],
        "fare": result["fare"],
        "estimated_time_min": result["estimated_time_min"],
        "transfer_count": result["transfer_count"],
        "lines": result["lines"],
        "segments": result["segments"],
        "transfers": result["transfers"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_to_file(content, path):
    """Append rendered output to a file (created if missing).

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
    return path
