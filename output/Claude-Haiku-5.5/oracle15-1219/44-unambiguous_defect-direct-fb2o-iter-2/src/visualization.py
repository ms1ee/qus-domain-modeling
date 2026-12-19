"""Rendering of route results: console text, JSON and file output."""

import json
import os

from route_planner import Route  # noqa: F401  (documentation of the input type)


def summarize_route(route):
    """Return the key summary figures of a route as a dict."""
    return {
        "total_distance_m": route.distance_m,
        "total_distance_km": round(route.distance_km, 2),
        "total_fare": route.fare,
        "transfer_count": route.transfer_count,
        "estimated_time_min": route.estimated_minutes,
        "lines": list(route.lines),
    }


def format_route_text(route):
    """Return a human-readable console report of a route."""
    summary = summarize_route(route)
    out = []
    out.append("=" * 60)
    out.append(f"Route: {route.source} -> {route.destination}")
    out.append(f"Mode: {route.mode}")
    out.append("-" * 60)
    out.append(f"Stations ({len(route.stations)}): " + " -> ".join(route.stations))
    out.append("")
    out.append("Line segments:")
    for index, segment in enumerate(route.segments, 1):
        stops = segment["stations"]
        out.append(f"  {index}. [{segment['line']}] {len(stops)} stations: " + " -> ".join(stops))
    out.append("")

    if route.transfers:
        out.append("Transfer stations:")
        for transfer in route.transfers:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
                f"(lines at station: {', '.join(transfer['lines'])})"
            )
    else:
        out.append("Transfer stations: none (direct ride)")

    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(
        f"Total distance: {summary['total_distance_m']} m "
        f"({summary['total_distance_km']} km)"
    )
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {route.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def route_to_dict(route):
    """Return a JSON-serialisable dict describing a route."""
    summary = summarize_route(route)
    return {
        "query": {
            "start": route.source,
            "end": route.destination,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.line_preference,
        },
        "path": list(route.stations),
        "segments": route.segments,
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare": summary["total_fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "transfers": route.transfers,
        "lines": summary["lines"],
    }


def format_route_json(route):
    """Return the route report as an indented JSON string."""
    return json.dumps(route_to_dict(route), ensure_ascii=False, indent=2)


def write_output(text, output_file, append=False):
    """Write rendered output to ``output_file`` (UTF-8), creating folders as needed.

    If ``append`` is True the text is appended after a blank line; otherwise
    the file is overwritten.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as fh:
        if append:
            fh.write("\n")
        fh.write(text)
        fh.write("\n")
