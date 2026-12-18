"""Path summary generation and report rendering (text, JSON, file export)."""

import json
import os
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class Segment:
    """A continuous ride on one line."""
    line: str
    start: str
    end: str
    stations: list = field(default_factory=list)
    distance_m: int = 0


@dataclass
class TransferInfo:
    """A line change at a transfer station."""
    station: str
    from_line: str
    to_line: str


@dataclass
class PathSummary:
    """Key information about a computed route."""
    origin: str
    destination: str
    mode: str
    stations: list
    segments: list
    transfers: list
    total_distance_m: int
    fare: int
    estimated_time_min: float

    @property
    def transfer_count(self):
        return len(self.transfers)

    @property
    def total_distance_km(self):
        return round(self.total_distance_m / 1000.0, 2)

    @property
    def lines(self):
        """Ordered list of unique line names involved in the route."""
        seen = []
        for segment in self.segments:
            if segment.line not in seen:
                seen.append(segment.line)
        return seen


def build_segments(station_names, edges):
    """Group consecutive edges on the same line into Segment objects."""
    segments = []
    for index, edge in enumerate(edges):
        start = station_names[index]
        end = station_names[index + 1]
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(line=edge.line, start=start, end=end,
                                    stations=[start, end], distance_m=edge.distance))
        else:
            segment = segments[-1]
            segment.end = end
            segment.stations.append(end)
            segment.distance_m += edge.distance
    return segments


def build_summary(network, station_numbers, edges, mode, transfer_count=None):
    """Create a PathSummary from the raw path result.

    Args:
        network: SubwayNetwork used for converting numbers to names.
        station_numbers: list of station numbers from source to target.
        edges: list of Edge objects between consecutive stations.
        mode: path query mode name.
        transfer_count: optional transfer count from the path search.

    Raises:
        ValueError / TypeError: if fare or time calculation fails.
    """
    names = [network.name_of(number) for number in station_numbers]
    segments = build_segments(names, edges)
    transfers = []
    for index in range(1, len(segments)):
        transfers.append(TransferInfo(station=segments[index].start,
                                      from_line=segments[index - 1].line,
                                      to_line=segments[index].line))
    total = int(sum(edge.distance for edge in edges))
    fare = Sum_money(total)
    count = len(transfers) if transfer_count is None else transfer_count
    estimated = calculate_estimated_time(total, count)
    return PathSummary(
        origin=names[0],
        destination=names[-1],
        mode=mode,
        stations=names,
        segments=segments,
        transfers=transfers,
        total_distance_m=total,
        fare=fare,
        estimated_time_min=estimated,
    )


def format_distance(meters):
    """Use meters for short distances and kilometres for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(summary):
    """Render the summary as console-formatted text."""
    lines = []
    lines.append("=" * 50)
    lines.append(f"Route: {summary.origin} -> {summary.destination}")
    lines.append(f"Mode: {summary.mode}")
    lines.append("-" * 50)
    lines.append(f"Stations ({len(summary.stations)}): " + " -> ".join(summary.stations))
    lines.append("Line segments:")
    for index, segment in enumerate(summary.segments, start=1):
        stops = len(segment.stations) - 1
        lines.append(f"  [{index}] {segment.line}: {segment.start} -> {segment.end} "
                     f"({stops} stops, {format_distance(segment.distance_m)})")
    if summary.transfers:
        lines.append(f"Transfers ({summary.transfer_count}):")
        for transfer in summary.transfers:
            lines.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("Transfers (0): no transfer required")
    lines.append("Lines involved: " + ", ".join(summary.lines))
    lines.append(f"Total distance: {format_distance(summary.total_distance_m)}")
    lines.append(f"Estimated time: {summary.estimated_time_min:.1f} min")
    lines.append(f"Fare: {summary.fare} yuan")
    lines.append("=" * 50)
    return "\n".join(lines)


def to_dict(summary):
    """Convert the summary to a JSON-serialisable dictionary."""
    return {
        "query": {
            "origin": summary.origin,
            "destination": summary.destination,
            "mode": summary.mode,
        },
        "path": list(summary.stations),
        "distance": {
            "meters": summary.total_distance_m,
            "kilometers": summary.total_distance_km,
        },
        "fare": summary.fare,
        "estimated_time_min": summary.estimated_time_min,
        "transfer_count": summary.transfer_count,
        "lines": summary.lines,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in summary.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start": s.start,
                "end": s.end,
                "distance_m": s.distance_m,
                "stations": list(s.stations),
            }
            for s in summary.segments
        ],
    }


def render_json(summary, indent=2):
    """Render the summary as a JSON string."""
    return json.dumps(to_dict(summary), ensure_ascii=False, indent=indent)


def export_to_file(content, path):
    """Append *content* as a new record to the file at *path*.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content.rstrip("\n") + "\n")


def export_result(summary, path, fmt):
    """Export one query result to *path*.

    Text format writes the console report; JSON format writes one compact
    JSON object per line (JSON Lines), so repeated queries stay parseable.
    """
    if fmt == "json":
        content = json.dumps(to_dict(summary), ensure_ascii=False)
    else:
        content = render_text(summary)
    export_to_file(content, path)
