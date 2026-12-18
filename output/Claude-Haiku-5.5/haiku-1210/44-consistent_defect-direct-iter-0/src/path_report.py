"""Path visualisation, summary generation and report export.

The station sequence is presented from the end station back to the start
station (backtracking order), as produced by the path search.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathResult


class RouteSegment:
    """A run of consecutive stations served by the same line."""

    def __init__(self, line, start, end, station_count, distance_m):
        self.line = line
        self.start = start
        self.end = end
        self.station_count = station_count
        self.distance_m = distance_m

    def to_dict(self):
        return {
            "line": self.line,
            "from": self.start,
            "to": self.end,
            "station_count": self.station_count,
            "distance_m": self.distance_m,
        }


class PathSummary:
    """Key information extracted from a computed route."""

    def __init__(self, start, end, mode, station_names, distance_m, fare,
                 transfer_count, estimated_minutes, lines, transfer_stations,
                 segments):
        self.start = start
        self.end = end
        self.mode = mode
        self.station_names = station_names
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_minutes = estimated_minutes
        self.lines = lines
        self.transfer_stations = transfer_stations
        self.segments = segments


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def build_summary(network, route, start_name, end_name, mode):
    """Build a ``PathSummary`` from a ``PathResult``.

    Args:
        network: the ``SubwayNetwork`` used for name lookups.
        route: the ``PathResult`` returned by ``compute_route``.
        start_name: official start station name.
        end_name: official end station name.
        mode: optimisation mode used for the query.

    Returns:
        PathSummary
    """
    forward_stations = [network.name_of(n) for n in reversed(route.station_numbers)]
    forward_edges = list(reversed(route.edges))

    segments = []
    transfer_stations = []
    if forward_edges:
        seg_begin = 0
        for i in range(1, len(forward_edges) + 1):
            boundary = (i == len(forward_edges)
                        or forward_edges[i].line != forward_edges[seg_begin].line)
            if boundary:
                chunk = forward_edges[seg_begin:i]
                seg = RouteSegment(
                    line=chunk[0].line,
                    start=forward_stations[seg_begin],
                    end=forward_stations[i],
                    station_count=len(chunk) + 1,
                    distance_m=sum(e.distance for e in chunk),
                )
                if segments:
                    transfer_stations.append({
                        "station": seg.start,
                        "from_line": segments[-1].line,
                        "to_line": seg.line,
                    })
                segments.append(seg)
                seg_begin = i

    lines = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    distance_m = int(round(route.distance))
    transfers = route.transfer_count
    return PathSummary(
        start=start_name,
        end=end_name,
        mode=mode,
        station_names=[network.name_of(n) for n in route.station_numbers],
        distance_m=distance_m,
        fare=Sum_money(distance_m),
        transfer_count=transfers,
        estimated_minutes=round(calculate_estimated_time(distance_m, transfers), 1),
        lines=lines,
        transfer_stations=transfer_stations,
        segments=segments,
    )


def format_text(summary):
    """Render a summary as console-formatted text."""
    rule = "=" * 56
    out = [rule, "Beijing Subway Fare Report", rule]
    out.append(f"Start station : {summary.start}")
    out.append(f"End station   : {summary.end}")
    out.append(f"Optimisation  : {summary.mode}")
    out.append("")
    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(summary.station_names))
    out.append("")
    out.append("Route segments (start -> end):")
    for index, seg in enumerate(summary.segments, 1):
        out.append(f"  {index}. [{seg.line}] {seg.start} -> {seg.end} "
                   f"({seg.station_count} stations, {seg.distance_m} m)")
    out.append("")
    out.append(f"Total distance : {format_distance(summary.distance_m)}")
    out.append(f"Transfers      : {summary.transfer_count}")
    out.append(f"Lines involved : {', '.join(summary.lines) if summary.lines else 'none'}")
    out.append("Transfer stations:")
    if summary.transfer_stations:
        for item in summary.transfer_stations:
            out.append(f"  - {item['station']}: {item['from_line']} -> {item['to_line']}")
    else:
        out.append("  (none)")
    out.append(f"Estimated time : {summary.estimated_minutes} min")
    out.append("")
    out.append(f"Fare: {summary.fare} yuan")
    out.append(rule)
    return "\n".join(out)


def to_dict(summary):
    """Convert a summary into a JSON-serialisable dictionary."""
    return {
        "query": {
            "start": summary.start,
            "end": summary.end,
            "mode": summary.mode,
        },
        "path": list(summary.station_names),
        "distance_m": summary.distance_m,
        "distance_km": round(summary.distance_m / 1000, 2),
        "fare": summary.fare,
        "estimated_time_min": summary.estimated_minutes,
        "transfer_count": summary.transfer_count,
        "transfer_stations": list(summary.transfer_stations),
        "lines": list(summary.lines),
        "segments": [seg.to_dict() for seg in summary.segments],
    }


def to_json_text(summary):
    """Render a summary as an indented JSON string."""
    return json.dumps(to_dict(summary), ensure_ascii=False, indent=2)


def export_report(text, file_path):
    """Append a rendered report to ``file_path`` (UTF-8).

    Raises:
        OSError: if the file cannot be written.
    """
    with open(file_path, "a", encoding="utf-8") as handle:
        handle.write(text)
        handle.write("\n")
