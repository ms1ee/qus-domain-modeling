"""Path visualization, summary generation and report export."""

import json
import os

from fare_calculator import Sum_money, calculate_estimated_time


def _unique(items):
    """Return unique items preserving their first-seen order."""
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _build_segments(network, numbers, edges):
    """Group consecutive edges on the same line into travel segments."""
    raw = []
    for index, edge in enumerate(edges):
        start_no = numbers[index]
        end_no = numbers[index + 1]
        if not raw or raw[-1]["line"] != edge.line:
            raw.append({"line": edge.line, "numbers": [start_no, end_no], "distance_m": edge.weight})
        else:
            raw[-1]["numbers"].append(end_no)
            raw[-1]["distance_m"] += edge.weight

    segments = []
    for item in raw:
        names = [network.get_station_name(number) for number in item["numbers"]]
        segments.append(
            {
                "line": item["line"],
                "from": names[0],
                "to": names[-1],
                "stations": names,
                "station_count": len(names),
                "distance_m": item["distance_m"],
            }
        )
    return segments


def build_path_summary(network, shortest_path, target, query_info):
    """Build the structured summary of a computed route.

    Args:
        network: SubwayNetwork providing station names.
        shortest_path: ShortestPath instance computed from the source station.
        target: station number of the destination.
        query_info: dict describing the query (start, end, mode, ...).

    Returns:
        dict with path, distance, fare, estimated time, transfers and lines.
    """
    numbers, edges = shortest_path.path_with_edges(target)
    if not numbers:
        raise ValueError("no route exists to the destination station")

    names = [network.get_station_name(number) for number in numbers]
    distance_m = sum(edge.weight for edge in edges)
    transfer_count = shortest_path.get_transfer_count(target)
    segments = _build_segments(network, numbers, edges)

    transfers = [
        {
            "station": left["to"],
            "from_line": left["line"],
            "to_line": right["line"],
        }
        for left, right in zip(segments, segments[1:])
    ]
    lines = _unique(segment["line"] for segment in segments)
    fare = Sum_money(distance_m)
    estimated_time = calculate_estimated_time(distance_m, transfer_count)

    return {
        "query": dict(query_info),
        "path": names,
        "station_count": len(names),
        "distance_m": distance_m,
        "distance_km": round(distance_m / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": lines,
        "segments": segments,
    }


def format_text(summary):
    """Render a summary as console-friendly text."""
    query = summary["query"]
    max_transfers = query.get("max_transfers")
    preference = query.get("line_preference") or []
    out = [
        "=" * 64,
        f"Route: {query['start']} -> {query['end']}",
        (
            f"Mode: {query['mode']}  |  Max transfers: "
            f"{'unlimited' if max_transfers is None else max_transfers}  |  "
            f"Line preference: {', '.join(preference) if preference else 'none'}"
        ),
        "-" * 64,
        f"Stations ({summary['station_count']}): " + " -> ".join(summary["path"]),
        "",
        "Line segments:",
    ]
    for index, segment in enumerate(summary["segments"], start=1):
        out.append(
            f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['station_count']} stations, {segment['distance_m']} m)"
        )

    out.append("")
    if summary["transfers"]:
        out.append("Transfer stations:")
        for transfer in summary["transfers"]:
            out.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("Transfer stations: none")

    out.extend(
        [
            f"Lines involved: {', '.join(summary['lines'])}",
            "-" * 64,
            f"Total distance: {summary['distance_m']} m ({summary['distance_km']:.2f} km)",
            f"Transfer count: {summary['transfer_count']}",
            f"Estimated time: {summary['estimated_time_min']:.1f} min",
            f"Fare: {summary['fare']} yuan",
            "=" * 64,
        ]
    )
    return "\n".join(out)


def format_json(summary):
    """Render a summary as an indented JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def append_report(content, path):
    """Append a rendered report to ``path``, creating directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
    return path
