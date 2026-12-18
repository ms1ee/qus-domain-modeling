"""Path visualization, summary generation and report export."""

import json

from errors import FareCalculationError
from fare_calculator import METERS_PER_KM, Sum_money, calculate_estimated_time


class PathSummary:
    """Key information extracted from a computed route.

    Attributes:
        start, end: Official station names of the query.
        mode: Query mode used.
        max_transfers: Transfer limit used (or None).
        preferred_lines: Preferred lines used (list).
        stations: Ordered list of station names from start to end.
        segments: List of dicts describing continuous same-line sections.
        transfers: List of dicts describing transfer stations.
        lines: Lines involved, in order of first appearance.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        estimated_time_min: Estimated travel time in minutes.
    """

    def __init__(self, start, end, mode, max_transfers, preferred_lines, stations,
                 segments, transfers, lines, distance_m, fare, estimated_time_min):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)
        self.stations = list(stations)
        self.segments = list(segments)
        self.transfers = list(transfers)
        self.lines = list(lines)
        self.distance_m = distance_m
        self.fare = fare
        self.estimated_time_min = estimated_time_min

    @property
    def distance_km(self):
        """Total distance in kilometers."""
        return self.distance_m / METERS_PER_KM

    @property
    def transfer_count(self):
        """Number of transfers required."""
        return len(self.transfers)

    def to_dict(self):
        """Return a JSON-serializable dictionary describing the result."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.preferred_lines,
            },
            "path": {
                "station_count": len(self.stations),
                "stations": self.stations,
                "segments": self.segments,
            },
            "distance": {
                "meters": round(self.distance_m, 1),
                "kilometers": round(self.distance_km, 3),
            },
            "fare": self.fare,
            "estimated_time_minutes": round(self.estimated_time_min, 1),
            "transfer_count": self.transfer_count,
            "transfers": self.transfers,
            "lines_involved": self.lines,
        }


def _build_segments(names, edges):
    """Group consecutive edges of the same line into segments."""
    segments = []
    current = None
    for index, edge in enumerate(edges):
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": names[index],
                "to": names[index + 1],
                "stations": [names[index], names[index + 1]],
                "distance_m": 0.0,
            }
            segments.append(current)
        else:
            current["to"] = names[index + 1]
            current["stations"].append(names[index + 1])
        current["distance_m"] += edge.weight
    return segments


def _build_transfers(names, edges):
    """Identify transfer stations where the travelled line changes."""
    transfers = []
    for index in range(1, len(edges)):
        previous = edges[index - 1]
        following = edges[index]
        if previous.line != following.line:
            transfers.append({
                "station": names[index],
                "from_line": previous.line,
                "to_line": following.line,
            })
    return transfers


def build_path_summary(start, end, config, station_names, edges):
    """Create a PathSummary from a computed route.

    Args:
        start, end: Official station names.
        config: PathfindingConfig used for the query.
        station_names: Ordered station names along the route.
        edges: Edge objects traversed between consecutive stations.

    Raises:
        FareCalculationError: If the fare or time estimation fails.
    """
    if len(station_names) != len(edges) + 1:
        raise ValueError("station sequence and edge sequence do not match")
    distance_m = float(sum(edge.weight for edge in edges))
    segments = _build_segments(station_names, edges)
    transfers = _build_transfers(station_names, edges)
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    try:
        fare = Sum_money(distance_m)
        estimated = calculate_estimated_time(distance_m, len(transfers))
    except FareCalculationError as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc
    return PathSummary(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=config.preferred_lines,
        stations=station_names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance_m,
        fare=fare,
        estimated_time_min=estimated,
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < METERS_PER_KM:
        return f"{meters:.0f} m"
    return f"{meters / METERS_PER_KM:.2f} km ({meters:.0f} m)"


def format_text(summary):
    """Render a PathSummary as console-friendly text."""
    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 56)
    out.append(f"Starting station : {summary.start}")
    out.append(f"Ending station   : {summary.end}")
    out.append(f"Query mode       : {summary.mode}")
    if summary.max_transfers is not None:
        out.append(f"Max transfers    : {summary.max_transfers}")
    if summary.preferred_lines:
        out.append(f"Line preference  : {', '.join(summary.preferred_lines)}")
    out.append("")

    out.append(f"Route ({len(summary.stations)} stations):")
    for index, name in enumerate(summary.stations, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(summary.segments, 1):
        out.append(f"  {index}. [{segment['line']}] {segment['from']} -> {segment['to']} "
                   f"({len(segment['stations'])} stations, "
                   f"{format_distance(segment['distance_m'])})")
    out.append("")

    out.append(f"Transfers ({summary.transfer_count}):")
    if summary.transfers:
        for transfer in summary.transfers:
            out.append(f"  - at {transfer['station']}: "
                       f"{transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (direct route)")
    out.append("")

    out.append(f"Total distance : {format_distance(summary.distance_m)}")
    out.append(f"Fare: {summary.fare} yuan")
    out.append(f"Estimated time : {summary.estimated_time_min:.1f} minutes")
    out.append(f"Lines involved : {', '.join(summary.lines) if summary.lines else 'None'}")
    return "\n".join(out)


def format_json(summary):
    """Render a PathSummary as a JSON document."""
    return json.dumps(summary.to_dict(), ensure_ascii=False, indent=2)
