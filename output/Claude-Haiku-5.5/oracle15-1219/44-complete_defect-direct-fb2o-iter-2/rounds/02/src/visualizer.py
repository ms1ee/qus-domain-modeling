"""Path visualization, summary generation and report export."""

import json
import os

from fare_calculator import Sum_money  # noqa: F401  (fare is taken from RouteResult)


def format_distance(distance_m):
    """Format a distance using meters for short and kilometers for long trips.

    Both units are always shown, e.g. "850 m (0.85 km)" or "12.40 km (12400 m)".
    """
    if distance_m < 1000:
        return f"{distance_m} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def build_summary(result):
    """Extract key figures from a route result.

    Returns:
        dict: total distance (meters and kilometers), fare, transfer count and
        estimated travel time in minutes.
    """
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def render_text(result):
    """Render a route result as console-formatted text."""
    out = []
    out.append(f"Route query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference: {', '.join(result.preferred_lines)}")
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for seg in result.segments:
        out.append(
            f"  [{seg['line']}] {seg['start']} -> {seg['end']} "
            f"({seg['hops']} intervals, {seg['distance']} m)")
    out.append("")

    out.append("Transfer stations:")
    if result.transfer_stations:
        for tr in result.transfer_stations:
            out.append(f"  - {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
    else:
        out.append("  None (no transfer required)")
    out.append("")

    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def result_to_dict(result):
    """Convert a route result into a JSON-serialisable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": result.stations,
        "segments": result.segments,
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000, 2),
        },
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfer_stations": result.transfer_stations,
        "lines": result.lines,
        "summary": build_summary(result),
    }


def render_json(result):
    """Render a route result as a pretty-printed JSON string."""
    return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)


def render(result, fmt="text"):
    """Render a route result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return render_json(result)
    if fmt == "text":
        return render_text(result)
    raise ValueError(f"Unsupported output format '{fmt}'")


def write_output(content, path, append=False):
    """Write rendered content to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
