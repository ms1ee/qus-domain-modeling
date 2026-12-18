"""Path visualization and export: summaries, console text and JSON reports."""

import json
from typing import Dict, List, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from subway_network import SubwayNetwork

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
VALID_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def _ordered_unique(values: List[str]) -> List[str]:
    return list(dict.fromkeys(values))


def _find_transfers(network: SubwayNetwork, nodes: List[int], edges: List[Edge]) -> List[dict]:
    """Return transfer records where consecutive edges belong to different lines."""
    transfers = []
    for k in range(1, len(edges)):
        if edges[k - 1].line != edges[k].line:
            station = network.station_name(nodes[k])
            transfers.append(
                {
                    "station": station,
                    "from_line": edges[k - 1].line,
                    "to_line": edges[k].line,
                    "lines_at_station": network.lines_of_station(station),
                }
            )
    return transfers


def _build_segments(network: SubwayNetwork, nodes: List[int], edges: List[Edge]) -> List[dict]:
    """Group consecutive edges served by the same line into segments."""
    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end = index
        distance = 0
        while end < len(edges) and edges[end].line == line:
            distance += edges[end].weight
            end += 1
        segments.append(
            {
                "line": line,
                "from": network.station_name(nodes[index]),
                "to": network.station_name(nodes[end]),
                "station_count": end - index + 1,
                "distance_m": distance,
            }
        )
        index = end
    return segments


def summarize_path(
    network: SubwayNetwork, query: Dict, nodes: List[int], edges: List[Edge]
) -> Dict:
    """Build a structured summary of a computed path.

    Args:
        network: The subway network (for station names and line membership).
        query: Query information (start, end, mode, max_transfers, line_preference).
        nodes: Station numbers along the path.
        edges: Edges along the path.

    Returns:
        A JSON-serialisable dictionary with path, distance, fare, time, transfers
        and line information.
    """
    names = [network.station_name(number) for number in nodes]
    total_m = sum(edge.weight for edge in edges)
    transfers = _find_transfers(network, nodes, edges)
    segments = _build_segments(network, nodes, edges)
    fare = Sum_money(total_m)
    estimated = calculate_estimated_time(total_m, len(transfers))
    lines = _ordered_unique([edge.line for edge in edges])
    return {
        "query": dict(query),
        "path": names,
        "distance": {
            "meters": total_m,
            "kilometers": round(total_m / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": estimated,
        "transfer_count": len(transfers),
        "lines": lines,
        "segments": segments,
        "transfers": transfers,
    }


def format_text(summary: Dict) -> str:
    """Render a path summary as human-readable console text."""
    query = summary["query"]
    path = summary["path"]
    distance = summary["distance"]
    out = []
    out.append(f"Route: {query['start']} -> {query['end']}")
    max_t = query.get("max_transfers")
    pref = query.get("line_preference") or "none"
    out.append(
        f"Mode: {query['mode']} | Max transfers: "
        f"{'unlimited' if max_t is None else max_t} | Line preference: {pref}"
    )
    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for segment in summary["segments"]:
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['station_count']} stations, {segment['distance_m']} m)"
        )
    out.append("")
    out.append("Transfer stations:")
    if not summary["transfers"]:
        out.append("  None (no transfer needed)")
    for transfer in summary["transfers"]:
        out.append(
            f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
            f"(lines at station: {', '.join(transfer['lines_at_station'])})"
        )
    out.append("")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Total distance: {distance['meters']} m ({distance['kilometers']:.2f} km)")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']} minutes")
    out.append(f"Fare: {summary['fare']} yuan")
    return "\n".join(out)


def format_json(summary: Dict) -> str:
    """Render a path summary as indented JSON."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def format_summary(summary: Dict, fmt: str = FORMAT_TEXT) -> str:
    """Render a path summary in the requested format ('text' or 'json')."""
    if fmt == FORMAT_JSON:
        return format_json(summary)
    if fmt == FORMAT_TEXT:
        return format_text(summary)
    raise ValueError(f"unsupported output format '{fmt}'")
