"""Report generation: summary extraction, console text and JSON output."""

import json


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers (with meters)."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract key figures from a route result."""
    return {
        "total_distance_km": round(result["distance_m"] / 1000.0, 2),
        "total_fare": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def build_report(result):
    """Return the route result with an added 'summary' section."""
    report = dict(result)
    report["summary"] = build_summary(result)
    return report


def render_text(report):
    """Render a route report as human-readable console text."""
    query = report["query"]
    path = report["path"]
    separator = "=" * 60
    out = [separator, f"Route: {query['start']} -> {query['end']}", f"Mode: {query['mode']}"]
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Line preference: {', '.join(query['line_preference'])}")

    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Route segments:")
    for segment in report["segments"]:
        stops = len(segment["stations"]) - 1
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({stops} stops, {format_distance(segment['distance'])})"
        )

    out.append("")
    if report["transfers"]:
        out.append("Transfers:")
        for transfer in report["transfers"]:
            out.append(
                f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("Transfers: none")
    out.append(f"Lines involved: {', '.join(report['lines'])}")

    summary = report["summary"]
    out.append("")
    out.append(f"Total distance: {format_distance(report['distance_m'])}")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {report['fare']} yuan")
    out.append(separator)
    return "\n".join(out)


def render_json(report, compact=False):
    """Render a route report as JSON. ``compact`` produces a single line."""
    if compact:
        return json.dumps(report, ensure_ascii=False)
    return json.dumps(report, ensure_ascii=False, indent=2)


def write_report(content, path):
    """Append report content to a file (creating it when needed)."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
