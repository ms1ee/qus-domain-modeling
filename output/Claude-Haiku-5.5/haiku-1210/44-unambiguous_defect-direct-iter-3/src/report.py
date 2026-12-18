"""Path visualization and export: console text, JSON and file output."""

import json
import os

from route_planner import PathSummary


def format_distance(meters) -> str:
    """Show a distance in both meters and kilometers."""
    return f"{meters} m ({meters / 1000.0:.2f} km)"


def generate_summary_line(summary: PathSummary) -> str:
    """One-line automatically extracted summary of a trip."""
    return (
        f"{summary.start} -> {summary.end}: {summary.distance_km:.2f} km, "
        f"{summary.transfer_count} transfer(s), "
        f"about {summary.estimated_minutes:.1f} min, Fare: {summary.fare} yuan"
    )


def format_text(summary: PathSummary) -> str:
    """Render a human-readable console report."""
    preferred = ", ".join(summary.preferred_lines) if summary.preferred_lines else "none"
    max_transfers = "unlimited" if summary.max_transfers is None else str(summary.max_transfers)
    out = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"From: {summary.start}",
        f"To: {summary.end}",
        f"Mode: {summary.mode}",
        f"Max transfers: {max_transfers}",
        f"Line preference: {preferred}",
        "",
        f"Route ({len(summary.stations)} stations):",
        "  " + " -> ".join(summary.stations),
        "",
        "Line segments:",
    ]
    if not summary.segments:
        out.append("  (none)")
    for index, segment in enumerate(summary.segments, 1):
        out.append(
            f"  {index}. [{segment['line']}] {segment['start']} -> {segment['end']} | "
            f"{segment['station_count']} stations | {format_distance(segment['distance_m'])}"
        )
    out.append("")
    out.append("Transfer stations:")
    if not summary.transfers:
        out.append("  No transfer required")
    for transfer in summary.transfers:
        out.append(
            f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
        )
    out.append("")
    out.append(f"Lines involved: {', '.join(summary.lines) if summary.lines else 'none'}")
    out.append(f"Total distance: {format_distance(summary.distance_m)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_minutes:.1f} minutes")
    out.append(f"Fare: {summary.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_dict(summary: PathSummary) -> dict:
    """Build the structured (programmatic) representation of a trip."""
    return {
        "query": {
            "start": summary.start,
            "end": summary.end,
            "mode": summary.mode,
            "max_transfers": summary.max_transfers,
            "line_preference": list(summary.preferred_lines),
        },
        "path": list(summary.stations),
        "distance": {
            "meters": summary.distance_m,
            "kilometers": round(summary.distance_km, 2),
        },
        "fare": summary.fare,
        "estimated_time_minutes": summary.estimated_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": list(summary.transfers),
        "lines": list(summary.lines),
        "segments": list(summary.segments),
    }


def format_json(summary: PathSummary, indent=2) -> str:
    """Render the structured report as a JSON string."""
    return json.dumps(build_json_dict(summary), ensure_ascii=False, indent=indent)


def render_report(summary: PathSummary, output_format: str) -> str:
    """Render a report in the requested format ("text" or "json")."""
    if output_format == "json":
        return format_json(summary)
    return format_text(summary)


def render_for_file(summary: PathSummary, output_format: str) -> str:
    """Render a report for appending to a file.

    JSON reports are written compactly, one document per line (JSON Lines).
    """
    if output_format == "json":
        return format_json(summary, indent=None) + "\n"
    return format_text(summary) + "\n\n"


def export_report(content: str, file_path: str, append=False):
    """Write report content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(file_path, mode, encoding="utf-8") as handle:
        handle.write(content)
