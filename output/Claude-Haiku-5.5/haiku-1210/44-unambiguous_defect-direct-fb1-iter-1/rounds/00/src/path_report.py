"""
Route query orchestration, path visualisation and report export.

- find_route():       runs a path query and builds a PathResult.
- PathResult:         holds all route information and renders it as text or dict.
- format_report():    renders a PathResult as "text" or "json".
- write_report():     writes rendered output to a file.
"""

import json
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time, FareCalculationError
from models import UnknownStationError
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


@dataclass
class SegmentInfo:
    """A run of consecutive edges travelled on the same line."""
    line: str
    start_station: str
    end_station: str
    distance_m: int = 0
    stations: list = field(default_factory=list)

    @property
    def stop_count(self):
        """Number of inter-station hops in this segment."""
        return len(self.stations) - 1


@dataclass
class TransferInfo:
    """A transfer point where the journey changes from one line to another."""
    station: str
    from_line: str
    to_line: str
    lines: list = field(default_factory=list)


@dataclass
class PathResult:
    """Complete result of a route query."""
    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float
    transfers: list
    segments: list
    lines: list

    @property
    def distance_km(self):
        """Total distance in kilometers, rounded to two decimals."""
        return round(self.distance_m / 1000.0, 2)

    def summary(self):
        """Key figures of the journey as a dictionary."""
        return {
            "total_distance_km": self.distance_km,
            "total_fare": self.fare,
            "transfer_count": self.transfer_count,
            "estimated_time_minutes": self.estimated_time_min,
        }

    def to_dict(self):
        """Return a JSON-serialisable representation of the result."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": list(self.preferred_lines),
            },
            "path": list(self.stations),
            "distance": {"meters": self.distance_m, "kilometers": self.distance_km},
            "fare": self.fare,
            "estimated_time_minutes": self.estimated_time_min,
            "transfer_count": self.transfer_count,
            "transfers": [
                {"station": t.station, "from_line": t.from_line,
                 "to_line": t.to_line, "lines": list(t.lines)}
                for t in self.transfers
            ],
            "lines": list(self.lines),
            "segments": [
                {"line": s.line, "start": s.start_station, "end": s.end_station,
                 "stations": list(s.stations), "distance_m": s.distance_m}
                for s in self.segments
            ],
            "summary": self.summary(),
        }

    def to_text(self):
        """Render the result as human-readable console text."""
        bar = "=" * 60
        out = [
            bar,
            f"Beijing Subway route: {self.start} -> {self.end}",
            f"Query mode: {MODE_LABELS.get(self.mode, self.mode)}",
        ]
        if self.max_transfers is not None:
            out.append(f"Max transfers: {self.max_transfers}")
        if self.preferred_lines:
            out.append("Line preference: " + ", ".join(self.preferred_lines))
        out.extend([
            bar,
            f"Fare: {self.fare} yuan",
            f"Total distance: {self.distance_m} m ({self.distance_km:.2f} km)",
            f"Transfers: {self.transfer_count}",
            f"Estimated time: {self.estimated_time_min:.1f} minutes",
            f"Lines involved: {', '.join(self.lines)}",
            "",
            "Route segments:",
        ])
        for idx, seg in enumerate(self.segments, 1):
            out.append(f"  {idx}. [{seg.line}] {seg.start_station} -> {seg.end_station} "
                       f"({seg.stop_count} stops, {seg.distance_m} m)")
        out.append("")
        out.append("Transfer stations:")
        if self.transfers:
            for t in self.transfers:
                out.append(f"  - {t.station}: {t.from_line} -> {t.to_line} "
                           f"(lines: {', '.join(t.lines)})")
        else:
            out.append("  None (direct journey)")
        out.append("")
        out.append("Station sequence:")
        for idx, name in enumerate(self.stations, 1):
            out.append(f"  {idx:>3}. {name}")
        out.append(bar)
        return "\n".join(out)


def _build_segments(names, edges):
    """Group consecutive edges by line into segments."""
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(SegmentInfo(
                line=edge.line,
                start_station=names[i],
                end_station=names[i + 1],
                distance_m=edge.weight,
                stations=[names[i], names[i + 1]],
            ))
        else:
            seg = segments[-1]
            seg.end_station = names[i + 1]
            seg.distance_m += edge.weight
            seg.stations.append(names[i + 1])
    return segments


def _build_transfers(network, names, edges):
    """Identify transfer stations and the lines involved at each."""
    transfers = []
    for i in range(1, len(edges)):
        from_line = edges[i - 1].line
        to_line = edges[i].line
        if from_line != to_line:
            station = names[i]
            lines = list(network.lines_of(station))
            for line in (from_line, to_line):
                if line not in lines:
                    lines.append(line)
            transfers.append(TransferInfo(station, from_line, to_line, lines))
    return transfers


def find_route(network, start_name, end_name, config=None):
    """
    Compute the route between two stations and gather all result details.

    Args:
        network: SubwayNetwork instance.
        start_name: Starting station name (user input is standardised).
        end_name: Ending station name (user input is standardised).
        config: PathfindingConfig; defaults to comprehensive mode.

    Returns:
        PathResult

    Raises:
        UnknownStationError: a station does not exist.
        ValueError: start and end are the same station.
        PathNotFoundError: no path satisfies the constraints.
        FareCalculationError: the fare could not be calculated.
    """
    config = config or PathfindingConfig()
    config.validate()

    start = network.resolve_name(start_name)
    if start is None:
        raise UnknownStationError(
            f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.resolve_name(end_name)
    if end is None:
        raise UnknownStationError(
            f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source_no = network.get_number(start)
    target_no = network.get_number(end)
    try:
        sp = ShortestPath(network.graph, source_no, config)
    except ValueError as exc:
        raise PathNotFoundError(f"path calculation failed: {exc}") from exc
    if not sp.has_path_to(target_no):
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' under the current constraints")

    numbers, edges = sp.path_with_edges(target_no)
    names = [network.get_name(n) for n in numbers]
    distance = sum(edge.weight for edge in edges)
    transfer_count = sp.get_transfer_count(target_no)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except FareCalculationError as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return PathResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
        transfers=_build_transfers(network, names, edges),
        segments=_build_segments(names, edges),
        lines=lines,
    )


def format_report(result, fmt="text"):
    """
    Render a PathResult.

    Args:
        result: PathResult instance.
        fmt: "text" for console text or "json" for structured JSON.

    Returns:
        str: the rendered report.

    Raises:
        ValueError: if the format is unsupported.
    """
    if fmt == "text":
        return result.to_text()
    if fmt == "json":
        return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
    raise ValueError(f"unsupported output format '{fmt}'")


def write_report(content, path, append=False):
    """
    Write rendered report content to a file (UTF-8).

    Args:
        content: Text to write.
        path: Destination file path.
        append: Append to the file instead of overwriting it.

    Raises:
        OSError: if the file cannot be written.
    """
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
