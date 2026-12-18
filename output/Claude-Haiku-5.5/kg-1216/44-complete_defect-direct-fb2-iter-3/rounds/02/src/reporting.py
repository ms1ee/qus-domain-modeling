"""Path visualization, summary generation and report export."""

import json
import os

from pathfinding import MODE_SHORTEST_DISTANCE


def format_distance(distance_m):
    """Format a distance using meters for short trips and kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def summarize(result):
    """Extract the key figures of a route result.

    Returns:
        dict with total_distance_km, fare, transfer_count and estimated_time_min.
    """
    return {
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def format_text(result):
    """Render a console-friendly text report including path details and fare."""
    summary = summarize(result)
    width = 60
    lines = []
    lines.append("=" * width)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * width)
    lines.append(f"Starting station: {result.start}")
    lines.append(f"Ending station:   {result.end}")
    lines.append(f"Query mode:       {result.mode}")
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    lines.append(f"Max transfers:    {max_t}")
    pref = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    lines.append(f"Line preference:  {pref}")
    lines.append("")

    lines.append(f"Station sequence ({len(result.path)} stations):")
    for index, name in enumerate(result.path, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")

    lines.append("Line segments:")
    for index, seg in enumerate(result.segments, start=1):
        lines.append(
            f"  {index}. [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['stations']} stations, {format_distance(seg['distance_m'])})"
        )
    lines.append("")

    lines.append("Transfer stations:")
    if result.transfers:
        for transfer in result.transfers:
            lines.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        lines.append("  None (no line change)")
    lines.append("")

    lines.append(f"Lines involved:   {', '.join(result.lines)}")
    lines.append(f"Total distance:   {format_distance(result.distance_m)}")
    lines.append(f"Transfers:        {result.transfer_count}")
    lines.append(f"Estimated time:   {result.estimated_time_min:.1f} min")
    lines.append("-" * width)
    lines.append(
        f"Summary: {summary['total_distance_km']:.2f} km, "
        f"{summary['transfer_count']} transfer(s), "
        f"about {summary['estimated_time_min']:.1f} min"
    )
    lines.append(f"Fare: {result.fare} yuan")
    lines.append("=" * width)
    return "\n".join(lines)


def format_json(result):
    """Render the result as a JSON document for programmatic integration."""
    payload = result.to_dict()
    payload["summary"] = summarize(result)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render(result, fmt):
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    return format_text(result)


def write_report(content, path, append=True):
    """Write report content to a file, creating parent directories if needed.

    Args:
        content: Text to write.
        path: Destination file path.
        append: If True, append to an existing file; otherwise overwrite.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
