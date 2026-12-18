"""Path visualization and report export (console text and JSON)."""

import json
import os


def format_distance(meters):
    """Format a distance showing both meters and kilometers.

    Short distances (< 1 km) lead with meters; longer ones lead with kilometers.
    """
    meters = float(meters)
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(result):
    """Render a query result as a console-formatted text report."""
    query = result["query"]
    separator = "=" * 60
    out = [
        separator,
        "Beijing Subway Fare Query",
        separator,
        f"Query time     : {query['timestamp']}",
        f"From           : {query['start']}",
        f"To             : {query['end']}",
        f"Mode           : {query['mode']}",
    ]
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers  : {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Line preference: {', '.join(query['line_preference'])}")

    out.append("")
    out.append(f"Station sequence ({len(result['path'])} stations):")
    for position, name in enumerate(result["path"], start=1):
        out.append(f"  {position:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for segment in result["segments"]:
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['station_hops']} hops, {format_distance(segment['distance_m'])})"
        )

    out.append("")
    out.append(f"Transfers: {result['transfer_count']}")
    if result["transfers"]:
        for transfer in result["transfers"]:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (direct trip)")
    out.append(f"Lines involved: {', '.join(result['lines'])}")

    out.append("")
    out.append(f"Total distance : {format_distance(result['distance']['meters'])}")
    out.append(f"Estimated time : {result['estimated_time_minutes']:.1f} minutes")
    out.append(f"Fare: {result['fare_yuan']} yuan")
    out.append(separator)
    return "\n".join(out)


def render_json(result):
    """Render a query result as indented JSON."""
    return json.dumps(result, ensure_ascii=False, indent=2)


def render(result, fmt="text"):
    """Render a result in the requested format ('text' or 'json')."""
    if fmt == "json":
        return render_json(result)
    if fmt == "text":
        return render_text(result)
    raise ValueError(f"Unsupported output format '{fmt}'")


def export_to_file(content, path):
    """Write rendered content to ``path`` (UTF-8) and return the absolute path."""
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return absolute
