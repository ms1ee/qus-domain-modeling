"""
Path visualization and export.

Builds a structured description of a computed route (stations, segments,
transfers, distance, fare, time) and renders it as console text or JSON.
"""

import json
from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class PathSummary:
    """Key figures of a computed path."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered path report."""

    format: str
    content: str
    output_file: str = None


def build_path_info(graph, query, vertices, edges):
    """Assemble the structured path information dictionary.

    Args:
        graph: models.Graph used to map station numbers to names
        query: dict with keys start, end, mode, max_transfers, line_preference
        vertices: ordered station numbers of the path
        edges: ordered Edge objects of the path
    """
    stations = [graph.number_to_station[v] for v in vertices]
    total_m = sum(edge.distance for edge in edges)

    transfer_stations = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfer_stations.append({
                "station": stations[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    transfer_count = len(transfer_stations)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    segments = []
    if edges:
        start_idx = 0
        for i in range(1, len(edges) + 1):
            if i == len(edges) or edges[i].line != edges[start_idx].line:
                seg_distance = sum(e.distance for e in edges[start_idx:i])
                segments.append({
                    "line": edges[start_idx].line,
                    "from_station": stations[start_idx],
                    "to_station": stations[i],
                    "distance_m": seg_distance,
                    "stops": i - start_idx,
                })
                start_idx = i

    fare = Sum_money(total_m)
    estimated_time = calculate_estimated_time(total_m, transfer_count)

    return {
        "query": {
            "start": query.get("start"),
            "end": query.get("end"),
            "mode": query.get("mode"),
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference"),
        },
        "path": stations,
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 2),
        "fare": fare,
        "estimated_time_minutes": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines,
        "transfer_stations": transfer_stations,
        "segments": segments,
    }


def summarize_path(info):
    """Extract the key summary figures from a path information dict."""
    return PathSummary(
        total_distance_km=round(info["distance_m"] / 1000.0, 2),
        total_fare=info["fare"],
        transfer_count=info["transfer_count"],
        estimated_time_minutes=info["estimated_time_minutes"],
    )


def format_text(info):
    """Render the path information as console text."""
    q = info["query"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {q['start']}")
    out.append(f"To: {q['end']}")
    out.append(f"Mode: {q['mode']}")
    if q.get("max_transfers") is not None:
        out.append(f"Max transfers: {q['max_transfers']}")
    if q.get("line_preference"):
        out.append(f"Line preference: {q['line_preference']}")
    out.append("")

    out.append(f"Route ({len(info['path'])} stations):")
    out.append("  " + " -> ".join(info["path"]))
    out.append("")

    out.append("Line segments:")
    if info["segments"]:
        for i, seg in enumerate(info["segments"], 1):
            out.append(
                f"  {i}. [{seg['line']}] {seg['from_station']} -> {seg['to_station']} "
                f"({seg['stops']} stops, {seg['distance_m']} m)"
            )
    else:
        out.append("  (no segments)")
    out.append("")

    out.append("Transfers:")
    if info["transfer_stations"]:
        for t in info["transfer_stations"]:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  None (direct trip)")
    out.append(f"Transfer count: {info['transfer_count']}")
    out.append(f"Lines involved: {', '.join(info['lines'])}")
    out.append("")

    out.append(f"Total distance: {info['distance_m']} m ({info['distance_km']:.2f} km)")
    out.append(f"Estimated travel time: {info['estimated_time_minutes']:.1f} minutes")
    out.append(f"Fare: {info['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(info):
    """Render the path information as a JSON string."""
    payload = {
        "query": info["query"],
        "path": info["path"],
        "distance_m": info["distance_m"],
        "distance_km": info["distance_km"],
        "fare": info["fare"],
        "estimated_time_minutes": info["estimated_time_minutes"],
        "transfer_count": info["transfer_count"],
        "lines": info["lines"],
        "transfer_stations": info["transfer_stations"],
        "segments": info["segments"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def create_report(info, fmt="text", output_file=None):
    """Create a PathReport in the requested format ('text' or 'json')."""
    if fmt == "text":
        content = format_text(info)
    elif fmt == "json":
        content = format_json(info)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return PathReport(format=fmt, content=content, output_file=output_file)


def export_report(content, output_file):
    """Write report content to a file (UTF-8)."""
    with open(output_file, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
