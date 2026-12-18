"""Path visualization, summary generation and report export."""

import json
import os
from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, SubwayNetwork
from pathfinding import PathfindingConfig


@dataclass
class PathSegment:
    """A contiguous ride on one line."""

    line_name: str
    start_station: str
    end_station: str
    distance: float
    hop_count: int


@dataclass
class TransferInfo:
    """A transfer point between two consecutive segments."""

    station: str
    from_line: str
    to_line: str
    lines: List[str] = field(default_factory=list)


@dataclass
class RouteResult:
    """Complete answer to a route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    stations: List[str]
    segments: List[PathSegment]
    transfers: List[TransferInfo]
    total_distance: float
    fare: int
    estimated_time: float
    lines_involved: List[str]

    @property
    def transfer_count(self) -> int:
        """Number of transfers on the route."""
        return len(self.transfers)

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance / 1000.0


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time: float


def build_segments(stations: List[str], edges: List[Edge]) -> List[PathSegment]:
    """Group consecutive edges on the same line into path segments."""
    segments: List[PathSegment] = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(len(edges)):
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edges[i].line:
            distance = sum(edge.weight for edge in edges[start_idx:i + 1])
            segments.append(PathSegment(
                line_name=edges[i].line,
                start_station=stations[start_idx],
                end_station=stations[i + 1],
                distance=distance,
                hop_count=i + 1 - start_idx,
            ))
            start_idx = i + 1
    return segments


def build_route_result(network: SubwayNetwork, config: PathfindingConfig,
                       stations: List[str], edges: List[Edge]) -> RouteResult:
    """Assemble a ``RouteResult`` with segments, transfers, fare and time.

    Raises:
        ValueError: If the fare or time calculation receives invalid input.
    """
    if not stations:
        raise ValueError("Route has no stations")
    segments = build_segments(stations, edges)

    transfers: List[TransferInfo] = []
    for i in range(len(segments) - 1):
        station = segments[i].end_station
        transfers.append(TransferInfo(
            station=station,
            from_line=segments[i].line_name,
            to_line=segments[i + 1].line_name,
            lines=network.lines_of(station),
        ))

    total = float(sum(edge.weight for edge in edges))
    fare = Sum_money(total)
    estimated = calculate_estimated_time(total, len(transfers))

    lines_involved: List[str] = []
    for segment in segments:
        if segment.line_name not in lines_involved:
            lines_involved.append(segment.line_name)

    return RouteResult(
        start_station=stations[0],
        end_station=stations[-1],
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=list(stations),
        segments=segments,
        transfers=transfers,
        total_distance=total,
        fare=fare,
        estimated_time=estimated,
        lines_involved=lines_involved,
    )


def summarize(result: RouteResult) -> PathSummary:
    """Extract the key summary figures from a route result."""
    return PathSummary(
        total_distance_km=round(result.total_distance_km, 3),
        total_fare=result.fare,
        transfer_count=result.transfer_count,
        estimated_time=result.estimated_time,
    )


def format_distance(meters: float) -> str:
    """Meters for short distances (< 1 km), kilometers plus meters otherwise."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(result: RouteResult) -> str:
    """Render the route as console-friendly text."""
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    pref_text = ", ".join(result.line_preference) if result.line_preference else "none"
    lines = [
        "=" * 50,
        f"Query          : {result.start_station} -> {result.end_station}",
        f"Mode           : {result.mode}",
        f"Max transfers  : {max_text}",
        f"Line preference: {pref_text}",
        "-" * 50,
        f"Route ({len(result.stations)} stations):",
    ]
    for index, name in enumerate(result.stations, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("Segments:")
    for index, seg in enumerate(result.segments, start=1):
        lines.append(f"  {index}. [{seg.line_name}] {seg.start_station} -> {seg.end_station} "
                     f"({seg.hop_count} stops, {format_distance(seg.distance)})")

    lines.append(f"Transfers ({result.transfer_count}):")
    if not result.transfers:
        lines.append("  None (no transfer required)")
    for transfer in result.transfers:
        lines.append(f"  - At {transfer.station}: {transfer.from_line} -> {transfer.to_line} "
                     f"(lines at station: {', '.join(transfer.lines)})")

    lines.extend([
        "-" * 50,
        f"Total distance : {format_distance(result.total_distance)}",
        f"Transfers      : {result.transfer_count}",
        f"Estimated time : {result.estimated_time:.1f} min",
        f"Lines involved : {', '.join(result.lines_involved)}",
        f"Fare: {result.fare} yuan",
        "=" * 50,
    ])
    return "\n".join(lines)


def format_json(result: RouteResult) -> str:
    """Render the route as a JSON document for programmatic use."""
    payload = {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": result.stations,
        "distance_m": round(result.total_distance, 1),
        "distance_km": round(result.total_distance_km, 3),
        "fare": {"amount": result.fare, "currency": "yuan"},
        "estimated_time_min": result.estimated_time,
        "transfer_count": result.transfer_count,
        "lines": result.lines_involved,
        "segments": [
            {
                "line": seg.line_name,
                "start": seg.start_station,
                "end": seg.end_station,
                "distance_m": round(seg.distance, 1),
                "stops": seg.hop_count,
            }
            for seg in result.segments
        ],
        "transfers": [
            {
                "station": t.station,
                "from_line": t.from_line,
                "to_line": t.to_line,
                "lines": t.lines,
            }
            for t in result.transfers
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_report(content: str, output_file: str) -> None:
    """Append a rendered report to ``output_file``, creating directories as needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
