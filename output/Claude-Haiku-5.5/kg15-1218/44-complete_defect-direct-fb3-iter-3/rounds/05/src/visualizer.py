"""Rendering of route results: console text, JSON, summaries and file export."""

import json

from route_service import RouteResult


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones.

    Distances below 1000 m are shown in meters; longer ones are shown in
    kilometers followed by the exact value in meters.
    """
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000.0:.2f} km ({meters} m)"


def build_summary(result):
    """Extract the key figures of a route result.

    Returns:
        dict: total distance (km), fare (yuan), transfer count and estimated time (minutes).
    """
    return {
        "total_distance_km": round(result.total_distance / 1000.0, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_time, 1),
    }


def render_text(result):
    """Render a route result as console-formatted text."""
    if not isinstance(result, RouteResult):
        raise TypeError("render_text expects a RouteResult")

    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Maximum transfers allowed: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference: {', '.join(result.preferred_lines)}")
    out.append("-" * 60)

    out.append("Station sequence:")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("Line segments:")
    for segment in result.segments:
        stops = len(segment.stations) - 1
        out.append(
            f"  [{segment.line}] {segment.start} -> {segment.end} "
            f"({stops} stop(s), {format_distance(segment.distance)})"
        )

    out.append("Transfers:")
    if result.transfers:
        for transfer in result.transfers:
            out.append(
                f"  At '{transfer.station}': {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("  None (no transfer required)")

    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(result.total_distance)}")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(result):
    """Render a route result as a JSON document (string)."""
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)


def write_output(content, path):
    """Append rendered output to a file, followed by a blank line.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
