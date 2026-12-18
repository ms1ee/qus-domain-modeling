"""Path visualisation and report export (text and JSON)."""

import json

from route_service import RouteResult  # noqa: F401  (documents the consumed type)


FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def to_text(result):
    """Render the route as console-formatted text."""
    out = [
        "Beijing Subway Route Query",
        "-" * 40,
        f"Starting station : {result.start}",
        f"Ending station   : {result.end}",
        f"Query mode       : {result.mode}",
        "Max transfers    : "
        + ("unlimited" if result.max_transfers is None else str(result.max_transfers)),
        "Line preference  : " + (", ".join(result.preferred_lines) or "none"),
        "",
        "Route segments:",
    ]
    for index, seg in enumerate(result.segments, 1):
        stops = len(seg.stations) - 1
        out.append(f"  {index}. {seg.line}: {seg.start} -> {seg.end} ({stops} stops)")

    if result.transfers:
        out.append("Transfers:")
        for t in result.transfers:
            out.append(f"  - at {t.station}: {t.from_line} -> {t.to_line}")
    else:
        out.append("Transfers: none")

    out.append("")
    out.append(f"Station sequence ({len(result.stations)} stations):")
    out.append("  " + " -> ".join(result.stations))
    out.append("")
    out.append(f"Total distance : {format_distance(result.distance_m)}")
    out.append(f"Transfers      : {result.transfer_count}")
    out.append(f"Lines involved : {', '.join(result.lines)}")
    out.append(f"Estimated time : {result.estimated_time_min:.2f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def to_json(result):
    """Render the route as a JSON document for programmatic use."""
    data = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": {
            "stations": result.stations,
            "segments": [
                {
                    "line": seg.line,
                    "start": seg.start,
                    "end": seg.end,
                    "station_count": len(seg.stations),
                }
                for seg in result.segments
            ],
        },
        "distance_m": result.distance_m,
        "distance_km": round(result.distance_m / 1000.0, 2),
        "fare": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "summary": build_summary(result),
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def render(result, fmt=FORMAT_TEXT):
    """Render a RouteResult in the requested format.

    Raises:
        ValueError: if the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return to_text(result)
    if fmt == FORMAT_JSON:
        return to_json(result)
    raise ValueError(f"Unsupported output format '{fmt}'")
