"""Path summary generation and report rendering (console text and JSON)."""

import json
from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
VALID_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class PathSummary:
    """Key information extracted from a computed route.

    Attributes:
        start: Starting station name.
        end: Ending station name.
        mode: Query mode used.
        stations: Ordered list of station names from start to end.
        segments: List of dicts {"line": str, "stations": [str]} per line segment.
        transfers: List of dicts {"station", "from_line", "to_line"}.
        lines: Unique line names involved, in order of appearance.
        total_distance_m: Total distance in meters.
        total_distance_km: Total distance in kilometers.
        total_fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_minutes: Estimated travel time in minutes.
    """

    start: str
    end: str
    mode: str
    stations: list
    segments: list
    transfers: list
    lines: list
    total_distance_m: float
    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def build_summary(start, end, mode, station_names, edges):
    """Create a PathSummary from the station names and edges of a route.

    Args:
        start: Starting station name.
        end: Ending station name.
        mode: Query mode string.
        station_names: Station names along the route (start to end).
        edges: Edge objects along the route (one fewer than station_names).

    Raises:
        ValueError: If the station and edge sequences do not match.
    """
    if not station_names:
        raise ValueError("route must contain at least one station")
    if len(station_names) != len(edges) + 1:
        raise ValueError("station sequence does not match the route edges")

    segments = []
    transfers = []
    if edges:
        current = {"line": edges[0].line, "stations": [station_names[0], station_names[1]]}
        for index in range(1, len(edges)):
            previous_edge = edges[index - 1]
            edge = edges[index]
            if edge.line != previous_edge.line:
                segments.append(current)
                transfers.append({
                    "station": station_names[index],
                    "from_line": previous_edge.line,
                    "to_line": edge.line,
                })
                current = {"line": edge.line, "stations": [station_names[index]]}
            current["stations"].append(station_names[index + 1])
        segments.append(current)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    total_distance_m = float(sum(edge.distance for edge in edges))
    total_fare = Sum_money(total_distance_m)
    transfer_count = len(transfers)
    estimated_time = calculate_estimated_time(total_distance_m, transfer_count)

    return PathSummary(
        start=start,
        end=end,
        mode=mode,
        stations=list(station_names),
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_m=total_distance_m,
        total_distance_km=total_distance_m / 1000.0,
        total_fare=total_fare,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(summary):
    """Render a PathSummary as human-readable console text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Starting station : {summary.start}")
    out.append(f"Ending station   : {summary.end}")
    out.append(f"Query mode       : {summary.mode}")
    out.append(f"Total distance   : {format_distance(summary.total_distance_m)}")
    out.append(f"Transfers        : {summary.transfer_count}")
    out.append(f"Estimated time   : {summary.estimated_time_minutes:.1f} min")
    out.append(f"Lines involved   : {', '.join(summary.lines)}")
    out.append("")
    out.append("Route details:")
    for index, segment in enumerate(summary.segments, 1):
        out.append(f"  Segment {index} [{segment['line']}]: {' -> '.join(segment['stations'])}")
    out.append("")
    if summary.transfers:
        out.append("Transfer stations:")
        for transfer in summary.transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append("")
    out.append("Complete station sequence:")
    for index, name in enumerate(summary.stations, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append(f"Fare: {summary.total_fare} yuan")
    return "\n".join(out)


def summary_to_dict(summary):
    """Convert a PathSummary into a JSON-serializable dictionary."""
    return {
        "query": {
            "start": summary.start,
            "end": summary.end,
            "mode": summary.mode,
        },
        "path": {
            "stations": summary.stations,
            "segments": summary.segments,
        },
        "distance": {
            "meters": round(summary.total_distance_m, 2),
            "kilometers": round(summary.total_distance_km, 3),
        },
        "fare_yuan": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "transfers": summary.transfers,
        "lines": summary.lines,
    }


def render_report(summary, fmt=FORMAT_TEXT):
    """Render a summary in the requested format ("text" or "json").

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return render_text(summary)
    if fmt == FORMAT_JSON:
        return json.dumps(summary_to_dict(summary), ensure_ascii=False, indent=2)
    raise ValueError(f"unsupported output format {fmt!r}; expected one of {VALID_FORMATS}")
