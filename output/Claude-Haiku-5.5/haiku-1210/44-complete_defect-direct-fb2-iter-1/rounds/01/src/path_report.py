"""Path visualization, summaries and multi-format export."""

import json
import os

from route_planner import RouteResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SEPARATOR = "-" * 60


def format_distance(distance_m) -> str:
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def format_fare(fare) -> str:
    """Format the fare as 'Fare: X yuan'."""
    return f"Fare: {fare} yuan"


def build_summary(result: RouteResult) -> dict:
    """Extract key figures from a route result."""
    return {
        "total_distance_km": round(result.distance_m / 1000, 2),
        "fare": result.fare,
        "transfers": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_minutes, 1),
    }


def result_to_dict(result: RouteResult) -> dict:
    """Convert a route result into a JSON-serializable dictionary."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": list(result.stations),
        "distance": {
            "meters": result.distance_m,
            "kilometers": summary["total_distance_km"],
        },
        "fare": result.fare,
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "stop_count": seg.stop_count,
                "distance_m": seg.distance_m,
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


def render_text(result: RouteResult) -> str:
    """Render a route result as human-readable console text."""
    summary = build_summary(result)
    out = []
    out.append(f"Query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {result.line_preference}")
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for index, seg in enumerate(result.segments, start=1):
        out.append(
            f"  {index}. [{seg.line}] {seg.start} -> {seg.end} "
            f"({seg.stop_count} stations, {format_distance(seg.distance_m)})")
    out.append("")

    if result.transfers:
        out.append(f"Transfer stations ({len(result.transfers)}):")
        for t in result.transfers:
            out.append(f"  - {t.station}: {t.from_line} -> {t.to_line}")
    else:
        out.append("Transfer stations: none")
    out.append("Lines involved: " + ", ".join(result.lines))
    out.append("")

    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Total distance (km): {summary['total_distance_km']:.2f}")
    out.append(f"Transfers: {summary['transfers']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} min")
    out.append(format_fare(result.fare))
    return "\n".join(out)


def render_single(result: RouteResult, fmt: str) -> str:
    """Render one result for the console in the requested format."""
    if fmt == FORMAT_JSON:
        return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)
    return render_text(result)


def render_results(results, fmt: str) -> str:
    """Render a list of results as a single document (used for file export)."""
    if fmt == FORMAT_JSON:
        return json.dumps([result_to_dict(r) for r in results], ensure_ascii=False, indent=2)
    return ("\n" + SEPARATOR + "\n").join(render_text(r) for r in results)


def export_results(results, path, fmt: str) -> None:
    """Write the rendered results to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    content = render_results(results, fmt)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
