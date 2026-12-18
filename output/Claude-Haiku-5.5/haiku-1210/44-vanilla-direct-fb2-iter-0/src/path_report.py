"""Path visualization and export: console text, structured dict and JSON output."""

import json

from .fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER  # noqa: F401 (documented constants)


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(result):
    """Extract the key path summary values.

    Returns:
        dict with total distance (km), fare, transfer count and estimated time.
    """
    return {
        "total_distance_km": round(result.total_distance_m / 1000.0, 3),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time_min, 1),
    }


def to_text(result):
    """Render a console-friendly text report.

    Args:
        result: ``RouteResult`` instance.

    Returns:
        str: Multi-line report including stations, segments, transfers and fare.
    """
    out = []
    out.append("=" * 60)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(result.stations)} stations):")
    out.append("  " + " -> ".join(result.stations))
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(result.segments, 1):
        stops = len(segment["stations"]) - 1
        out.append(f"  {index}. [{segment['line']}] {segment['stations'][0]} -> "
                   f"{segment['stations'][-1]} ({stops} stops)")
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  No transfer required")
    else:
        for transfer in result.transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
                       f" (lines at station: {', '.join(transfer['all_lines'])})")
    out.append("")

    out.append("Summary:")
    out.append(f"  Total distance: {format_distance(result.total_distance_m)}")
    out.append(f"  Transfers: {result.transfer_count}")
    out.append(f"  Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"  Lines involved: {', '.join(result.lines)}")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_dict(result, options=None):
    """Build the structured representation of a route.

    Args:
        result: ``RouteResult`` instance.
        options: Optional dict with ``max_transfers`` and ``line_preference``
            entries describing the query configuration.

    Returns:
        dict: JSON-serialisable report.
    """
    options = options or {}
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": options.get("max_transfers"),
            "line_preference": options.get("line_preference", []),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
        },
        "distance": {
            "meters": round(result.total_distance_m, 1),
            "kilometers": round(result.total_distance_m / 1000.0, 3),
        },
        "fare": result.fare,
        "estimated_time_minutes": round(result.estimated_time_min, 1),
        "transfer_count": result.transfer_count,
        "transfers": list(result.transfers),
        "lines": list(result.lines),
        "segments": [
            {"line": seg["line"], "stations": list(seg["stations"])}
            for seg in result.segments
        ],
        "summary": build_summary(result),
    }


def to_json(result, options=None):
    """Render the route as an indented JSON string (UTF-8 names preserved)."""
    return json.dumps(to_dict(result, options), ensure_ascii=False, indent=2)
