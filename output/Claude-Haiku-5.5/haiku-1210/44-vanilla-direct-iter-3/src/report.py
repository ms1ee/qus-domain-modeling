"""Rendering and exporting of route query results (console text and JSON)."""
import json
import os

from route_service import RouteResult  # noqa: F401  (documented type)

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)

_RULE = "=" * 60


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones.

    Both units are shown; the leading unit depends on the magnitude.
    """
    if meters < 1000:
        return "%.0f m (%.2f km)" % (meters, meters / 1000.0)
    return "%.2f km (%.0f m)" % (meters / 1000.0, meters)


def render_text(result):
    """Return a console-formatted report for one route result."""
    out = []
    add = out.append

    add(_RULE)
    add(" Beijing Subway Fare Query")
    add(_RULE)
    add("Start station  : %s" % result.start)
    add("End station    : %s" % result.end)
    add("Query mode     : %s" % result.mode)
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    add("Max transfers  : %s" % max_text)
    pref_text = ", ".join(result.line_preference) or "none"
    add("Line preference: %s" % pref_text)
    add("")

    add("Station sequence (%d stations):" % len(result.stations))
    for index, name in enumerate(result.stations, 1):
        add("  %3d. %s" % (index, name))
    add("")

    add("Line segments:")
    if not result.segments:
        add("  (no travel required)")
    for seg in result.segments:
        stops = len(seg["stations"]) - 1
        add("  [%s] %s -> %s (%d stops, %s)"
            % (seg["line"], seg["from"], seg["to"], stops, format_distance(seg["distance_m"])))
    add("")

    add("Transfers:")
    if not result.transfers:
        add("  No transfer required")
    for index, transfer in enumerate(result.transfers, 1):
        add("  %d. %s: %s -> %s"
            % (index, transfer["station"], transfer["from_line"], transfer["to_line"]))
    add("")

    summary = result.summary()
    add("Summary:")
    add("  Total distance : %s" % format_distance(result.distance_m))
    add("  Transfers      : %d" % summary["transfers"])
    add("  Lines involved : %s" % (", ".join(result.lines) or "none"))
    add("  Estimated time : %.1f min" % summary["estimated_time_min"])
    add("")
    add("Fare: %d yuan" % result.fare)
    add(_RULE)
    return "\n".join(out)


def render_json(result):
    """Return the JSON representation of one route result."""
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)


def export_results(results, output_format, path):
    """Write all query results collected so far to `path`.

    The file is rewritten on every call so it always holds a complete,
    valid document: a JSON array for "json", or text reports for "text".

    Raises:
        ValueError: for an unsupported format.
        OSError: if the file cannot be written.
    """
    if output_format == FORMAT_JSON:
        payload = json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2)
        payload += "\n"
    elif output_format == FORMAT_TEXT:
        payload = "\n\n".join(render_text(r) for r in results) + "\n"
    else:
        raise ValueError("unsupported output format %r" % (output_format,))

    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(payload)
