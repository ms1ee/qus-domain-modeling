"""Path visualization and report export (console text and JSON)."""

import json
from typing import Any, Dict

from fare_calculator import CURRENCY
from pathfinding import PathResult


def build_report_data(query: Dict[str, Any], result: PathResult,
                      fare: int, estimated_minutes: float) -> Dict[str, Any]:
    """Assemble a structured, format-independent description of a query result."""
    return {
        "query": {
            "start": query.get("start"),
            "end": query.get("end"),
            "mode": query.get("mode"),
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference"),
        },
        "path": list(result.station_names),
        "distance_m": round(result.total_distance_m, 1),
        "distance_km": round(result.total_distance_km, 3),
        "fare": {"amount_yuan": fare, "currency": CURRENCY},
        "estimated_time_minutes": estimated_minutes,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg.line,
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "station_count": seg.station_count,
                "distance_m": round(seg.distance_m, 1),
            }
            for seg in result.segments
        ],
        "transfers": [
            {
                "station": t.station,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in result.transfers
        ],
    }


def format_text(data: Dict[str, Any]) -> str:
    """Render the report as console-formatted text."""
    query = data["query"]
    path = data["path"]
    segments = data["segments"]
    transfers = data["transfers"]
    max_transfers = query.get("max_transfers")
    preference = query.get("line_preference") or "none"

    out = []
    out.append("=" * 52)
    out.append("Beijing Subway Fare Report")
    out.append("=" * 52)
    out.append(f"From: {query.get('start')}")
    out.append(f"To: {query.get('end')}")
    out.append(f"Mode: {query.get('mode')}")
    out.append("Max transfers: "
               f"{'unlimited' if max_transfers is None else max_transfers}")
    out.append(f"Preferred line: {preference}")
    out.append("-" * 52)

    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    if segments:
        for index, seg in enumerate(segments, 1):
            out.append(
                f"  {index}. [{seg['line']}] {seg['start_station']} -> "
                f"{seg['end_station']} ({seg['station_count']} stations, "
                f"{seg['distance_m'] / 1000:.2f} km)")
    else:
        out.append("  (none - start and end are the same station)")
    out.append("")

    out.append("Transfers:")
    if transfers:
        for index, item in enumerate(transfers, 1):
            out.append(f"  {index}. at {item['station']}: "
                       f"{item['from_line']} -> {item['to_line']}")
    else:
        out.append("  No transfers")
    out.append("")

    out.append(f"Total distance: {data['distance_m']:.0f} m "
               f"({data['distance_km']:.2f} km)")
    out.append(f"Transfer count: {data['transfer_count']}")
    lines_text = ", ".join(data["lines"]) if data["lines"] else "none"
    out.append(f"Lines involved: {lines_text}")
    out.append(f"Estimated time: {data['estimated_time_minutes']:.1f} minutes")
    out.append(f"Fare: {data['fare']['amount_yuan']} yuan")
    out.append("=" * 52)
    return "\n".join(out)


def format_json(data: Dict[str, Any]) -> str:
    """Render the report as a JSON document for programmatic use."""
    return json.dumps(data, ensure_ascii=False, indent=2)
