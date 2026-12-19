"""
Path visualization and export for query results.

Builds a structured route description (stations, segments, transfers, summary)
from a computed path, and renders it either as console text or as JSON.
"""

from __future__ import annotations

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters: int) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_route_info(network, nodes: list, edges: list) -> dict:
    """Create the structured route information for a computed path.

    Args:
        network: The ``SubwayNetwork`` providing name lookups and line data.
        nodes: Station numbers from start to end (inclusive).
        edges: The ``Edge`` objects traversed between consecutive stations.

    Returns:
        A dictionary with keys ``stations``, ``segments``, ``transfers``,
        ``lines``, ``total_distance_m``, ``total_distance_km``, ``fare``,
        ``transfer_count``, ``estimated_time_min`` and ``summary``.
    """
    names = [network.name_of(number) for number in nodes]
    total_distance = sum(edge.distance for edge in edges)

    segments: list[dict] = []
    transfers: list[dict] = []
    if edges:
        seg_start = 0
        for idx in range(1, len(edges) + 1):
            if idx == len(edges) or edges[idx].line != edges[seg_start].line:
                seg_edges = edges[seg_start:idx]
                segment_line = edges[seg_start].line
                segments.append({
                    "line": segment_line,
                    "from": names[seg_start],
                    "to": names[idx],
                    "distance_m": sum(e.distance for e in seg_edges),
                    "station_count": idx - seg_start + 1,
                })
                if idx < len(edges):
                    station = names[idx]
                    involved = []
                    for line in [segment_line, edges[idx].line] + network.graph.lines_of(station):
                        if line not in involved:
                            involved.append(line)
                    transfers.append({
                        "station": station,
                        "from_line": segment_line,
                        "to_line": edges[idx].line,
                        "lines": involved,
                    })
                seg_start = idx

    lines: list[str] = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    transfer_count = len(transfers)
    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    summary = {
        "total_distance_m": total_distance,
        "total_fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": estimated_time,
    }

    return {
        "stations": names,
        "segments": segments,
        "transfers": transfers,
        "lines": lines,
        "total_distance_m": total_distance,
        "total_distance_km": round(total_distance / 1000.0, 2),
        "fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": estimated_time,
        "summary": summary,
    }


def format_text(info: dict, query: dict) -> str:
    """Render a route as human-readable console text."""
    rule = "=" * 60
    out = [rule, "Beijing Subway Fare Query", rule]
    out.append(f"Starting station : {query.get('start')}")
    out.append(f"Ending station   : {query.get('end')}")
    out.append(f"Query mode       : {query.get('mode')}")
    max_transfers = query.get("max_transfers")
    out.append(f"Max transfers    : {max_transfers if max_transfers is not None else 'unlimited'}")
    preference = query.get("line_preference")
    out.append(f"Line preference  : {', '.join(preference) if preference else 'none'}")
    out.append("")

    out.append("Station sequence (end -> start):")
    for index, name in enumerate(reversed(info["stations"]), start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Route segments (travel order):")
    if not info["segments"]:
        out.append("  (no travel required)")
    for segment in info["segments"]:
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['station_count']} stations, {format_distance(segment['distance_m'])})"
        )
    out.append("")

    out.append("Transfers:")
    if not info["transfers"]:
        out.append("  None (direct ride)")
    for transfer in info["transfers"]:
        out.append(
            f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
            f"(lines at station: {', '.join(transfer['lines'])})"
        )
    out.append("")

    out.append("Summary:")
    out.append(f"  Total distance : {format_distance(info['total_distance_m'])}")
    out.append(f"  Transfers      : {info['transfer_count']}")
    out.append(f"  Estimated time : {info['estimated_time_min']:.1f} min")
    out.append(f"  Lines involved : {', '.join(info['lines']) if info['lines'] else 'none'}")
    out.append("")
    out.append(f"Fare: {info['fare']} yuan")
    out.append(rule)
    return "\n".join(out)


def format_json(info: dict, query: dict) -> str:
    """Render a route as a JSON document for programmatic integration."""
    payload = {
        "query": {
            "start": query.get("start"),
            "end": query.get("end"),
            "mode": query.get("mode"),
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference"),
            "timestamp": query.get("timestamp"),
        },
        "path": info["stations"],
        "distance": {
            "meters": info["total_distance_m"],
            "kilometers": info["total_distance_km"],
        },
        "fare": info["fare"],
        "estimated_time_minutes": info["estimated_time_min"],
        "transfer_count": info["transfer_count"],
        "lines": info["lines"],
        "segments": info["segments"],
        "transfers": info["transfers"],
        "summary": info["summary"],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
