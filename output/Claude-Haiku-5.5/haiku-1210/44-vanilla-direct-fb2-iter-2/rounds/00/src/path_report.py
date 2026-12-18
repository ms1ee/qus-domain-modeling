"""Path summary generation and report formatting (console text, JSON, file export)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class TransferInfo:
    """A transfer point on the route."""

    station: str
    from_line: str
    to_line: str
    station_lines: list = field(default_factory=list)


@dataclass
class PathSummary:
    """All information extracted from one route query."""

    origin: str
    destination: str
    mode: str
    max_transfers: object
    preferred_lines: list
    stations: list
    segments: list  # list of (line name, [station names]) tuples
    transfers: list
    total_distance_m: int
    fare: int
    transfer_count: int
    estimated_minutes: float

    @property
    def total_distance_km(self):
        return self.total_distance_m / 1000.0

    @property
    def lines(self):
        """Unique line names in the order they are ridden."""
        result = []
        for line, _ in self.segments:
            if line not in result:
                result.append(line)
        return result


def build_summary(network, origin, destination, config=None):
    """Compute the route between two station names and assemble a PathSummary.

    Raises:
        ValueError: if the stations are identical or unknown.
        PathNotFoundError: if no path satisfies the constraints.
    """
    if origin == destination:
        raise ValueError("Starting station cannot be the same as the ending station")
    config = config if config is not None else PathfindingConfig()

    src = network.number_of(origin)
    dst = network.number_of(destination)
    sp = ShortestPath(network.graph, src, config)
    numbers, edges = sp.path_with_edges(dst)
    if not numbers:
        raise PathNotFoundError(
            f"No path found from '{origin}' to '{destination}' under the current settings"
        )

    names = [network.name_of(n) for n in numbers]
    total_distance = sum(edge.distance for edge in edges)

    segments = []
    transfers = []
    current_line = edges[0].line
    current_stations = [names[0]]
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append((current_line, current_stations))
            transfers.append(
                TransferInfo(
                    station=names[i],
                    from_line=current_line,
                    to_line=edge.line,
                    station_lines=network.lines_of(names[i]),
                )
            )
            current_line = edge.line
            current_stations = [names[i]]
        current_stations.append(names[i + 1])
    segments.append((current_line, current_stations))

    transfer_count = len(transfers)
    return PathSummary(
        origin=origin,
        destination=destination,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        segments=segments,
        transfers=transfers,
        total_distance_m=total_distance,
        fare=Sum_money(total_distance),
        transfer_count=transfer_count,
        estimated_minutes=calculate_estimated_time(total_distance, transfer_count),
    )


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def format_text(summary):
    """Render a PathSummary as a human-readable console report."""
    bar = "=" * 60
    out = [
        bar,
        "Beijing Subway Route Report",
        bar,
        f"Starting station : {summary.origin}",
        f"Ending station   : {summary.destination}",
        f"Query mode       : {summary.mode}",
    ]
    if summary.max_transfers is not None:
        out.append(f"Max transfers    : {summary.max_transfers}")
    if summary.preferred_lines:
        out.append(f"Line preference  : {', '.join(summary.preferred_lines)}")
    out.append("")
    out.append(f"Station sequence ({len(summary.stations)} stations):")
    for index, name in enumerate(summary.stations, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for index, (line, stations) in enumerate(summary.segments, 1):
        out.append(
            f"  [{index}] {line}: {stations[0]} -> {stations[-1]} ({len(stations) - 1} stop(s))"
        )
    out.append("")
    if summary.transfers:
        out.append(f"Transfer stations ({len(summary.transfers)}):")
        for t in summary.transfers:
            out.append(
                f"  - {t.station}: {t.from_line} -> {t.to_line} "
                f"(lines at station: {', '.join(t.station_lines)})"
            )
    else:
        out.append("Transfer stations: none")
    out.append("")
    out.append(f"Lines involved   : {', '.join(summary.lines)}")
    out.append(f"Total distance   : {format_distance(summary.total_distance_m)}")
    out.append(f"Transfer count   : {summary.transfer_count}")
    out.append(f"Estimated time   : {summary.estimated_minutes:.1f} min")
    out.append(f"Fare: {summary.fare} yuan")
    out.append(bar)
    return "\n".join(out)


def to_dict(summary):
    """Build the structured (JSON-serializable) representation of a summary."""
    return {
        "query": {
            "origin": summary.origin,
            "destination": summary.destination,
            "mode": summary.mode,
            "max_transfers": summary.max_transfers,
            "line_preference": summary.preferred_lines,
        },
        "path": summary.stations,
        "segments": [{"line": line, "stations": stations} for line, stations in summary.segments],
        "distance": {
            "meters": summary.total_distance_m,
            "kilometers": round(summary.total_distance_km, 3),
        },
        "fare": summary.fare,
        "estimated_time_minutes": summary.estimated_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": [
            {
                "station": t.station,
                "from_line": t.from_line,
                "to_line": t.to_line,
                "station_lines": t.station_lines,
            }
            for t in summary.transfers
        ],
        "lines": summary.lines,
    }


def format_json(summary, indent=2):
    """Render a PathSummary as a JSON string."""
    return json.dumps(to_dict(summary), ensure_ascii=False, indent=indent)


def export_report(summary, path, fmt=FORMAT_TEXT, append=True):
    """Write a report to ``path``.

    Text reports are written as-is. JSON reports are written as one compact
    JSON object per line (JSON Lines), so repeated queries stay parseable.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}'")
    content = format_text(summary) if fmt == FORMAT_TEXT else format_json(summary, indent=None)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content + "\n\n" if fmt == FORMAT_TEXT else content + "\n")
