"""Formatting of query results as console text or JSON."""

import json


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_summary(result):
    """Extract the key path summary values from a query result."""
    return {
        "distance_m": result["distance_m"],
        "fare": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def render_text(result):
    """Render a query result as console-friendly text."""
    query = result["query"]
    rule = "=" * 56
    thin = "-" * 56
    out = [
        rule,
        "Beijing Subway Fare Query",
        rule,
        f"From: {query['start']}  To: {query['end']}  (mode: {query['mode']})",
    ]
    for notice in result["notices"]:
        out.append(f"Notice: {notice}")
    out.append(thin)

    # Station sequence is displayed from end to start.
    reversed_path = list(reversed(result["path"]))
    out.append("Station sequence (end to start):")
    out.append("  " + " -> ".join(reversed_path))
    out.append(f"Total distance: {format_distance(result['distance_m'])}")
    out.append(f"Number of transfers: {result['transfer_count']}")
    out.append("Lines involved: " + (", ".join(result["lines"]) or "none"))

    out.append("Route segments:")
    for number, segment in enumerate(result["segments"], start=1):
        out.append(
            f"  {number}. {segment['line']}: {segment['from']} -> {segment['to']} "
            f"({segment['stations']} stations, {format_distance(segment['distance_m'])})"
        )

    out.append("Transfer details:")
    if not result["transfers"]:
        out.append("  No transfers required")
    for number, transfer in enumerate(result["transfers"], start=1):
        out.append(
            f"  {number}. At {transfer['station']} "
            f"(serves: {', '.join(transfer['station_lines'])}): "
            f"{transfer['from_line']} -> {transfer['to_line']}"
        )

    out.append(thin)
    out.append(f"Estimated time: {result['estimated_time_min']:.1f} min")
    out.append(f"Fare: {result['fare']} yuan")
    out.append(rule)
    return "\n".join(out)


def render_json(result):
    """Render a query result as a JSON string for programmatic use."""
    summary = build_summary(result)
    payload = {
        "query": result["query"],
        "notices": result["notices"],
        "path": list(reversed(result["path"])),
        "path_order": "end_to_start",
        "distance": {
            "meters": summary["distance_m"],
            "kilometers": round(summary["distance_m"] / 1000.0, 3),
        },
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "lines": result["lines"],
        "segments": result["segments"],
        "transfers": result["transfers"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
