"""Path summary generation, text/JSON rendering and report export."""

import json
import os

try:
    from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
    from pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER, MODE_SHORTEST_DISTANCE
except ImportError:  # imported as part of the 'src' package
    from src.fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
    from src.pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER, MODE_SHORTEST_DISTANCE

MODE_DESCRIPTIONS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimum",
}


def build_path_summary(station_names, edges, config=None, query=None):
    """Build a structured summary of a computed route.

    Args:
        station_names: Ordered station names from start to end.
        edges: Edge objects traversed between consecutive stations.
        config: PathfindingConfig used for the query (optional).
        query: Optional dict with query information (start, end, ...).

    Returns:
        dict: Summary containing path, distance, fare, time, transfers and lines.

    Raises:
        ValueError: If station and edge sequences are inconsistent.
        FareCalculationError: If the fare cannot be computed.
    """
    if len(station_names) != len(edges) + 1:
        raise ValueError("station sequence and edge sequence are inconsistent")

    total_distance = sum(edge.distance for edge in edges)

    # Group consecutive edges on the same line into segments.
    segments = []
    for idx, edge in enumerate(edges):
        next_station = station_names[idx + 1]
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = next_station
            seg["stops"] += 1
            seg["stations"].append(next_station)
        else:
            segments.append(
                {
                    "line": edge.line,
                    "start": station_names[idx],
                    "end": next_station,
                    "stops": 1,
                    "stations": [station_names[idx], next_station],
                }
            )

    transfer_stations = []
    for i in range(1, len(segments)):
        transfer_stations.append(
            {
                "station": segments[i]["start"],
                "from_line": segments[i - 1]["line"],
                "to_line": segments[i]["line"],
            }
        )
    transfer_count = len(transfer_stations)

    lines_involved = []
    for seg in segments:
        if seg["line"] not in lines_involved:
            lines_involved.append(seg["line"])

    try:
        fare = Sum_money(total_distance)
    except FareCalculationError:
        raise
    except Exception as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    query_info = dict(query or {})
    query_info.setdefault("start", station_names[0])
    query_info.setdefault("end", station_names[-1])
    if config is not None:
        query_info.setdefault("mode", config.mode)
        query_info.setdefault("max_transfers", config.max_transfers)
        query_info.setdefault("line_preference", list(config.preferred_lines or []))

    return {
        "query": query_info,
        "path": list(station_names),
        "distance": {
            "meters": total_distance,
            "kilometers": round(total_distance / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "transfer_stations": transfer_stations,
        "lines": lines_involved,
        "segments": segments,
    }


def format_distance(meters):
    """Show meters for short distances and kilometers (plus meters) for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def format_text_report(summary):
    """Render a path summary as console-friendly text."""
    query = summary["query"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {query.get('start')}    To: {query.get('end')}")
    mode = query.get("mode")
    out.append(f"Mode: {MODE_DESCRIPTIONS.get(mode, mode)}")
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Line preference: {', '.join(query['line_preference'])}")
    out.append("-" * 60)

    path = summary["path"]
    out.append(f"Stations ({len(path)}): " + " -> ".join(path))
    out.append("")
    out.append("Line segments:")
    for i, seg in enumerate(summary["segments"], 1):
        out.append(
            f"  {i}. [{seg['line']}] {seg['start']} -> {seg['end']} "
            f"({seg['stops']} stop(s))"
        )
    out.append("")
    out.append("Transfer stations:")
    if summary["transfer_stations"]:
        for t in summary["transfer_stations"]:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  None")
    out.append("")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Total distance: {format_distance(summary['distance']['meters'])}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json_report(summary):
    """Render a path summary as indented JSON."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def export_report(content, output_path, append=False):
    """Write report content to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_path, mode, encoding="utf-8") as fh:
        fh.write(content)
