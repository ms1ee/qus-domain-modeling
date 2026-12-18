"""Path visualization and export: console text, JSON and file output."""

import json
import os


def format_distance(distance_m):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_summary(result):
    """Extract key summary information from a query result."""
    return {
        "total_distance_km": round(result["distance_m"] / 1000.0, 2),
        "total_fare_yuan": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def format_text(result):
    """Render a query result as console-friendly text."""
    query = result["query"]
    path = result["path"]
    out = []
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference: {', '.join(query['line_preference'])}")
    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for i, name in enumerate(path, start=1):
        out.append(f"  {i:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for seg in result["segments"]:
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['hops']} hops, {format_distance(seg['distance_m'])})"
        )
    out.append("")
    if result["transfers"]:
        out.append(f"Transfers ({len(result['transfers'])}):")
        for t in result["transfers"]:
            out.append(f"  At {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("Transfers: none (direct route)")
    out.append(f"Lines involved: {', '.join(result['lines'])}")
    out.append(f"Total distance: {format_distance(result['distance_m'])}")
    out.append(f"Transfer count: {result['transfer_count']}")
    out.append(f"Estimated time: {result['estimated_time_min']} min")
    out.append(f"Fare: {result['fare']} yuan")
    return "\n".join(out)


def format_json(result):
    """Render a query result as a structured JSON document."""
    payload = {
        "query": result["query"],
        "path": result["path"],
        "distance_m": result["distance_m"],
        "distance_km": result["distance_km"],
        "fare": result["fare"],
        "estimated_time_min": result["estimated_time_min"],
        "transfer_count": result["transfer_count"],
        "transfers": result["transfers"],
        "lines": result["lines"],
        "segments": result["segments"],
        "summary": build_summary(result),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_report(content, output_file):
    """Write report content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
