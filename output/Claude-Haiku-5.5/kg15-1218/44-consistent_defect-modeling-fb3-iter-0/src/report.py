"""Path visualisation, summary generation and report rendering (text and JSON)."""

import json


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(result):
    """Extract the key figures of a query result.

    Distance is kept in meters only, as required by the PRD.
    """
    return {
        "total_distance_m": round(result.distance_m, 1),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time_min, 1),
    }


def render_text(result):
    """Render a console-friendly text report."""
    out = []
    out.append("=== Beijing Subway Fare Query ===")
    out.append(f"From: {result.origin}")
    out.append(f"To: {result.destination}")
    out.append(f"Mode: {result.mode}")
    out.append(
        "Max transfers: "
        + (str(result.max_transfers) if result.max_transfers is not None else "unlimited")
    )
    out.append(
        "Line preference: "
        + (result.line_preference if result.line_preference else "none")
    )
    for note in result.notes:
        out.append(f"Note: {note}")

    if not result.found:
        out.append("No route could be found for this query.")
        return "\n".join(out)

    out.append("")
    out.append("Station sequence (destination to origin):")
    for station in reversed(result.station_names):
        out.append(f"  {station}")

    out.append("")
    out.append("Route segments (travel order):")
    for segment in result.segments:
        stations = segment["stations"]
        out.append(
            f"  {segment['line']}: {' -> '.join(stations)} ({len(stations)} stations)"
        )

    out.append("")
    if result.transfers:
        out.append(f"Transfers ({len(result.transfers)}):")
        for transfer in result.transfers:
            out.append(
                f"  Transfer at {transfer['station']}: "
                f"{transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("Transfers (0): no transfer required")
    out.append(f"Lines involved: {', '.join(result.lines)}")

    out.append("")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def build_json_data(result):
    """Build the structured (JSON-serialisable) representation of a query result."""
    return {
        "query": {
            "origin": result.origin,
            "destination": result.destination,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "found": result.found,
        "path": list(reversed(result.station_names)),
        "segments": [
            {"line": segment["line"], "stations": list(segment["stations"])}
            for segment in result.segments
        ],
        "distance_m": round(result.distance_m, 1) if result.found else None,
        "fare": result.fare,
        "estimated_time_min": round(result.estimated_time_min, 1) if result.found else None,
        "transfer_count": result.transfer_count,
        "transfers": list(result.transfers),
        "lines": list(result.lines),
        "summary": build_summary(result) if result.found else None,
        "notes": list(result.notes),
    }


def render_json(result):
    """Render the query result as a JSON document."""
    return json.dumps(build_json_data(result), ensure_ascii=False, indent=2)


def render_report(result, fmt="text"):
    """Render a query result in the requested format ('text' or 'json')."""
    if fmt == "text":
        return render_text(result)
    if fmt == "json":
        return render_json(result)
    raise ValueError(f"Unsupported output format: {fmt}")
