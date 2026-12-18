"""Path visualisation and export: console text, JSON and file output."""

import json
import os


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time,
    }


def format_text(result):
    """Render a route result as human-readable console text."""
    rule = "=" * 60
    out = [rule, "Beijing Subway Fare Query", rule]
    out.append(f"Starting station : {result.start}")
    out.append(f"Ending station   : {result.end}")
    out.append(f"Query mode       : {result.mode}")
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    out.append(f"Max transfers    : {max_t}")
    pref = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    out.append(f"Line preference  : {pref}")
    out.append("")

    out.append("Station sequence (end to start):")
    for idx, name in enumerate(reversed(result.stations), start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")

    out.append("Route segments (start to end):")
    if result.segments:
        for seg in result.segments:
            out.append(
                f"  [{seg.line}] {seg.start} -> {seg.end} "
                f"({seg.stops} stops, {format_distance(seg.distance_m)})"
            )
    else:
        out.append("  (no travel required)")
    out.append("")

    out.append(f"Transfers: {len(result.transfers)}")
    for info in result.transfers:
        out.append(f"  - {info.station}: {info.from_line} -> {info.to_line}")
    out.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'none'}")
    out.append("")

    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Estimated time: {result.estimated_time:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append(rule)
    return "\n".join(out)


def format_json(result):
    """Render a route result as a JSON document string."""
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(reversed(result.stations)),
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 2),
        },
        "fare_yuan": result.fare,
        "estimated_time_min": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "segments": [
            {
                "line": s.line,
                "start": s.start,
                "end": s.end,
                "stops": s.stops,
                "distance_m": s.distance_m,
            }
            for s in result.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render(result, output_format):
    """Render a result in the requested format ('text' or 'json')."""
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def export_to_file(content, path, append=False):
    """Write rendered content to ``path``, creating parent directories if needed.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content + "\n\n")
