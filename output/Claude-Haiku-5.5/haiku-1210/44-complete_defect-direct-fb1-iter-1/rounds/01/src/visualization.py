"""Path visualization, summary generation and report export."""
import json
import os


def format_distance(meters):
    """Format a distance: meters for short trips, kilometres for long trips."""
    meters = float(meters)
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def generate_summary(report):
    """Extract key figures from a route report.

    Returns:
        dict: total_distance_km, total_fare_yuan, transfer_count,
        estimated_time_min and station_count.
    """
    return {
        "total_distance_km": round(report["distance_m"] / 1000.0, 2),
        "total_fare_yuan": report["fare"],
        "transfer_count": report["transfer_count"],
        "estimated_time_min": round(report["estimated_time_min"], 1),
        "station_count": len(report["path"]),
    }


def render_station_list(path, transfers):
    """Return a numbered list of stations, marking transfer stations."""
    transfer_names = {t["station"] for t in transfers}
    lines = []
    for idx, name in enumerate(path, 1):
        marker = "  [transfer]" if name in transfer_names else ""
        lines.append(f"  {idx:>3}. {name}{marker}")
    return "\n".join(lines)


def build_text_report(report):
    """Build a console-formatted text report."""
    query = report["query"]
    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 56)
    out.append(f"From: {query['start']}")
    out.append(f"To:   {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Preferred lines: {', '.join(query['line_preference'])}")

    if not report.get("found"):
        out.append("-" * 56)
        out.append(report.get("message", "No route found"))
        return "\n".join(out)

    out.append("-" * 56)
    out.append(f"Station sequence ({len(report['path'])} stations):")
    out.append(render_station_list(report["path"], report["transfers"]))
    out.append("")
    out.append("Line segments:")
    for idx, seg in enumerate(report["segments"], 1):
        out.append(f"  {idx}. {seg['line']}: {seg['from']} -> {seg['to']} "
                   f"({seg['stops']} stops, {format_distance(seg['distance_m'])})")
    out.append("")
    out.append("Transfers:")
    if report["transfers"]:
        for transfer in report["transfers"]:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (direct trip)")
    out.append("")
    out.append(f"Lines involved: {', '.join(report['lines'])}")
    out.append(f"Total distance: {format_distance(report['distance_m'])}")
    out.append(f"Number of transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_min']:.1f} min")
    out.append("-" * 56)
    out.append(f"Fare: {report['fare']} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def build_json_report(report):
    """Build a JSON report for programmatic integration."""
    return json.dumps(report, ensure_ascii=False, indent=2)


def render_report(report, fmt="text"):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return build_json_report(report)
    if fmt == "text":
        return build_text_report(report)
    raise ValueError(f"Unsupported output format '{fmt}'")


def write_report_to_file(content, output_file):
    """Write rendered report content to a file (UTF-8, overwriting).

    Returns:
        str: Absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    path = os.path.abspath(output_file)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return path
