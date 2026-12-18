"""Path summary generation and report formatting.

A summary is a plain dictionary containing the query, the station sequence,
distances, fare, estimated time, transfers and involved lines. It can be
rendered as console text or as JSON.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Sequence

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import PathfindingConfig


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def _segments(station_names: Sequence[str], edges: Sequence[Edge]) -> List[Dict[str, Any]]:
    """Group consecutive edges that share a line into ride segments."""
    segments: List[Dict[str, Any]] = []
    if not edges:
        return segments
    start = 0
    for idx in range(1, len(edges) + 1):
        if idx == len(edges) or edges[idx].line != edges[start].line:
            part = edges[start:idx]
            segments.append(
                {
                    "line": edges[start].line,
                    "from": station_names[start],
                    "to": station_names[idx],
                    "stops": len(part),
                    "distance_m": sum(e.distance for e in part),
                }
            )
            start = idx
    return segments


def _transfers(
    station_names: Sequence[str],
    edges: Sequence[Edge],
    station_lines: Mapping[str, Sequence[str]],
) -> List[Dict[str, Any]]:
    """Identify transfer stations where the line changes."""
    transfers: List[Dict[str, Any]] = []
    for idx in range(1, len(edges)):
        if edges[idx - 1].line != edges[idx].line:
            name = station_names[idx]
            transfers.append(
                {
                    "station": name,
                    "from_line": edges[idx - 1].line,
                    "to_line": edges[idx].line,
                    "lines_at_station": list(station_lines.get(name, [])),
                }
            )
    return transfers


def build_summary(
    start: str,
    end: str,
    config: PathfindingConfig,
    station_names: Sequence[str],
    edges: Sequence[Edge],
    station_lines: Mapping[str, Sequence[str]],
) -> Dict[str, Any]:
    """Build the structured summary of a computed route.

    Args:
        start: Official name of the starting station.
        end: Official name of the ending station.
        config: The query configuration used.
        station_names: Ordered station names of the path (including endpoints).
        edges: Ordered edges of the path.
        station_lines: Mapping from station name to the lines serving it.

    Returns:
        Dictionary with query, path, distance, fare, time, transfers and lines.

    Raises:
        ValueError, TypeError: If fare or time calculation fails.
    """
    distance = float(sum(e.distance for e in edges))
    transfers = _transfers(station_names, edges, station_lines)
    transfer_count = len(transfers)
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(station_names),
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": round(estimated_time, 1),
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": lines,
        "segments": _segments(station_names, edges),
    }


def format_text(summary: Mapping[str, Any]) -> str:
    """Render a summary as console-friendly text."""
    query = summary["query"]
    max_t = query["max_transfers"]
    pref = ", ".join(query["line_preference"]) or "none"
    path = summary["path"]
    out: List[str] = [
        f"Route from {query['start']} to {query['end']}",
        f"Mode: {query['mode']} | Max transfers: "
        f"{'unlimited' if max_t is None else max_t} | Line preference: {pref}",
        "",
        f"Station sequence ({len(path)} stations):",
        "  " + " -> ".join(path),
        "",
        "Route segments:",
    ]
    for seg in summary["segments"]:
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['stops']} stops, {format_distance(seg['distance_m'])})"
        )
    if summary["transfers"]:
        out.append("Transfer stations:")
        for item in summary["transfers"]:
            out.append(
                f"  {item['station']}: {item['from_line']} -> {item['to_line']} "
                f"(lines at station: {', '.join(item['lines_at_station'])})"
            )
    else:
        out.append("Transfer stations: none")
    out.extend(
        [
            "",
            f"Total distance: {format_distance(summary['distance_m'])}",
            f"Transfers: {summary['transfer_count']}",
            f"Lines involved: {', '.join(summary['lines'])}",
            f"Estimated time: {summary['estimated_time_min']:.1f} min",
            f"Fare: {summary['fare']} yuan",
        ]
    )
    return "\n".join(out)


def format_json(summary: Mapping[str, Any]) -> str:
    """Render a summary as indented JSON."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def format_summary(summary: Mapping[str, Any], fmt: str) -> str:
    """Render a summary in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(summary)
    return format_text(summary)


def append_report(path: str, summary: Mapping[str, Any], fmt: str) -> None:
    """Append a result to a file.

    Text results are appended as blocks. JSON results are appended as one
    compact JSON object per line (JSON Lines), so repeated queries stay parseable.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as fh:
        if fmt == "json":
            fh.write(json.dumps(summary, ensure_ascii=False) + "\n")
        else:
            fh.write(format_text(summary) + "\n\n")
