"""Path visualization and export: console text, JSON and summary generation."""
import json


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones.

    Both units are shown, e.g. '850 m (0.85 km)' or '12.35 km (12350 m)'.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(result):
    """Return the key summary figures of a route result as a dict."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time_min, 1),
    }


def _mode_description(result):
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    pref = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    return f"{result.mode} (max transfers: {max_t}; line preference: {pref})"


def format_text(result):
    """Return the console-formatted report for a route result."""
    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("=" * 60)
    out.append(f"From: {result.start}")
    out.append(f"To:   {result.end}")
    out.append(f"Mode: {_mode_description(result)}")
    out.append("")

    out.append("Line segments:")
    for index, seg in enumerate(result.segments, 1):
        stations = seg["stations"]
        out.append(
            f"  {index}. [{seg['line']}] {stations[0]} -> {stations[-1]} "
            f"({len(stations)} stations, {format_distance(seg['distance_m'])})")
    out.append("")

    out.append("Transfers:")
    if result.transfers:
        for index, t in enumerate(result.transfers, 1):
            out.append(f"  {index}. At {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  No transfers required")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")

    out.append(f"Complete station sequence ({len(result.station_names)} stations):")
    out.append("  " + " -> ".join(result.station_names))
    out.append("")

    out.append("Summary:")
    out.append(f"  Total distance: {format_distance(result.distance_m)}")
    out.append(f"  Estimated time: {summary['estimated_time_min']} min")
    out.append(f"  Fare: {summary['fare_yuan']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_json_dict(result):
    """Return a JSON-serializable dict describing a route result."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.station_names),
        "distance_m": result.distance_m,
        "distance_km": summary["total_distance_km"],
        "fare": result.fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "transfers": [dict(t) for t in result.transfers],
        "lines": list(result.lines),
        "segments": [
            {"line": s["line"], "stations": list(s["stations"]), "distance_m": s["distance_m"]}
            for s in result.segments
        ],
    }


def format_json(result):
    """Return the JSON report for a route result as a string."""
    return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2)


def format_result(result, fmt="text"):
    """Format a route result as 'text' or 'json'."""
    if fmt == "json":
        return format_json(result)
    if fmt == "text":
        return format_text(result)
    raise ValueError(f"unsupported output format {fmt!r}")
