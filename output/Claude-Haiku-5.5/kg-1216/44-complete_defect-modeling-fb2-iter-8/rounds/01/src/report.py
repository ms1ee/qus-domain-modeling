"""Path visualization, summary generation and report export."""

import json
from typing import Dict, List

from fare_calculator import calculate_estimated_time
from models import LineSegment, Path, Query, Transfer
from models import Edge, Graph


def format_distance(meters: float) -> str:
    """Format a distance in meters for display, using meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_path(graph: Graph, nodes: List[int], edges: List[Edge]) -> Path:
    """Assemble a Path record (names, distance, transfers, segments, time) from search results."""
    names = [graph.station_name(n) for n in nodes]
    total = float(sum(edge.distance for edge in edges))

    transfers: List[Transfer] = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            station = names[i + 1]
            transfers.append(Transfer(
                transfer_station_name=station,
                from_line=edges[i].line,
                to_line=edges[i + 1].line,
                station_lines=list(graph.station_lines.get(station, [])),
            ))

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    segments: List[LineSegment] = []
    if edges:
        start = 0
        for i in range(1, len(edges) + 1):
            if i == len(edges) or edges[i].line != edges[start].line:
                segments.append(LineSegment(
                    line=edges[start].line,
                    start_station=names[start],
                    end_station=names[i],
                    station_count=i - start + 1,
                ))
                start = i

    transfer_count = len(transfers)
    time_minutes = calculate_estimated_time(total, transfer_count)
    return Path(
        stations=names,
        total_distance_meters=total,
        transfer_count=transfer_count,
        estimated_time_minutes=time_minutes,
        transfers=transfers,
        lines=lines,
        segments=segments,
    )


def build_summary(path: Path, fare: int) -> Dict:
    """Extract key figures: distance in km, total fare, transfers and estimated time."""
    return {
        "total_distance_km": round(path.total_distance_meters / 1000.0, 3),
        "total_fare": fare,
        "transfer_count": path.transfer_count,
        "estimated_time_minutes": round(path.estimated_time_minutes, 1),
    }


def render_text(query: Query, path: Path, fare: int) -> str:
    """Render a console-friendly text report with station sequence, segments, transfers and fare."""
    max_t = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    pref = query.line_preference or "none"
    out = [
        f"Route: {query.start_station} -> {query.end_station}",
        f"Mode: {query.mode} | Max transfers: {max_t} | Line preference: {pref}",
        "",
        f"Station sequence ({len(path.stations)} stations):",
    ]
    for index, name in enumerate(path.stations, 1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for seg in path.segments:
        out.append(f"  {seg.line}: {seg.start_station} -> {seg.end_station} ({seg.station_count} stations)")

    out.append("")
    if path.transfers:
        out.append("Transfer stations:")
        for t in path.transfers:
            out.append(f"  {t.transfer_station_name}: {t.from_line} -> {t.to_line} "
                       f"(station lines: {', '.join(t.station_lines)})")
    else:
        out.append("Transfer stations: none")

    out.append("")
    out.append(f"Number of transfers: {path.transfer_count}")
    out.append(f"Lines involved: {', '.join(path.lines)}")
    out.append(f"Total distance: {format_distance(path.total_distance_meters)}")
    out.append(f"Estimated time: {path.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {fare} yuan")
    return "\n".join(out)


def render_json(query: Query, path: Path, fare: int) -> str:
    """Render the query result as a structured JSON document for programmatic use."""
    data = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": path.stations,
        "distance_meters": round(path.total_distance_meters, 1),
        "distance_km": round(path.total_distance_meters / 1000.0, 3),
        "fare": fare,
        "fare_unit": "yuan",
        "estimated_time_minutes": round(path.estimated_time_minutes, 1),
        "transfer_count": path.transfer_count,
        "lines": path.lines,
        "transfers": [
            {
                "station": t.transfer_station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
                "station_lines": t.station_lines,
            }
            for t in path.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start_station": s.start_station,
                "end_station": s.end_station,
                "station_count": s.station_count,
            }
            for s in path.segments
        ],
        "summary": build_summary(path, fare),
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def write_output(file_path: str, content: str, append: bool = True) -> None:
    """Write report content to a file (UTF-8), appending by default."""
    mode = "a" if append else "w"
    with open(file_path, mode, encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
