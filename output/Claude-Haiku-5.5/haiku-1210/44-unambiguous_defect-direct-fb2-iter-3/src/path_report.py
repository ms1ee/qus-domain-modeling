"""Path summary generation and report rendering (text and JSON)."""

from __future__ import annotations

import json
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from network import SubwayNetwork
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath

MODE_LABELS = {
    "shortest_distance": "shortest distance",
    "least_transfer": "minimum transfers",
    "comprehensive": "comprehensive optimal",
}


class StationNotFoundError(ValueError):
    """Raised when a station name cannot be matched to the network."""


def _make_segment(names: list[str], edges: list, start: int, end: int) -> dict:
    """Build the description of a single-line segment covering edges[start:end]."""
    distance = sum(edge.weight for edge in edges[start:end])
    return {
        "line": edges[start].line,
        "from": names[start],
        "to": names[end],
        "stations": names[start : end + 1],
        "station_count": end - start + 1,
        "distance_m": int(distance),
    }


def build_path_report(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> dict:
    """Compute the route between two stations and assemble a summary.

    Raises:
        StationNotFoundError: If a station name does not exist.
        ValueError: If the start and end stations are the same.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config or PathfindingConfig()
    start = network.standardize(start_name)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_name}' does not exist, please check the station name"
        )
    end = network.standardize(end_name)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_name}' does not exist, please check the station name"
        )
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.number_of(start)
    target = network.number_of(end)
    sp = ShortestPath(network.graph, source, config)
    if not sp.has_path_to(target):
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' under the current constraints"
        )

    numbers, edges = sp.path_with_edges(target)
    names = [network.name_of(n) for n in numbers]
    distance = int(sp.dist_to[target])
    transfer_count = sp.get_transfer_count(target)

    segments: list[dict] = []
    seg_start = 0
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            segments.append(_make_segment(names, edges, seg_start, i))
            seg_start = i
    if edges:
        segments.append(_make_segment(names, edges, seg_start, len(edges)))

    transfers = []
    for k in range(1, len(segments)):
        transfers.append(
            {
                "station": segments[k]["from"],
                "from_line": segments[k - 1]["line"],
                "to_line": segments[k]["line"],
            }
        )

    lines: list[str] = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "segments": segments,
        "transfers": transfers,
        "distance": {
            "meters": distance,
            "kilometers": round(distance / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines,
    }


def render_text(report: dict) -> str:
    """Render a report as human-readable console text."""
    query = report["query"]
    out: list[str] = []
    out.append("=" * 56)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 56)
    out.append(f"From: {query['start']}")
    out.append(f"To: {query['end']}")
    out.append(f"Mode: {query['mode']} ({MODE_LABELS.get(query['mode'], query['mode'])})")
    max_t = query["max_transfers"]
    out.append(f"Max transfers: {'unlimited' if max_t is None else max_t}")
    if query["line_preference"]:
        out.append("Line preference: " + ", ".join(query["line_preference"]))
    out.append("")

    path = report["path"]
    out.append(f"Station sequence ({len(path)} stations):")
    for idx, name in enumerate(path, start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for idx, seg in enumerate(report["segments"], start=1):
        out.append(
            f"  {idx}. [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({seg['station_count']} stations, {seg['distance_m']} m)"
        )
    out.append("")

    out.append(f"Transfers: {report['transfer_count']}")
    if report["transfers"]:
        for transfer in report["transfers"]:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("  (no transfer required)")
    out.append(f"Lines involved: {', '.join(report['lines'])}")
    out.append("")

    dist = report["distance"]
    out.append(f"Total distance: {dist['meters']} m ({dist['kilometers']:.2f} km)")
    out.append(f"Estimated time: {report['estimated_time_minutes']:.1f} min")
    out.append(f"Fare: {report['fare']} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def render_json(report: dict) -> str:
    """Render a report as indented JSON."""
    return json.dumps(report, ensure_ascii=False, indent=2)
