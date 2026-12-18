"""Path visualization, summary generation and report export."""

import json


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def generate_summary(result):
    """Extract key figures from a RouteResult."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 3),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def build_report(result):
    """Build the structured (JSON-serialisable) representation of a route."""
    summary = generate_summary(result)
    cfg = result.config
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": cfg.mode,
            "max_transfers": cfg.max_transfers,
            "line_preference": list(cfg.preferred_lines),
        },
        "path": list(result.stations),
        "distance": {
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "lines": list(result.lines),
        "transfers": [dict(t) for t in result.transfers],
        "segments": [dict(s) for s in result.segments],
    }


def format_json(result):
    """Return the JSON text report of a route."""
    return json.dumps(build_report(result), ensure_ascii=False, indent=2)


def format_text(result):
    """Return the console-formatted text report of a route."""
    summary = generate_summary(result)
    cfg = result.config
    out = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {cfg.mode}")
    if cfg.max_transfers is not None:
        out.append(f"Max transfers: {cfg.max_transfers}")
    if cfg.preferred_lines:
        out.append(f"Line preference: {', '.join(cfg.preferred_lines)}")
    out.append("")
    out.append(f"Stations ({len(result.stations)}): " + " -> ".join(result.stations))
    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                   f"({seg['hops']} hop(s), {format_distance(seg['distance_m'])})")
    out.append("")
    if result.transfers:
        out.append("Transfer stations:")
        for t in result.transfers:
            out.append(f"  {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(summary['total_distance_m'])}")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)
